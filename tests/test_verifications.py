"""Module « vérifications Shein » — règles validées par Yacine le 21/12/2026 (écrites AVANT le code).

1. Le profil Shein reste ouvert : le bot ne le ferme jamais lui-même.
2. Le bot réutilise le même onglet Shein au lieu d'en ouvrir un nouveau.
3. Pas connecté : UNE alerte « reconnecte-toi », la recherche continue ; jamais d'identifiant tapé.
4. Au plus 1 recherche par heure et 20 par jour (6 avant le 22/12/2026, changé par Yacine) ; trop tôt = heure annoncée puis lancement automatique.
5. 3 vérifications dans la journée = recherches arrêtées jusqu'au lendemain, et on prévient.
6. Jamais de clic / glisser / frappe sur une vérification (déjà testé dans test_chaine).
7. Chaque vérification est notée (heure, page, pages ouvertes avant) et apparaît au récap de 21 h.
8. Le lien vers l'écran du serveur n'est dans l'alerte QUE si l'écran est protégé par un mot de passe.
9. Pendant une vérification en attente, « ok » (ou « fait », « c'est passé ») envoyé par Yacine = reprise immédiate.
10. Une vérification ne compte que si elle est VISIBLE (cadre caché ou mot dans l'adresse : ne suffit pas).
"""
import json
import time
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import test_pilote  # noqa: F401  (base de test)
from pilote import adspower, alertes, base, boutique, chaine, config, shein, visites_shein

PARIS = ZoneInfo("Europe/Paris")


def heure(h, m=0, jour=21):
    return datetime(2026, 12, jour, h, m, tzinfo=PARIS).timestamp()


def raz():
    for cle in list(dict.fromkeys(["shein_derniere", "shein_requete", "shein_a_reprendre"])):
        base.ecrire(cle, "")
    for j in (20, 21, 22):
        d = "2026-12-%d" % j
        for cle in ("shein_recherches_", "shein_verifs_", "shein_verifs_journal_", "shein_lenteur_", "shein_stop_"):
            base.ecrire(cle + d, "")


class FauxOnglet:
    def __init__(self, url, texte="Vêtements pour femmes Nouveautés"):
        self.url, self.texte, self.ferme = url, texte, False
        self.frames, self.mouse, self.keyboard = [], mock.Mock(), mock.Mock()

    def evaluate(self, js):
        return self.texte

    def close(self):
        self.ferme = True


class FauxContexte:
    def __init__(self, onglets):
        self.pages, self.nouveaux = onglets, 0

    def new_page(self):
        self.nouveaux += 1
        p = FauxOnglet("about:blank")
        self.pages.append(p)
        return p


class TestUneSeuleVisite(unittest.TestCase):
    """Règles 1 et 2."""
    def lancer(self, onglets):
        contexte = FauxContexte(onglets)
        navigateur = mock.Mock(contexts=[contexte])
        pw = mock.Mock()
        pw.chromium.connect_over_cdp.return_value = navigateur
        demarrer = mock.Mock(return_value=mock.Mock(start=mock.Mock(return_value=pw)))
        with mock.patch.object(adspower, "ouvrir", return_value="ws://x"), \
             mock.patch.object(adspower, "fermer") as fermer, \
             mock.patch.object(shein, "profil", return_value="k1"), \
             mock.patch.dict("sys.modules", {"playwright.sync_api": mock.Mock(sync_playwright=demarrer)}):
            with shein.session() as page:
                pass
        return page, contexte, navigateur, fermer

    def test_reutilise_l_onglet_shein(self):
        autre, onglet = FauxOnglet("https://www.google.com"), FauxOnglet("https://fr.shein.com/x-p-1.html")
        page, contexte, navigateur, fermer = self.lancer([autre, onglet])
        self.assertIs(page, onglet)
        self.assertEqual(contexte.nouveaux, 0)

    def test_ne_ferme_ni_l_onglet_ni_le_profil(self):
        onglet = FauxOnglet("https://fr.shein.com/")
        page, contexte, navigateur, fermer = self.lancer([onglet])
        self.assertFalse(onglet.ferme)
        fermer.assert_not_called()
        navigateur.close.assert_not_called()

    def test_ouvre_un_onglet_seulement_s_il_n_y_en_a_aucun(self):
        page, contexte, navigateur, fermer = self.lancer([])
        self.assertEqual(contexte.nouveaux, 1)


class TestConnexion(unittest.TestCase):
    """Règle 3."""
    def setUp(self):
        alertes.regler("shein-connexion")

    def test_pas_connecte_une_seule_alerte(self):
        page = FauxOnglet("https://fr.shein.com/", texte="Se connecter / S'inscrire")
        with mock.patch.object(alertes, "signaler") as signaler:
            self.assertFalse(shein.controler_connexion(page))
            self.assertFalse(shein.controler_connexion(page))
        self.assertEqual(signaler.call_count, 2)                     # même clé : alertes.signaler ne sonne qu'une fois
        self.assertEqual({c.kwargs.get("cle") for c in signaler.call_args_list}, {"shein-connexion"})

    def test_connecte_regle_l_alerte(self):
        page = FauxOnglet("https://fr.shein.com/", texte="Mon compte Commandes")
        with mock.patch.object(alertes, "regler") as regler:
            self.assertTrue(shein.controler_connexion(page))
        regler.assert_called_with("shein-connexion")

    def test_ne_tape_jamais_d_identifiant(self):
        page = FauxOnglet("https://fr.shein.com/", texte="Se connecter")
        shein.controler_connexion(page)
        page.keyboard.type.assert_not_called()
        page.keyboard.press.assert_not_called()
        page.mouse.click.assert_not_called()


class TestRythme(unittest.TestCase):
    """Règles 4 et 5."""
    def setUp(self):
        raz()

    def test_premiere_recherche_autorisee(self):
        self.assertEqual(visites_shein.feu_vert(heure(10)), (True, None, ""))

    def test_une_par_heure(self):
        visites_shein.noter_recherche(heure(10))
        ok, quand, raison = visites_shein.feu_vert(heure(10, 20))
        self.assertFalse(ok)
        self.assertEqual(quand, heure(11))
        self.assertTrue(visites_shein.feu_vert(heure(11, 1))[0])

    def test_vingt_par_jour(self):
        """6 par jour jusqu'au 22/12/2026 ; Yacine est passé à 20, pour tous les comptes ensemble."""
        for minute in range(20):
            visites_shein.noter_recherche(heure(9, minute))
        ok, quand, raison = visites_shein.feu_vert(heure(20))
        self.assertFalse(ok)
        self.assertEqual(datetime.fromtimestamp(quand, PARIS).strftime("%d %H:%M"), "22 09:00")

    def test_trop_tot_programmee_puis_lancee(self):
        visites_shein.noter_recherche(heure(10))
        messages = []
        with mock.patch.object(shein, "chercher") as chercher:
            chaine.chercher("cargo", "vittoria_nike", lambda t, photo=None: messages.append(t), maintenant=heure(10, 30))
            chercher.assert_not_called()
        self.assertIn("11:00", messages[-1])
        self.assertEqual(json.loads(base.lire("shein_requete"))["mots"], "cargo")
        self.assertIsNone(chaine.a_reprendre(heure(10, 59)))
        self.assertEqual(chaine.a_reprendre(heure(11, 1))["mots"], "cargo")

    def test_trois_verifications_arret_jusqu_au_lendemain(self):
        for h in (9, 11, 13):
            shein.noter_verification("https://fr.shein.com/pdsearch/x/", 3, maintenant=heure(h))
        ok, quand, raison = visites_shein.feu_vert(heure(15))
        self.assertFalse(ok)
        self.assertIn("vérification", raison)
        self.assertEqual(datetime.fromtimestamp(quand, PARIS).strftime("%d %H:%M"), "22 09:00")


class TestJournalDesVerifications(unittest.TestCase):
    """Règle 7."""
    def setUp(self):
        raz()

    def test_note_et_recap(self):
        shein.noter_verification("https://fr.shein.com/x-p-123.html", 4, maintenant=heure(14, 5))
        j = json.loads(base.lire("shein_verifs_journal_2026-12-21"))
        self.assertEqual(j, [{"heure": "14:05", "page": "fr.shein.com/x-p-123.html", "pages_avant": 4}])
        with mock.patch.object(time, "time", return_value=heure(21)):
            self.assertTrue(any("Vérifications Shein : 1" in l for l in shein.lignes_recap()))


class TestLienEcran(unittest.TestCase):
    """Règle 8."""
    def test_pas_de_lien_sans_mot_de_passe(self):
        with mock.patch.object(config, "ECRAN_SERVEUR", {"lien": "http://100.1.2.3:6080/vnc.html", "protege": False}):
            self.assertNotIn("http", shein.texte_alerte_verification())

    def test_lien_si_protege(self):
        with mock.patch.object(config, "ECRAN_SERVEUR", {"lien": "http://100.1.2.3:6080/vnc.html", "protege": True}):
            self.assertIn("http://100.1.2.3:6080/vnc.html", shein.texte_alerte_verification())


class PageVerif:
    """Page dont le texte VISIBLE est donné ; l'adresse peut garder « verify » après la vérification."""
    def __init__(self, visible, url="https://fr.shein.com/x-p-1.html?verify=1"):
        self.visible, self.url, self.frames = visible, url, []

    def evaluate(self, js):
        return self.visible


class TestOkDeYacine(unittest.TestCase):
    """Règle 9."""
    def test_ok_pendant_l_attente_relit_la_page(self):
        # Règle 9 modifiée par Yacine le 21/12/2026 (règle V2, audit) : « ok » ne suffit plus, le bot RELIT la page.
        # Encore visible : il attend. Disparue : il reprend. (Avant : il reprenait sans relire.)
        from pilote import verifications
        verifications.Etat().reinitialiser()
        page = PageVerif("êtes-vous humain ? faites glisser")
        horloge = [time.time()]
        dormi = []

        def dormir(s):
            dormi.append(s)
            horloge[0] += s
            if len(dormi) == 2:
                self.assertTrue(shein.verification_en_attente())
                shein.ok_de_yacine()                                 # « ok », mais elle est encore là
            if len(dormi) == 4:
                page.visible = "Pantalon cargo Ajouter au panier " * 20   # Yacine la passe vraiment
        with mock.patch.object(shein, "pause"):
            shein.attendre_verification(page, dormir=dormir, maintenant=lambda: horloge[0])
        self.assertEqual(len(dormi), 4)
        self.assertFalse(shein.verification_en_attente())

    def test_mots_ok(self):
        from pilote import aiguillage
        for t in ("ok", "OK", "Ok !", "fait", "c'est passé", "c est passe"):
            self.assertTrue(aiguillage.est_ok(t), t)
        for t in ("ok je regarde demain", "pas ok", "prix cargo 29,90"):
            self.assertFalse(aiguillage.est_ok(t), t)

    def test_ok_sans_attente_ne_fait_rien(self):
        from pilote import verifications
        verifications.Etat().reinitialiser()
        self.assertFalse(shein.ok_de_yacine())


class TestVisible(unittest.TestCase):
    """Règle 10."""
    def test_adresse_verify_mais_page_normale(self):
        self.assertFalse(shein.est_verification(PageVerif("Pantalon cargo parachute Ajouter au panier " * 20)))

    def test_texte_visible(self):
        self.assertTrue(shein.est_verification(PageVerif("Veuillez compléter la vérification : faites glisser")))

    def test_page_de_verification_presque_vide(self):
        page = PageVerif("", url="https://fr.shein.com/risk/challenge?x=1")
        self.assertTrue(shein.est_verification(page))


if __name__ == "__main__":
    unittest.main()
