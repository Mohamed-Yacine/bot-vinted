"""Le modèle du compte Eden (demande de Yacine, 22/12/2026) : homme, visage jamais visible, style japonais / coréen,
toujours classe, montre au poignet gauche, manches relevées. Vittoria ne change pas."""
import unittest

import test_pilote  # noqa: F401
import references_compte as r
import studio


class TestModeleEden(unittest.TestCase):
    def test_les_demandes_de_yacine(self):
        p = r.profil_de("eden").personne
        for mot in ("jeune homme FICTIF", "VISAGE N'EST JAMAIS VISIBLE", "MANCHES SONT RELEVÉES", "poignet GAUCHE", "japonais / coréen"):
            self.assertIn(mot, p)

    def test_le_studio_sait_lire_chaque_fiche(self):
        profil = r.profil_de("eden")
        self.assertEqual(len(profil.styles), 3)
        for s in profil.styles:
            fiche = profil.fiche("eden", s)
            for article in ("1", "2", "3", "4"):
                self.assertIn("manches relevées", studio.haut_porte(fiche, article))
            self.assertIn("uni", studio.chaussures_aux_pieds(fiche))
            self.assertIn("noirs", studio.cheveux_de(fiche))
            self.assertIn("poignet gauche", fiche)
            self.assertTrue(fiche.endswith("Jamais pieds nus.\n"))

    def test_vittoria_inchangee(self):
        v = r.profil_de("vittoria_nike")
        self.assertEqual((v.personne, v.chambre, v.styles), (r.COMMUN_PERSONNE, r.COMMUN_CHAMBRE, r.STYLES))
        self.assertEqual(v.fiche("x", v.styles[0]).splitlines()[0], "Compte : x — style streetwear")


if __name__ == "__main__":
    unittest.main()
