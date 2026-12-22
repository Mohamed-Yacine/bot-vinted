"""L'arrêt d'urgence sur Vinted (règle P6, 22/12/2026). Tests : tests/test_gardien_vinted.py.

Toute action sur Vinted passe par `Gardien(compte).page_de_vente()`. Vérification, déconnexion ou page inhabituelle :
arrêt immédiat de CE compte, page laissée ouverte, une alerte. Le bot ne touche à rien : c'est Yacine qui débloque.
"""
import contextlib
import time

from . import boutique, config, verifications, verrou, vinted

MARQUER = "() => { window.name = 'bot_arret'; }"
RAISONS = {"verification": "Vinted demande une vérification « êtes-vous humain »",
           "deconnecte": "Vinted a déconnecté le compte",
           "inconnu": "la page de vente ne s'affiche pas comme d'habitude"}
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

    def _ouvrir(self, page):
        page.goto(vinted.URL_VENDRE, wait_until="domcontentloaded", timeout=60000)
        time.sleep(6)
        for _ in range(PATIENCE):
            etat = self.etat(page)
            if etat != "inconnu":
                break
            time.sleep(3)          # page lente : on lui laisse sa chance
        return etat

    # --- agir ---
    def controler(self, page, etat=None):
        """À rappeler avant chaque moment important (envoi compris) : une vérification peut arriver en cours de route."""
        etat = etat or self.etat(page)
        if etat != "ok":
            self.arreter(page, RAISONS[etat])

    def arreter(self, page, raison):
        boutique.marquer_arrete(self.compte, raison)          # d'abord l'arrêt : une page figée peut bloquer la suite
        photo = config.DATA / "vinted_arret" / ("%s.png" % self.compte)
        try:
            photo.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(photo), timeout=8000)
        except Exception:
            photo = None              # pas de capture : l'arrêt, lui, a toujours lieu
        boutique.arreter_compte(self.compte, raison, photo=str(photo) if photo else None,
                                ou=verifications.Annonceur.ou_la_passer())
        with contextlib.suppress(Exception):
            page.evaluate(MARQUER)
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
            if self._ouvrir(page) != "ok":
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
        except Exception:
            pass
