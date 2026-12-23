"""Les ordres Telegram renvoient une phrase : ils se testent sans Telegram."""
import unittest

import test_pilote  # noqa: F401
from pilote import aiguillage, base, config, ordres, surveillance


class TestOrdres(unittest.TestCase):
    def setUp(self):
        self.addCleanup(base.ecrire, "pause", "non")
        self.addCleanup(base.ecrire, "publication", "off")

    def test_chaque_mot_annonce_a_sa_reponse(self):
        for mot in {**aiguillage.COMMANDES, **aiguillage.COMMANDES_ADMIN}:
            self.assertTrue(callable(getattr(ordres, "cmd_" + mot, None)), mot)

    def test_les_commandes_de_yacine_lui_sont_reservees(self):
        for mot in aiguillage.COMMANDES_ADMIN:
            self.assertIn("réservée à Yacine", ordres.commande(mot, "adnene"))

    def test_adnene_n_ouvre_pas_la_publication_mais_peut_la_couper(self):
        self.assertIn("réservé à Yacine", ordres.ordre_publication("on", "adnene"))
        self.assertNotEqual(base.lire("publication"), "on")
        self.assertIn("coupée", ordres.ordre_publication("off", "adnene"))

    def test_seul_yacine_dit_si_une_annonce_est_en_ligne(self):
        self.assertIn("réservée à Yacine", ordres.ordre_en_ligne(True, "1475", "adnene"))

    def test_pause_puis_reprise(self):
        ordres.commande("pause", config.ADMIN)
        self.assertIn("en pause", surveillance.etat())
        ordres.commande("reprends", config.ADMIN)
        self.assertIn("actif", surveillance.etat())


if __name__ == "__main__":
    unittest.main()
