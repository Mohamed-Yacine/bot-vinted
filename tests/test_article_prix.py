"""prix.ArticlePrix : chaque règle sur le prix d'un article, testée sans base et sans attendre (règles PL1 à PL5, DEV2)."""
import unittest

import test_pilote  # noqa: F401

from pilote import config, prix

G = config.GRILLE
JOUR = 24 * 3600


def article(**change):
    return prix.ArticlePrix(dict(dict(titre="Cargo", prix=None, plancher=None, manuel=0, publie_le=None, vendu_le=None, masque=0, baisses=0,
                                      premier_prix=None, achat=None, taille=None, coupon=0, releve_le=None, marche=None,
                                      marche_n=None), **change))


class TestReleve(unittest.TestCase):
    def test_premier_releve_suit_la_grille(self):
        c = article().releve(1000, "M", G)
        self.assertEqual(c.valeurs, {"achat": 1000, "taille": "M", "prix": 2890, "plancher": 2000, "premier_prix": 2890})
        self.assertIsNone(c.note)

    def test_prix_a_la_main_garde_mais_jamais_sous_le_plancher(self):
        a = article(prix=2500, manuel=1, premier_prix=2890)
        self.assertEqual(a.releve(1000, "M", G).valeurs["prix"], 2500)
        self.assertEqual(a.releve(2000, "M", G).valeurs["prix"], 3000)
        self.assertEqual(a.releve(2000, "M", G).valeurs["premier_prix"], 2890)

    def test_en_ligne_le_prix_ne_bouge_que_sous_le_plancher(self):
        a = article(prix=2500, publie_le=1.0)
        self.assertEqual(a.releve(1200, "M", G).valeurs["prix"], 2500)
        c = a.releve(2000, "M", G)
        self.assertEqual((c.valeurs["prix"], c.note[0]), (prix.prix_affiche(2000, G), "remontee"))

    def test_taille_pas_vendue(self):
        with self.assertRaises(prix.PrixInterdit):
            article().releve(1000, "L", G)


class TestLeReste(unittest.TestCase):
    def test_a_la_main(self):
        self.assertEqual(article(plancher=2000).fixe_a_la_main(2000).valeurs, {"prix": 2000, "manuel": 1})
        for a, montant in ((article(plancher=2000), 1999), (article(), 5000)):
            with self.assertRaises(prix.PrixInterdit):
                a.fixe_a_la_main(montant)

    def test_achat_reel(self):
        c = article(prix=2500, manuel=1).paye(3000)
        self.assertEqual(c.valeurs, {"achat": 3000, "plancher": 4200, "prix": 4290})
        self.assertEqual(c.note[0], "remontee")
        self.assertIsNone(article(prix=2500).paye(900).note)
        self.assertIsNone(article().paye(900).valeurs["prix"])

    def test_baisse_due_au_3e_puis_au_6e_jour(self):
        a = dict(prix=3790, plancher=2200, publie_le=1000.0)
        self.assertIsNone(article(**a).baisse_due(1000 + 3 * JOUR - 1))
        self.assertEqual(article(**a).baisse_due(1000 + 3 * JOUR), 3390)
        self.assertIsNone(article(**dict(a, baisses=1, prix=3390)).baisse_due(1000 + 6 * JOUR - 1))
        self.assertEqual(article(**dict(a, baisses=1, prix=3390)).baisse_due(1000 + 6 * JOUR), 2990)
        self.assertIsNone(article(**dict(a, baisses=2)).baisse_due(1000 + 99 * JOUR))

    def test_jamais_de_baisse(self):
        for change in ({"manuel": 1}, {"masque": 1}, {"vendu_le": 5.0}, {"publie_le": None}, {"prix": 2200}, {"prix": None}, {"plancher": None}):
            self.assertIsNone(article(**dict(dict(prix=3790, plancher=2200, publie_le=0.0), **change)).baisse_due(9 * JOUR), change)

    def test_enregistrer_une_baisse(self):
        a = article(prix=3790, plancher=2200)
        self.assertEqual(a.baisse(3390).valeurs, {"prix": 3390, "baisses": 1})
        self.assertEqual((a.baisse(2199).valeurs, a.baisse(2199).note[0]), ({}, "refus"))
        self.assertEqual(article(prix=3790).baisse(3390), prix.Changement({}))

    def test_resume_frais_seulement(self):
        a = dict(prix=2890, plancher=2000, achat=1000, taille="M", releve_le=1.0)
        self.assertIn("Prix affiché 28,90 €", article(**a).resume(1 + config.RELEVE_MAX))
        for ligne, maintenant in ((a, config.RELEVE_MAX + 2), (dict(a, releve_le=None), 0), (dict(a, achat=None), 0)):
            with self.assertRaises(prix.PrixInterdit):
                article(**ligne).resume(maintenant)


if __name__ == "__main__":
    unittest.main()
