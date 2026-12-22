"""Règle H1 (demandée par Yacine le 21/12/2026) : le haut de la modèle change d'un article à l'autre.

Elle est chez elle : un crop top qui laisse voir le nombril, ou un débardeur boutonné avec un léger décolleté,
en plus du débardeur gris. La liste est la ligne « Hauts portés : a | b | c » de la fiche du compte.
Le choix dépend de l'article (toujours le même haut pour un même article, y compris pour une vue demandée plus tard).
Sans cette ligne, c'est le premier « Basiques » comme avant.
"""
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import studio  # noqa: E402

HAUTS = ["débardeur côtelé gris", "crop top côtelé blanc, court, qui laisse voir le nombril",
         "débardeur boutonné devant noir, avec un léger décolleté"]
FICHE = ("Basiques : débardeur côtelé gris, brassière noire couvrante.\nChaussures : baskets grises\n"
         "Hauts portés : " + " | ".join(HAUTS) + "\n")


class TestH1(unittest.TestCase):
    def test_toujours_dans_la_liste(self):
        for cle in ("a1", "b2", "c3", "d4", "e5"):
            self.assertIn(studio.haut_porte(FICHE, cle), HAUTS)

    def test_meme_article_meme_haut(self):
        self.assertEqual(studio.haut_porte(FICHE, "227182274"), studio.haut_porte(FICHE, "227182274"))

    def test_ca_varie(self):
        vus = {studio.haut_porte(FICHE, str(n)) for n in range(40)}
        self.assertEqual(vus, set(HAUTS))

    def test_sans_la_ligne_comme_avant(self):
        self.assertEqual(studio.haut_porte("Basiques : débardeur côtelé gris, brassière noire.\n", "x"),
                         "débardeur côtelé gris")


if __name__ == "__main__":
    unittest.main()
