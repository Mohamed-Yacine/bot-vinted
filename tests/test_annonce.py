"""Ce que le bot écrira dans le formulaire Vinted, à partir d'une fiche (règles validées par Yacine le 21/12/2026).

  C1. cargo large ou parachute → Femmes › Vêtements › Pantalons et leggings › Pantalons à jambes larges
  C2. jogger cargo → … › Pantalons et leggings › Autres pantalons
  C3. cargo en jean → Femmes › Vêtements › Jeans (la sous-catégorie est choisie sur la vraie page)
      Un jogger EN JEAN va dans Jeans : c'est la matière qui range l'article chez Vinted.
  E1/E2. État « Très bon état », marque « Sans marque ». Taille M. Colis « Petit ».
  Couleur : une des couleurs de Vinted ; inconnue = l'annonce ne part pas (un champ qui ne prend pas = rien n'est envoyé).
  Matériau (recommandé, pas obligatoire) : la fibre principale si Vinted la connaît, sinon vide.
"""
import unittest

import test_pilote  # noqa: F401
from pilote import annonce

FICHE = {"id": "x1", "titre": "Pantalon cargo parachute vert kaki M / 38", "taille": "M / 38", "couleur": "vert kaki",
         "matiere": "100 % polyester", "description": "Pantalon cargo parachute, en très bon état.", "dossier": "/tmp/x"}


class TestCategorie(unittest.TestCase):
    def test_c1_large(self):
        self.assertEqual(annonce.chemin_categorie(FICHE)[-1], "Pantalons à jambes larges")

    def test_c2_jogger(self):
        f = dict(FICHE, titre="Pantalon cargo jogger ample gris foncé M")
        self.assertEqual(annonce.chemin_categorie(f), ["Femmes", "Vêtements", "Pantalons et leggings", "Autres pantalons"])

    def test_c3_jean(self):
        f = dict(FICHE, titre="Pantalon cargo jogger jean noir taille haute M / 38", matiere="52 % coton, 25 % polyester")
        self.assertEqual(annonce.chemin_categorie(f)[:3], ["Femmes", "Vêtements", "Jeans"])
        self.assertEqual(annonce.chemin_categorie(dict(FICHE, titre="Jean cargo large noir"))[2], "Jeans")


class TestCouleur(unittest.TestCase):
    def test_correspondances(self):
        for la_fiche, vinted in (("noir", "Noir"), ("vert kaki", "Kaki"), ("vert militaire", "Kaki"),
                                 ("vert militaire (camouflage)", "Kaki"), ("gris foncé", "Gris"), ("beige", "Beige"),
                                 ("bleu marine", "Marine"), ("marron", "Marron"), ("blanc cassé", "Blanc"),
                                 ("crème", "Crème"), ("vert", "Vert"), ("bleu clair", "Bleu clair")):
            self.assertEqual(annonce.couleur_vinted(la_fiche), vinted, la_fiche)

    def test_inconnue(self):
        self.assertIsNone(annonce.couleur_vinted("multicolore arc-en-ciel"))


class TestMateriau(unittest.TestCase):
    def test_fibre_principale(self):
        self.assertEqual(annonce.materiau_vinted("100 % polyester"), "Polyester")
        self.assertEqual(annonce.materiau_vinted("52 % coton, 25 % polyester, 21 % viscose"), "Coton")
        self.assertEqual(annonce.materiau_vinted("70 % coton, 28 % polyester, 2 % élasthanne"), "Coton")

    def test_inconnue_vide(self):
        self.assertIsNone(annonce.materiau_vinted(""))
        self.assertIsNone(annonce.materiau_vinted("100 % fibre mystère"))


class TestAnnonce(unittest.TestCase):
    def test_champs(self):
        a = annonce.depuis_fiche(FICHE, prix_centimes=3090, photos=["/p/face.png", "/p/plat.png"])
        self.assertEqual((a.marque, a.etat, a.taille, a.colis), ("Sans marque", "Très bon état", "M", "Petit"))
        self.assertEqual(a.couleur, "Kaki")
        self.assertEqual(a.prix, "30,90")
        self.assertEqual(a.problemes(), [])

    def test_problemes(self):
        a = annonce.depuis_fiche(dict(FICHE, couleur="arc-en-ciel"), prix_centimes=None, photos=[])
        p = " | ".join(a.problemes())
        self.assertIn("couleur", p)
        self.assertIn("prix", p)
        self.assertIn("photo", p)

    def test_jamais_neuf_ni_marque(self):
        a = annonce.depuis_fiche(dict(FICHE, description="Pantalon neuf, jamais porté.\nMarque : Shein"), 3090, ["/p"])
        self.assertTrue(any("description" in p for p in a.problemes()))


if __name__ == "__main__":
    unittest.main()
