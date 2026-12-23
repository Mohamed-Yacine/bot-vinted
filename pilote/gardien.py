"""L'arrêt d'urgence sur Vinted (règle P6, 22/12/2026). Tests : tests/test_gardien_vinted.py.

Toute action sur Vinted passe par `Gardien(compte).page_de_vente()`. Vérification, déconnexion ou page inhabituelle :
arrêt immédiat de CE compte, page laissée ouverte, une alerte. Le bot ne touche à rien : c'est Yacine qui débloque.
"""
import contextlib
import logging
import time

from . import boutique, comptes, config, verifications, verrou, vinted

journal = logging.getLogger("pilote")
MARQUER = "() => { window.name = 'bot_arret'; }"
# Le pseudo connecté : la photo du menu en haut à droite, ou les données de la page. Les deux se contredisent = null.
PSEUDO = r"""() => { const img = document.querySelector('[data-testid="user-menu-button"] img[alt]');
  const m = document.documentElement.innerHTML.match(/\\?"anon_id\\?":\\?"[^"\\]*\\?",\\?"login\\?":\\?"([^"\\]+)/);
  const a = img && img.alt.trim(), b = m && m[1];
  return a && b && a !== b ? null : (a || b || null); }"""
RAISONS = {"verification": "Vinted demande une vérification « êtes-vous humain »",
           "deconnecte": "Vinted a déconnecté le compte",
           "inconnu": "la page de vente ne s'affiche pas comme d'habitude",
           "pseudo_illisible": "je n'arrive pas à lire le pseudo du compte Vinted connecté"}
PATIENCE = 8          # lectures de la page, toutes les 3 secondes, avant de la dire inhabituelle


class CompteArrete(vinted.Abandon):
    garder_onglet = True          # la page reste ouverte : Yacine passe la vérification dessus


class Gardien:
    ONGLET = staticmethod(lambda compte: vinted.onglet(compte))

    def __init__(self, compte):
        self.compte = compte

    # --- lire ---
    @staticmethod
    def etat(page):
        """'ok' SEULEMENT si le formulaire de vente est là ; sinon 'verification', 'deconnecte' ou 'inconnu'."""
        etat = vinted.etat_page(page, page.evaluate("() => document.body ? document.body.innerText : ''") or "")
        if etat == "ok" and not page.evaluate(vinted.FORMULAIRE_LA):
            return "inconnu"
        return etat

    def _etat_du_compte(self, page):
        """`etat`, et en plus : le compte Vinted connecté est bien celui de ce profil (règle MC3). Renvoie (état, raison)."""
        etat = self.etat(page)
        if etat == "ok":
            lu, voulu = page.evaluate(PSEUDO), comptes.de(self.compte).pseudo
            if not lu:
                etat = "pseudo_illisible"
            elif lu.casefold() != voulu.casefold():
                return "mauvais_compte", "le compte Vinted connecté est « %s », pas « %s »" % (
                    lu, voulu or "%s (son pseudo Vinted n'est pas encore réglé)" % self.compte)
        return etat, RAISONS.get(etat, "")

    def _ouvrir(self, page):
        page.goto(vinted.URL_VENDRE, wait_until="domcontentloaded", timeout=60000)
        time.sleep(6)
        for _ in range(PATIENCE):
            etat, raison = self._etat_du_compte(page)
            if etat not in ("inconnu", "pseudo_illisible"):
                break
            time.sleep(3)          # page lente : on lui laisse sa chance
        return etat, raison

    # --- agir ---
    def controler(self, page, etat=None):
        """À rappeler avant chaque moment important (envoi compris) : une vérification peut arriver en cours de route."""
        etat, raison = etat or self._etat_du_compte(page)
        if etat != "ok":
            self.arreter(page, raison)

    def arreter(self, page, raison):
        boutique.marquer_arrete(self.compte, raison)          # d'abord l'arrêt : une page figée peut bloquer la suite
        photo = config.DATA / "vinted_arret" / ("%s.png" % self.compte)
        try:
            photo.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(photo), timeout=8000)
        except Exception as e:        # pas de capture : l'arrêt, lui, a toujours lieu
            journal.warning("compte %s arrêté sans capture : %s", self.compte, type(e).__name__)
            photo = None
        boutique.arreter_compte(self.compte, raison, photo=str(photo) if photo else None,
                                ou=verifications.Annonceur.ou_la_passer())
        try:
            page.evaluate(MARQUER)
        except Exception as e:        # page figée : « compte ok » ne saura pas refermer cet onglet tout seul
            journal.warning("onglet arrêté de %s pas marqué : %s", self.compte, type(e).__name__)
        raise CompteArrete("compte %s arrêté : %s" % (self.compte, raison))

    @contextlib.contextmanager
    def page_de_vente(self):
        """La page « Vends ton article », prête à remplir. Compte arrêté = Vinted n'est même pas ouvert."""
        if not boutique.compte_autorise(self.compte):
            raise CompteArrete("compte %s arrêté : j'attends que tu l'aies débloqué (« compte ok »)" % self.compte)
        with verrou.un_seul("vinted_" + self.compte), self.ONGLET(self.compte) as page:
            self.controler(page, self._ouvrir(page))
            yield page

    def reprendre(self):
        """« compte ok » : relit la page avant de croire. Renvoie True si le compte repart."""
        with verrou.un_seul("vinted_" + self.compte), self.ONGLET(self.compte) as page:
            if self._ouvrir(page)[0] != "ok":
                return False
            self._ranger(page)
        boutique.compte_reconnecte(self.compte)
        return True

    @staticmethod
    def _ranger(page):
        """Referme les onglets laissés ouverts par un arrêt (les nôtres seulement, jamais ceux de Yacine)."""
        try:
            for o in page.context.pages:
                if o != page and o.evaluate("() => window.name") == "bot_arret":
                    o.close()
        except Exception as e:        # le compte est déjà débloqué : il restera seulement un onglet de trop
            journal.warning("onglets d'arrêt pas tous refermés : %s", type(e).__name__)
