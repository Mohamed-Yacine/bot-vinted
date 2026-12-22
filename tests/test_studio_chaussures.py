"""Règles B1 et B2 (validées par Yacine le 21/12/2026) : des baskets sans marque.

Cause constatée sur la fiche n°15 : les baskets de la modèle avaient des bandes décoratives d'une marque connue,
et le contrôle de chaque photo ne regardait pas les chaussures.
  B1. Le générateur reçoit la consigne de baskets unies : sans bande, sans logo, sans marque reconnaissable.
  B2. Le contrôle de chaque photo vérifie aussi les chaussures : bande ou logo de marque = photo refaite.
"""
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import studio  # noqa: E402


class TestChaussures(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        d = Path(self._tmp.name)
        self.refs, self.face = d, d / "1_face.jpg"
        self.par_angle = {"face": self.face, "dos": d / "2_dos.jpg", "detail": d / "3_detail.jpg"}

    def test_b1_consigne_des_vues_portees(self):
        for vue, faite in (("face", None), ("dos", self.face), ("detail", None)):
            consigne, _ = studio.images_de_vue(vue, self.refs, self.par_angle, "jean", "débardeur", "baskets",
                                               face_faite=faite)
            self.assertIn("UNIES", consigne, vue)
            self.assertIn("aucune bande", consigne, vue)
            self.assertIn("aucun logo", consigne, vue)

    def test_b2_controle_regarde_les_chaussures(self):
        for vue in ("face", "dos", "detail"):
            c = studio.consigne_controle([self.face], self.refs / "x.png", vue, "jean")
            self.assertIn("chaussures", c, vue)
            self.assertIn("bande", c, vue)

    def test_b2_pas_pour_la_vue_a_plat(self):
        c = studio.consigne_controle([self.face], self.refs / "plat.png", "plat", "jean")
        self.assertNotIn("bande décorative", c)


if __name__ == "__main__":
    unittest.main()
