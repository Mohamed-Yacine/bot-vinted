"""DEV7 : une panne imprévue laisse toujours une trace au journal, et n'arrête pas ce qui doit continuer."""
import unittest
from unittest import mock

import test_gardien_vinted
import test_publieur
from pilote import adspower, boutique, chaine, claude, config, gardien, publieur, redaction, shein


class TestGardien(test_gardien_vinted._Base):
    def test_arret_sans_capture_ni_marque(self):
        self.page.humain = True
        self.page.screenshot = mock.Mock(side_effect=RuntimeError("figée"))
        vrai = self.page.evaluate
        self.page.evaluate = lambda js, *a: 1 / 0 if js == gardien.MARQUER else vrai(js, *a)
        with self.assertLogs("pilote", "WARNING") as journal, self.assertRaises(gardien.CompteArrete):
            self.entrer()
        self.assertFalse(boutique.compte_autorise(test_gardien_vinted.C))      # l'arrêt a bien lieu
        self.assertIn("sans capture", journal.output[0])
        self.assertIn("pas marqué", journal.output[1])

    def test_onglet_pas_referme(self):
        page = mock.Mock()
        type(page).context = mock.PropertyMock(side_effect=RuntimeError("fermé"))
        with self.assertLogs("pilote", "WARNING"):
            gardien.Gardien._ranger(page)


class TestShein(unittest.TestCase):
    def test_copie_impossible_la_recherche_continue(self):
        with mock.patch.object(config, "DATA", config.DATA / "fichier"):
            config.DATA.parent.mkdir(parents=True, exist_ok=True)
            config.DATA.write_text("pas un dossier")
            self.addCleanup(config.DATA.unlink)
            with self.assertLogs("pilote", "WARNING"):
                shein.garder_copie("123", "<html>")


class TestAdspower(unittest.TestCase):
    def test_profil_pas_ferme(self):
        with mock.patch.object(adspower, "appel", side_effect=adspower.ErreurAdsPower("arrêté")), self.assertLogs("pilote", "WARNING"):
            adspower.fermer("k1")


class TestChaine(unittest.TestCase):
    def test_article_en_panne(self):
        dit = []
        with mock.patch.object(chaine, "preparer", side_effect=ZeroDivisionError("oups")), self.assertLogs("pilote", "ERROR") as journal:
            chaine.traiter([{"produit": "panne1", "url": "u"}], "vittoria_nike", lambda t, photo=None: dit.append(t), 1)
        self.assertIn("ZeroDivisionError", journal.output[0])
        self.assertIn("ZeroDivisionError", dit[0])


class TestPublieur(test_publieur._Base):
    def test_panne_apres_le_clic(self):
        with mock.patch.object(self.p_, "_en_ligne", side_effect=ZeroDivisionError("base")), \
                self.assertLogs("pilote", "ERROR") as journal:
            self.assertEqual(self.p_.tour(), "incertain")
        self.assertIn("ZeroDivisionError", journal.output[0])

    def test_panne_pendant_le_clic(self):
        self.resultat = ZeroDivisionError("page")
        with self.assertLogs("pilote", "ERROR") as journal:
            self.assertEqual(self.p_.tour(), "incertain")
        self.assertIn("ZeroDivisionError", journal.output[0])

    def test_echec_prevu_une_seule_ligne(self):
        self.ecarts = ["prix lu 20 au lieu de 28,90"]
        with self.assertLogs("pilote", "WARNING") as journal:
            self.assertEqual(self.p_.tour(), "ratee")
        self.assertIn("prix lu 20", journal.output[0])
        self.assertNotIn("Traceback", "".join(journal.output))

    def test_les_pieces_donnees_sont_utilisees(self):
        cadence, garde = mock.Mock(), mock.Mock()
        p = publieur.Publieur(test_publieur.C, cadence=cadence, garde=garde)
        self.assertIs(p.rythme, cadence)
        self.assertIs(p.garde, garde)


class TestClaudeEnPanne(unittest.TestCase):
    ARTICLE = {"taille": "M"}

    def test_sans_jeton_la_redaction_le_dit(self):
        """Le vrai claude.demander : sa panne doit arriver à la rédaction comme une panne de rédacteur."""
        with mock.patch.object(config, "JETON_CLAUDE", config.DATA / "pas_la"), self.assertRaises(redaction.ErreurRedaction):
            redaction.rediger(self.ARTICLE, claude.demander)

    def test_sans_jeton_la_relecture_laisse_un_doute(self):
        with mock.patch.object(config, "JETON_CLAUDE", config.DATA / "pas_la"), self.assertLogs("pilote", "WARNING"):
            f = redaction.relire({"titre": "Cargo neuf", "description": ""}, claude.demander)
        self.assertEqual(f["doutes"], ["phrase interdite restée dans le titre"])

    def test_le_jeton_n_est_jamais_dans_l_erreur(self):
        jeton = config.DATA / "faux_jeton"
        jeton.parent.mkdir(parents=True, exist_ok=True)
        jeton.write_text("FAUX-JETON-123")
        self.addCleanup(jeton.unlink)
        with mock.patch.object(config, "JETON_CLAUDE", jeton), \
                mock.patch.object(claude.subprocess, "run", side_effect=OSError("FAUX-JETON-123")):
            for appel in (lambda: claude.demander("s", "m", {}), lambda: claude.regarder("s", "m", config.DATA, {})):
                with self.assertRaises(claude.ErreurClaude) as e:
                    appel()
                self.assertNotIn("FAUX-JETON", str(e.exception))


if __name__ == "__main__":
    unittest.main()
