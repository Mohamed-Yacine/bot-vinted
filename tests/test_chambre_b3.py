"""Règle B3 (validée par Yacine le 21/12/2026) : aux pieds, la modèle porte toujours ses baskets rétro beige
unies, jamais les baskets de running grises posées par terre dans sa chambre (ligne « Aux pieds : » de fiche.txt).

Modifié le 21/12/2026 : la règle R1 (refaire la chambre) a été abandonnée par Yacine (« on garde l'ancien modèle de
chambre ») ; son script et ses tests sont retirés. B3 reste.
"""
import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import studio  # noqa: E402

FICHE = ("Compte : vittoria_nike — style sporty\n"
         "Basiques : débardeur côtelé gris, brassière noire couvrante, zip polaire crème.\n"
         "Chaussures : baskets de running grises, baskets rétro beige.\n"
         "Accessoires : sac bandoulière kaki, chouchou, montre simple noire.\n"
         "Jamais pieds nus.\n")


class TestB3AuxPieds(unittest.TestCase):
    def test_ligne_aux_pieds_prioritaire(self):
        fiche = FICHE.replace("Accessoires", "Aux pieds : baskets rétro beige unies\nAccessoires")
        self.assertEqual(studio.chaussures_aux_pieds(fiche), "baskets rétro beige unies")

    def test_sans_ligne_aux_pieds_comme_avant(self):
        self.assertEqual(studio.chaussures_aux_pieds(FICHE), "baskets de running grises")


if __name__ == "__main__":
    unittest.main()
