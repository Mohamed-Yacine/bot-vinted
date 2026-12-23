"""Le vrai clic « Mettre en ligne » (22/12/2026). Tests : tests/test_publieur.py ; essai dans un vrai navigateur, sur une
fausse page : outils/essai_bouton.py.

C'est le SEUL fichier qui peut envoyer une annonce. Une annonce part si `publication.depart()` la donne, si le prix Shein
relu est bon (P5), si le formulaire relu est identique, et si tout est ENCORE vrai juste avant le clic.
L'intention est notée AVANT le clic : quoi qu'il arrive ensuite, le bot ne republie jamais à l'aveugle.

  python -m pilote.publieur repetition <compte> <article>    tout, sauf le clic
"""
import logging
import re
import sys
import time
from collections import namedtuple

from . import alertes, base, boutique, carte_envoi, comptes, controle_prix, gardien, memoire_rythme, prix, publication, stock, verrou
from .vinted import remplir

journal = logging.getLogger("pilote")
VENDRE = '[data-testid="upload-form-save-button"]'
TEXTE = "Mettre en ligne"
ENVOI = re.compile(r"/item_upload/items/?(\?.*)?$")       # l'adresse à laquelle la page envoie l'annonce
ATTENTE = 60                                               # secondes pour savoir si l'annonce est partie
ECHECS_DE_SUITE = 3
TOUR_MAX = 15 * 60                                         # au-delà, la page est figée : le pilote redémarre (voir publier)
EN_PAGE = {}                                               # compte → heure d'ouverture de la page de vente en cours

# Ouvre le verrou pour CE bouton, pour UN clic (voir VERROU_BOUTONS dans vinted.py).
OUVRIR = r"""(sel) => { window.__bot_ouvert = sel; window.__bot_clics = 0;
  document.querySelectorAll(sel).forEach(b => { b.disabled = false; b.style.outline = ''; b.scrollIntoView({block: 'center'}); }); }"""
FERMER = "() => { window.__bot_ouvert = null; }"
CENTRE = r"""(sel) => { const b = document.querySelectorAll(sel); if (b.length !== 1) return null; const r = b[0].getBoundingClientRect();
  if (!r.width || b[0].disabled) return null; const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const la = document.elementFromPoint(x, y);
  return {x, y, dessous: !!la && b[0].contains(la), texte: (b[0].innerText || '').trim()}; }"""
LIENS = r"""(titre) => [...document.querySelectorAll('a[href*="/items/"]')]
  .filter(a => ((a.title || '') + ' ' + (a.innerText || '')).includes(titre)).map(a => a.href)"""

Resultat = namedtuple("Resultat", "etat numero url detail")      # etat : en_ligne, refusee ou incertain


class Ratee(Exception):
    """L'annonce n'est pas partie, et on en est sûr."""


class Annulee(Exception):
    """Quelque chose a changé pendant le remplissage : on ne clique pas."""


# --- le bouton --------------------------------------------------------------------------------
def lire_resultat(reponses, url, liens, titre):
    """Ce que la page a répondu → Resultat, ou None si on ne sait pas (encore). Dans le doute : None."""
    m = re.search(r"/items/(\d+)", url or "")
    if m:
        return Resultat("en_ligne", m.group(1), url, "")
    partie = "/items/new" not in (url or "")
    for statut, corps in reponses:
        numero = ((corps or {}).get("item") or {}).get("id")
        if 200 <= statut < 300 and (numero or (corps is None and partie)):
            lien = next((l for l in liens if re.search(r"/items/\d+", l)), "")
            numero = numero or (re.search(r"/items/(\d+)", lien).group(1) if lien else None)
            return Resultat("en_ligne", str(numero) if numero else None,
                            lien or ("https://www.vinted.fr/items/%s" % numero if numero else ""), "")
    # Refus sûr seulement si TOUTES les réponses sont des refus clairs : une coupure (504) a pu laisser passer l'annonce.
    if not partie and reponses and all(statut in (400, 422) for statut, _ in reponses):
        erreurs = [str(e.get("value") or e) for e in (reponses[-1][1] or {}).get("errors") or [] if e]
        return Resultat("refusee", None, "", " ; ".join(erreurs)[:300] or "Vinted a refusé l'annonce sans dire pourquoi")
    return None


class BoutonVendre:
    """Vise, clique UNE fois, lit ce qui se passe. Ne clique jamais sans avoir visé le bon bouton."""

    def __init__(self, page):
        self.page, self.centre, self._reponses = page, None, []
        page.on("response", self._entendre)

    def _entendre(self, reponse):
        if reponse.request.method == "POST" and ENVOI.search(reponse.url):
            self._reponses.append([reponse, None, False])

    def viser(self):
        self.page.evaluate(OUVRIR, VENDRE)
        avant = None
        for _ in range(8):
            self.page.wait_for_timeout(400)
            c = self.page.evaluate(CENTRE, VENDRE)
            if c and c == avant and c["dessous"] and c["texte"] == TEXTE:
                self.centre = c
                return
            avant = c
        self.page.evaluate(FERMER)
        raise Ratee("le bouton « %s » n'est pas cliquable (%s)" % (TEXTE, avant))

    def cliquer(self):
        if not self.centre:
            raise Ratee("bouton pas visé, ou déjà cliqué")
        c, self.centre = self.centre, None
        self.page.mouse.click(c["x"], c["y"])

    def _lues(self):
        for r in self._reponses:
            if not r[2]:
                try:
                    r[1] = r[0].json()
                except Exception:
                    r[1] = None                            # page déjà partie ailleurs : le code de réponse suffit
                r[2] = True
        return [(r[0].status, r[1]) for r in self._reponses]

    def resultat(self, titre="", attente=ATTENTE):
        refus = 0
        for _ in range(attente):
            self.page.wait_for_timeout(1000)               # laisse aussi arriver les réponses
            try:
                liens = self.page.evaluate(LIENS, titre) if titre and "/items/new" not in self.page.url else []
            except Exception:
                liens = []                                 # la page change : on regardera à la seconde suivante
            r = lire_resultat(self._lues(), self.page.url, liens, titre)
            if r and r.etat == "refusee" and refus < 3:
                refus += 1                                 # la page réessaie parfois toute seule
                continue
            if r:
                return r
        return Resultat("incertain", None, "", "aucune réponse claire en %d secondes" % attente)


# --- la publication ----------------------------------------------------------------------------
class Publieur:
    def __init__(self, compte, controle=None, cadence=None, garde=None):
        """Sans rien d'autre : les vraies pièces. Chacune peut être remplacée (tests, essais)."""
        self.compte = compte
        self.controle = controle or controle_prix.ControlePrix()
        self.rythme, self.garde = cadence or memoire_rythme.rythme_de(compte), garde or gardien.Gardien(compte)

    def tour(self, maintenant=None):
        """Publie AU PLUS une annonce. Renvoie en_ligne, refusee, ratee, incertain, ou None si rien n'est parti."""
        d = publication.depart(self.compte, maintenant)
        if not d.fiche:
            return None
        v = self.controle.verifier(d.fiche)                # règle P5
        if not v.ok:
            if v.quand:
                self.rythme.attendre(v.quand)
            else:
                publication.mettre_de_cote(self.compte, d.fiche["id"])
            return None
        pub = self._ouvrir(d.fiche)
        EN_PAGE[self.compte] = time.time()
        try:
            with self.garde.page_de_vente() as page:       # règle P6
                return self._remplir_et_cliquer(page, d, pub)
        except gardien.CompteArrete as e:
            if self._etat(pub) == "preparation":
                self._ecrire(pub, "interrompue", str(e))
            return self._etat(pub) if self._etat(pub) == "incertain" else None
        except verrou.Occupe as e:
            self._ecrire(pub, "annulee", str(e))
            self.rythme.attendre(time.time() + 600)
        except Annulee as e:
            self._ecrire(pub, "annulee", str(e))
            alertes.noter("Annonce « %s » pas envoyée : %s" % (d.fiche["titre"], e), "publication")
        except Exception as e:
            if isinstance(e, Ratee):                       # prévu : dit à Yacine par l'alerte, une ligne suffit ici
                journal.warning("publication de %s sur %s ratée : %s", d.fiche["id"], self.compte, e)
            else:
                journal.exception("publication de %s sur %s", d.fiche["id"], self.compte)
            if self._etat(pub) != "preparation":           # le clic a eu lieu : JAMAIS « pas partie » (voir reparer)
                return "en_ligne" if self._etat(pub) == "en_ligne" else "incertain"
            return self._echec(pub, d.fiche, "ratee", str(e) if isinstance(e, Ratee) else "%s : %s" % (type(e).__name__, str(e)[:200]))
        finally:
            EN_PAGE.pop(self.compte, None)
        return None

    def _remplir_et_cliquer(self, page, d, pub):
        r = remplir(page, d.annonce, self.garde)
        if r["rates"] or r["ecarts"]:
            raise Ratee(" ; ".join(r["rates"] + r["ecarts"]))
        bouton = BoutonVendre(page)
        bouton.viser()
        raison = publication.plus_bon(self.compte, d.fiche, d.annonce)
        if raison:
            raise Annulee(raison)
        self._intention(pub, d.fiche)
        try:
            bouton.cliquer()
            res = bouton.resultat(d.annonce.titre)
        except Exception as e:
            journal.exception("clic de %s sur %s", d.fiche["id"], self.compte)
            res = Resultat("incertain", None, "", "%s : %s" % (type(e).__name__, str(e)[:200]))
        if res.etat == "en_ligne":
            self._en_ligne(pub, d.fiche, d.annonce, res)
        elif res.etat == "refusee":
            self._statut(d.fiche, "prete")
            self._echec(pub, d.fiche, "refusee", res.detail)
        else:
            self._ecrire(pub, "incertain", res.detail)
            self.garde.arreter(page, _doute(d.fiche))      # la page reste ouverte pour Yacine
        return res.etat

    # --- ce qui est noté ---
    def _ouvrir(self, fiche):
        with base.connexion() as c:
            return c.execute("INSERT INTO publications(compte,article,carte,etat,le) VALUES(?,?,?,'preparation',?)",
                             (self.compte, fiche["id"], carte_envoi.actuelle(self.compte, fiche["id"])["id"], time.time())).lastrowid

    @staticmethod
    def _ecrire(pub, etat, detail=""):
        with base.connexion() as c:
            c.execute("UPDATE publications SET etat=?,detail=? WHERE id=?", (etat, detail[:500], pub))

    @staticmethod
    def _etat(pub):
        with base.connexion() as c:
            return c.execute("SELECT etat FROM publications WHERE id=?", (pub,)).fetchone()["etat"]

    def _statut(self, fiche, statut):
        with base.connexion() as c:
            c.execute("UPDATE fiches SET statut=? WHERE id=? AND compte=?", (statut, fiche["id"], self.compte))

    def _intention(self, pub, fiche):
        """AVANT le clic : la fiche ne peut plus repartir tant qu'on ne sait pas, et l'écart suivant court déjà."""
        self.rythme.noter_passage(time.time())
        with base.connexion() as c:
            c.execute("UPDATE publications SET etat='clic',le=? WHERE id=?", (time.time(), pub))
            c.execute("UPDATE fiches SET statut='a_verifier' WHERE id=? AND compte=?", (fiche["id"], self.compte))

    def _en_ligne(self, pub, fiche, annonce_, res):
        """Tout est noté d'un seul coup, ou rien du tout. Date = celle du clic."""
        centimes = prix.centimes(annonce_.prix)
        with base.connexion(reserver=True) as c:
            maintenant = c.execute("SELECT le FROM publications WHERE id=?", (pub,)).fetchone()["le"]
            numero = res.numero or "inconnu-%d" % pub
            if c.execute("SELECT 1 FROM annonces WHERE id=?", (numero,)).fetchone():
                numero += "-%d" % pub
            c.execute("INSERT INTO annonces(id,compte,titre,categorie,prix,publiee_le) VALUES(?,?,?,?,?,?)",
                      (numero, self.compte, annonce_.titre, annonce_.categorie[-1], centimes, maintenant))
            c.execute("UPDATE publications SET etat='en_ligne',vinted=?,url=? WHERE id=?", (res.numero, res.url, pub))
            c.execute("UPDATE fiches SET statut='en_ligne' WHERE id=? AND compte=?", (fiche["id"], self.compte))
            c.execute("UPDATE prix_articles SET publie_le=?,baisses=0 WHERE id=? AND compte=?", (maintenant, fiche["id"], self.compte))
        try:                                               # le message peut échouer, l'annonce est bien notée
            alertes.regler(self._cle(fiche))
            alertes.signaler("en_ligne", "%s\n%s sur %s\n%s" % (annonce_.titre, boutique.euros(centimes), self.compte,
                                                        res.url or "(numéro pas lu : regarde ton dressing)"), cle="pub%d" % pub)
        except Exception as e:
            journal.warning("annonce %s en ligne, message non envoyé : %s", numero, e)

    def _cle(self, fiche):
        return comptes.cle("publication", self.compte, fiche["id"])

    def _echec(self, pub, fiche, etat, detail):
        self._ecrire(pub, etat, detail)
        publication.mettre_de_cote(self.compte, fiche["id"])
        self.rythme.noter_passage(time.time())
        alertes.signaler("publication", "« %s » n'est pas partie : %s\nJe la mets de côté 24 h." % (fiche["titre"], detail),
                         cle=self._cle(fiche))
        with base.connexion() as c:
            derniers = [l["etat"] for l in c.execute(
                "SELECT etat FROM publications WHERE compte=? AND etat IN ('en_ligne','ratee','refusee') AND le>? "
                "ORDER BY id DESC LIMIT ?", (self.compte, boutique.debloque_le(self.compte), ECHECS_DE_SUITE))]
        if len(derniers) == ECHECS_DE_SUITE and "en_ligne" not in derniers:
            boutique.arreter_compte(self.compte, "%d annonces de suite ne sont pas parties" % ECHECS_DE_SUITE)
        return etat


def _doute(fiche):
    n = stock.reference(fiche)
    return ("j'ai cliqué sur « Mettre en ligne » pour « %s », mais je ne sais pas si l'annonce est partie. Regarde dans le "
            "dressing : si elle y est, écris « en ligne %s », sinon « pas en ligne %s »" % (fiche["titre"], n, n))


def trancher(ref, en_ligne):
    """Yacine a regardé le dressing : l'annonce mise de côté y est, ou pas."""
    f = stock.trouver(ref)
    if f["statut"] != "a_verifier":
        raise ValueError("« %s » n'est pas une annonce à vérifier" % f["titre"])
    with base.connexion() as c:
        pub = c.execute("SELECT * FROM publications WHERE compte=? AND article=? ORDER BY id DESC LIMIT 1",
                        (f["compte"], f["id"])).fetchone()
    if not pub or pub["etat"] != "incertain":
        raise ValueError("je suis encore en train de vérifier « %s », attends une minute" % f["titre"])
    pub, p, a = pub["id"], Publieur(f["compte"]), carte_envoi.annonce_validee(f["compte"], f["id"])
    if en_ligne:
        p._en_ligne(pub, f, a, Resultat("en_ligne", None, "", ""))
    else:
        p._ecrire(pub, "ratee", "Yacine : pas en ligne")
        p._statut(f, "prete")
        publication.mettre_de_cote(f["compte"], f["id"])
    return f


def reparer():
    """Au démarrage et chaque minute (quand aucune publication n'est en cours). Une seule règle à garder vraie :
    une annonce en doute = la fiche « à vérifier » ET le compte arrêté ET Yacine prévenu, même après une coupure."""
    with base.connexion() as c:
        c.execute("UPDATE publications SET etat='interrompue' WHERE etat='preparation'")       # rien n'était parti
        c.execute("UPDATE publications SET etat='incertain',detail='coupé juste après le clic' WHERE etat='clic'")
        c.execute("UPDATE fiches SET statut='a_verifier' WHERE statut!='a_verifier' AND EXISTS(SELECT 1 FROM publications p "
                  "WHERE p.article=fiches.id AND p.compte=fiches.compte AND p.etat='incertain')")
        doutes = c.execute("SELECT f.* FROM fiches f JOIN publications p ON p.article=f.id AND p.compte=f.compte "
                           "WHERE p.etat='incertain'").fetchall()
    for f in doutes:
        if boutique.compte_autorise(f["compte"]):
            boutique.arreter_compte(f["compte"], _doute(f))


def repetition(compte, article):
    """Tout, sauf le clic : remplit, relit, ouvre le verrou, vise le bouton, referme. Ne note rien, n'envoie rien."""
    a = carte_envoi.validee(compte, article)
    if not a:
        return "pas de carte validée pour cet article"
    garde = gardien.Gardien(compte)
    with garde.page_de_vente() as page:
        r = remplir(page, a, garde)
        if r["rates"] or r["ecarts"]:
            return "pas prêt : %s" % (r["rates"] + r["ecarts"])
        bouton = BoutonVendre(page)
        bouton.viser()
        vise = bouton.centre
        page.evaluate(FERMER)
        return "prêt : bouton « %s » visé en %d, %d, PAS cliqué" % (vise["texte"], vise["x"], vise["y"])


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "repetition":
        sys.exit("Usage : python -m pilote.publieur repetition <compte> <article>")
    print(repetition(sys.argv[2], sys.argv[3]))
