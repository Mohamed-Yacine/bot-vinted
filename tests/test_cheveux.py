"""Règle CH1 (21/12/2026) : des cheveux qui font vrais. La ligne « Cheveux : … » de fiche.txt décrit ceux de la modèle ;
elle passe avant les images jointes. Sans cette ligne, rien ne change."""
import unittest
from unittest import mock

import test_studio_modele
from test_studio_modele import studio

LIGNE = "Cheveux : longs, châtain moyen, grandes boucles souples vers les pointes\n"


REVEILLEES = []


def setUpModule():
    """Règle NM1 (Yacine, 23/12/2026) : plus de mannequin. Ces règles dorment ; elles restent testées allumées."""
    for nom, valeur in (("MANNEQUIN", True), ("VUES_ANNONCE", ["face", "plat", "plat_dos"])):
        p = mock.patch.object(studio, nom, valeur)
        p.start()
        REVEILLEES.append(p)


def tearDownModule():
    while REVEILLEES:
        REVEILLEES.pop().stop()


class TestCH1(test_studio_modele._Seance):
    def consignes_de(self, fiche):
        (self.refs / "fiche.txt").write_text(fiche)
        self.lancer([])
        return dict(self.consignes)

    def test_dans_la_consigne_des_photos_portees_seulement(self):
        base = (self.refs / "fiche.txt").read_text()
        c = self.consignes_de(base + LIGNE)
        self.assertIn("grandes boucles souples vers les pointes", c["face"])
        self.assertIn("passe avant les images", c["face"])
        self.assertNotIn("boucles", c["plat"])

    def test_sans_la_ligne_rien_ne_change(self):
        self.assertNotIn("SES CHEVEUX", self.consignes_de((self.refs / "fiche.txt").read_text())["face"])


if __name__ == "__main__":
    unittest.main()
