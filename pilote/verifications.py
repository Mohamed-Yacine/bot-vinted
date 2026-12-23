"""Les vérifications « êtes-vous humain » de Shein, et les fenêtres inconnues posées sur la page.

Le bot ne les résout JAMAIS. Il prévient Yacine, attend, relit la page, et reprend quand elle a disparu.
Règles : CLAUDE.md, section « MODULE VÉRIFICATIONS » ; tests : tests/test_verifications*.py.

Les briques, chacune avec un seul rôle :
- Horloge    : l'heure et l'attente (remplaçable dans les tests).
- Episode    : une vérification (ou une fenêtre inconnue), de son apparition à sa disparition.
- Journal    : le compte du jour, UNE fois par épisode, la lenteur et le récap de 21 h.
- Etat       : ce qui est en cours, partagé entre la recherche et Telegram (« ok » de Yacine → réponse du bot).
- Detecteur  : « une vérification est-elle VISIBLE sur la page ? »
- Fenetres   : les fenêtres posées sur la page, classées connues (à fermer) ou inconnues (à signaler).
- Annonceur  : les alertes Telegram, une par épisode.
- Attente    : la boucle qui attend que la page redevienne libre.
"""
import json
import re
import time
from dataclasses import asdict, dataclass

from . import alertes, base, boutique, config

MOTS_VERIFICATION = ("captcha", "êtes-vous humain", "etes-vous humain", "vérification de sécurité",
                     "faites glisser", "glissez le curseur", "je ne suis pas un robot", "verify you are human",
                     "security verification", "slide to complete", "veuillez compléter la vérification")

# Texte VISIBLE de la page, avec un repère si un cadre de vérification est AFFICHÉ (règle 10).
TEXTE_VISIBLE = """() => {
  const vu = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 40 && r.height > 40 && s.display !== 'none' && s.visibility !== 'hidden' && s.opacity !== '0'; };
  const cadres = [...document.querySelectorAll('iframe')]
    .filter(f => /captcha|geetest|challenge|verify/i.test(f.src || '') && vu(f)).length;
  return (cadres ? ' cadre-verification-visible ' : '') + (document.body ? document.body.innerText.slice(0, 4000) : '');
}"""

# Texte affiché des fenêtres « one-pass » de Shein, seulement si elles sont visibles.
TEXTE_ONE_PASS = """() => [...document.querySelectorAll('one-pass-custom')].filter(e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 50 && r.height > 50 && s.display !== 'none' && s.visibility !== 'hidden';
  }).map(e => e.shadowRoot ? [...e.shadowRoot.children].map(c => c.innerText || '').join(' ') : (e.innerText || ''))
  .join(' ').toLowerCase()"""

# Les fenêtres posées sur la page (y compris leur texte caché dans le « shadow DOM »).
LIRE_FENETRES = """() => {
  const out = [];
  for (const el of document.querySelectorAll('one-pass-custom, [class*="dialog"], [class*="modal"], [role="dialog"]')) {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (r.width < 50 || r.height < 50 || s.display === 'none' || s.visibility === 'hidden') continue;
    const t = (el.shadowRoot ? [...el.shadowRoot.children].map(c => c.innerText || '').join(' ') : '') + ' '
      + (el.innerText || '');
    out.push({nom: el.tagName.toLowerCase(), texte: t.replace(/\\s+/g, ' ').trim().slice(0, 400)});
  }
  return out;
}"""

# Ferme une fenêtre CONNUE par son bouton de fermeture (jamais appelé sur une fenêtre inconnue).
FERMER_FENETRE = """() => {
  const racines = [document];
  for (const el of document.querySelectorAll('one-pass-custom')) if (el.shadowRoot) racines.push(el.shadowRoot);
  for (const r of racines) {
    const b = [...r.querySelectorAll('[aria-label], [class*="close"], button, span, i')].find(e => {
      const n = ((e.getAttribute && e.getAttribute('aria-label')) || '') + ' '
        + (e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className || '');
      return /close|fermer|ferme/i.test(n) && e.getBoundingClientRect().width > 0;
    });
    if (b) { b.click(); return true; }
  }
  return false;
}"""


class VerificationExpiree(Exception):
    """Personne n'a passé la vérification dans le temps imparti."""


# --- Horloge -------------------------------------------------------------------------------------------------
class Horloge:
    def maintenant(self):
        return time.time()

    def dormir(self, secondes):
        time.sleep(secondes)


# --- Episode -------------------------------------------------------------------------------------------------
@dataclass
class Episode:
    genre: str            # « verification » ou « fenetre » (fenêtre inconnue posée sur la page)
    url: str
    pages_avant: int
    debut: float
    texte: str = ""       # ce qu'affiche une fenêtre inconnue

    def compte(self):
        """Seules les vraies vérifications comptent dans la limite du jour."""
        return self.genre == "verification"

    def page(self):
        return re.sub(r"^https?://|[?#].*$", "", self.url or "")[:120]

    def vers_texte(self):
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def depuis_texte(cls, texte):
        try:
            return cls(**json.loads(texte)) if texte else None
        except (ValueError, TypeError):
            return None


# --- Journal -------------------------------------------------------------------------------------------------
class Journal:
    """Le compte des vérifications du jour (une fois par épisode), la lenteur qui en découle, le récap."""

    def __init__(self, horloge=None):
        self.horloge = horloge or Horloge()

    def _jour(self, t=None):
        return boutique.jour(t or self.horloge.maintenant(), "%Y-%m-%d")

    def du_jour(self, t=None):
        try:
            return json.loads(base.lire("shein_verifs_journal_" + self._jour(t)) or "[]")
        except ValueError:
            return []

    def nombre(self, t=None):
        return len(self.du_jour(t))

    def lenteur(self, t=None):
        return float(base.lire("shein_lenteur_" + self._jour(t)) or 1)

    def noter(self, episode):
        """Note un épisode qui COMPTE. Renvoie le nombre de vérifications du jour."""
        if not episode.compte():
            alertes.noter("Shein : fenêtre inconnue sur %s (%s)" % (episode.page(), episode.texte[:100]), "recherche")
            return self.nombre(episode.debut)
        jour = self._jour(episode.debut)
        entrees = self.du_jour(episode.debut)
        entrees.append({"heure": boutique.jour(episode.debut, "%H:%M"), "page": episode.page(),
                        "pages_avant": int(episode.pages_avant)})
        base.ecrire("shein_verifs_journal_" + jour, json.dumps(entrees, ensure_ascii=False))
        base.ecrire("shein_verifs_" + jour, str(len(entrees)))      # lu par visites_shein.feu_vert (règle 5)
        if len(entrees) > 1:
            base.ecrire("shein_lenteur_" + jour, str(min(4.0, self.lenteur(episode.debut) * 2)))
            alertes.noter("Shein : %d vérifications aujourd'hui, je ralentis le rythme." % len(entrees), "rythme")
        return len(entrees)

    def lignes_recap(self):
        v = self.du_jour()
        if not v:
            return []
        return ["🧩 Vérifications Shein : %d (%s)" % (len(v), ", ".join(
            "%s après %d page(s)" % (x["heure"], x["pages_avant"]) for x in v))]


# --- Etat ----------------------------------------------------------------------------------------------------
class Etat:
    """Ce qui est en cours. Rangé en base : la recherche (qui attend) et Telegram (où Yacine écrit « ok ») ne
    tournent pas dans le même fil. Chaque clé n'est écrite que par un côté, pour ne jamais s'écraser."""
    EPISODE = "shein_verif_episode"      # écrit par l'attente
    DEMANDE = "shein_verif_demande"      # écrit par Telegram : heure du « ok »
    REPONSE = "shein_verif_reponse"      # écrit par l'attente : « reprise » ou « toujours_la »

    def episode(self):
        return Episode.depuis_texte(base.lire(self.EPISODE))

    def en_attente(self):
        return self.episode() is not None

    def ouvrir(self, episode):
        base.ecrire(self.DEMANDE, "")
        base.ecrire(self.REPONSE, "")
        base.ecrire(self.EPISODE, episode.vers_texte())

    def fermer(self):
        base.ecrire(self.EPISODE, "")

    def reinitialiser(self):
        """Règle V5 : après un redémarrage, plus rien n'est « en attente »."""
        for cle in (self.EPISODE, self.DEMANDE, self.REPONSE):
            base.ecrire(cle, "")

    # « ok » de Yacine → réponse du bot
    def demander_reprise(self, maintenant):
        if not self.en_attente():
            return False
        base.ecrire(self.REPONSE, "")
        base.ecrire(self.DEMANDE, str(maintenant))
        return True

    def reprise_demandee(self):
        return float(base.lire(self.DEMANDE) or 0) > 0

    def repondre(self, quoi, maintenant=None):
        base.ecrire(self.REPONSE, json.dumps({"quoi": quoi, "le": maintenant or time.time()}))
        base.ecrire(self.DEMANDE, "")

    def reponse(self, depuis):
        """La réponse du bot à un « ok » donné après `depuis`, ou None s'il n'a pas encore relu la page."""
        try:
            r = json.loads(base.lire(self.REPONSE) or "null")
        except ValueError:
            return None
        return r["quoi"] if r and r.get("le", 0) >= depuis else None


# --- Detecteur -----------------------------------------------------------------------------------------------
class Detecteur:
    """Règle 10 : une vérification ne compte que si elle est VISIBLE (cadre affiché ou texte affiché)."""

    def __init__(self, page):
        self.page = page

    def verification_visible(self):
        texte = (self.page.evaluate(TEXTE_VISIBLE) or "").lower()
        if "cadre-verification-visible" in texte or self._contient_mot(texte):
            return True
        if self._contient_mot((self.page.evaluate(TEXTE_ONE_PASS) or "").lower()):
            return True
        # Page de vérification dessinée sans texte : adresse de vérification ET page presque vide.
        adresse = (self.page.url or "").lower()
        return any(k in adresse for k in ("captcha", "/risk", "challenge")) and len(texte.strip()) < 300

    @staticmethod
    def _contient_mot(texte):
        return any(m in texte for m in MOTS_VERIFICATION)


# --- Fenetres ------------------------------------------------------------------------------------------------
class Fenetres:
    """Règle V6 : le bot ne ferme QUE les fenêtres qu'il reconnaît. Une fenêtre inconnue n'est jamais touchée."""
    CONNUES = re.compile(r"cookie|coupon|newsletter|abonne|inscri|bienvenue|cadeau|code promo|réduction|reduction"
                         r"|offre|\d+\s?%|télécharge|application|appli|notification", re.I)

    def __init__(self, page):
        self.page = page

    def lire(self):
        try:
            return self.page.evaluate(LIRE_FENETRES) or []
        except Exception:
            return []

    @classmethod
    def est_connue(cls, fenetre):
        texte = fenetre.get("texte", "")
        return bool(cls.CONNUES.search(texte)) and not Detecteur._contient_mot(texte.lower())

    def inconnues(self):
        return [f for f in self.lire() if not self.est_connue(f)]

    def fermer_connues(self, pause):
        """Ferme les fenêtres connues (Échap, puis leur bouton de fermeture). Ne touche à rien s'il y en a une inconnue."""
        fenetres = self.lire()
        if not fenetres or any(not self.est_connue(f) for f in fenetres):
            return False
        alertes.noter("Shein : fenêtre fermée avant un clic (%s)" % fenetres[0]["texte"][:120], "recherche")
        self.page.keyboard.press("Escape")
        pause()
        if self.lire():
            self.page.evaluate(FERMER_FENETRE)
            pause()
        return True


# --- Annonceur -----------------------------------------------------------------------------------------------
class Annonceur:
    """Les alertes Telegram : une par épisode (règle V1), avec le lien de l'écran s'il est protégé (règle 8)."""
    TYPES = {"verification": ("verification", "shein-verification"), "fenetre": ("fenetre_shein", "shein-fenetre")}

    @staticmethod
    def ou_la_passer():
        ecran = config.ECRAN_SERVEUR
        if ecran.get("protege") and ecran.get("lien"):
            return "ouvre l'écran du serveur (aussi depuis ton iPhone, avec Tailscale) : %s" % ecran["lien"]
        return "ouvre le raccourci « Voir l'écran du serveur » sur le Mac"

    def texte(self, episode):
        if episode.genre == "fenetre":
            return ("Une fenêtre Shein que je ne connais pas bloque la page : « %s ».\nJe n'y touche pas. Pour la "
                    "fermer, %s.\nQuand c'est fait, écris-moi « ok » (j'attends 30 min au plus)."
                    % (episode.texte[:200], self.ou_la_passer()))
        return ("Shein demande une vérification « êtes-vous humain ».\nPour la passer, %s, puis passe-la dans la "
                "fenêtre Shein.\nQuand c'est fait, écris-moi « ok » : je relis la page et je reprends "
                "(j'attends 30 min au plus)." % self.ou_la_passer())

    @classmethod
    def cles(cls):
        return [cle for _, cle in cls.TYPES.values()]

    def annoncer(self, episode):
        type_, cle = self.TYPES[episode.genre]
        return alertes.signaler(type_, self.texte(episode), cle=cle)

    def regler(self, episode):
        alertes.regler(self.TYPES[episode.genre][1])


# --- Attente -------------------------------------------------------------------------------------------------
class Attente:
    """Attend que la page redevienne libre. Ne clique, ne glisse et ne tape JAMAIS rien (règle 6)."""

    def __init__(self, page, horloge=None, etat=None, journal=None, annonceur=None, pause=None):
        self.page = page
        self.horloge = horloge or Horloge()
        self.etat = etat or Etat()
        self.journal = journal or Journal(self.horloge)
        self.annonceur = annonceur or Annonceur()
        self.pause = pause or (lambda: None)

    def attendre(self, genre="verification", pages_avant=0, texte=""):
        episode = self._episode(genre, pages_avant, texte)
        fin = self.horloge.maintenant() + config.SHEIN["verif_attente"]
        try:
            while self.horloge.maintenant() < fin:
                self.horloge.dormir(config.SHEIN["verif_relire"])
                if not self._toujours_la(episode):
                    if self.etat.reprise_demandee():
                        self.etat.repondre("reprise", self.horloge.maintenant())
                    self.annonceur.regler(episode)
                    self.pause()
                    return episode
                if self.etat.reprise_demandee():
                    # Règle V2 : « ok », mais elle est toujours là. On le dit, on continue, on ne recompte pas.
                    self.etat.repondre("toujours_la", self.horloge.maintenant())
        finally:
            self.etat.fermer()
        self.annonceur.regler(episode)
        raise VerificationExpiree("%s Shein non réglée en %d min" % (
            "vérification" if episode.compte() else "fenêtre", config.SHEIN["verif_attente"] // 60))

    def _episode(self, genre, pages_avant, texte):
        """Règle V3 : un épisode déjà ouvert est repris tel quel (ni recompté, ni réannoncé)."""
        en_cours = self.etat.episode()
        if en_cours:
            return en_cours
        episode = Episode(genre, self.page.url, pages_avant, self.horloge.maintenant(), texte)
        self.etat.ouvrir(episode)
        self.journal.noter(episode)
        self.annonceur.annoncer(episode)
        return episode

    def _toujours_la(self, episode):
        try:
            if episode.genre == "fenetre":
                return bool(Fenetres(self.page).inconnues())
            return Detecteur(self.page).verification_visible()
        except Exception:
            return True       # page illisible un instant : on considère que c'est encore là, et on relira
