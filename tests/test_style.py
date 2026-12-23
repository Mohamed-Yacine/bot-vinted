"""Règles S1 à S3 (validées par Yacine le 21/12/2026) : viser le style de la boutique.

Modèle visé : cargo parachute à jambe large, poches à rabat, sangles (Y2K streetwear). Les fiches 14 (jogger) et
15 (jean skinny) montraient que « contient cargo » ne suffit pas.
  S1. On ne garde que les cargos à jambe large (ample, large, wide leg, baggy, parachute) ou les joggers.
      Les cargos en jean sont gardés s'ils sont larges.
  S2. On écarte les coupes skinny, slim et ajustées (même si un mot « large » traîne dans le titre).
  S3. « cherche » tout seul lance une recherche avec des mots proches du modèle, à tour de rôle.
"""
import unittest
from unittest import mock

import test_pilote  # noqa: F401  (prépare une base de test)
from pilote import aiguillage, base, chaine, comptes, config, shein, style


class TestS1S2Verdict(unittest.TestCase):
    def garde(self, titre, lien=""):
        return style.Style().verdict(titre, lien)

    def test_gardes(self):
        for titre in ("Pantalon cargo parachute vert", "Pantalon cargo ample taille haute",
                      "Jean cargo large taille haute", "Pantalon cargo jogger ample", "Jogger cargo femme",
                      "Pantalon cargo baggy noir", "Pantalon cargo à jambe large"):
            ok, raison = self.garde(titre)
            self.assertTrue(ok, "%s : %s" % (titre, raison))

    def test_lien_anglais_suffit(self):
        ok, _ = self.garde("Pantalon cargo femme",
                           "https://fr.shein.com/Women-s-Y2K-Flap-Pocket-Loose-Wide-Leg-Parachute-Cargo-Pants-p-42784328.html")
        self.assertTrue(ok)

    def test_ecartes_coupe_etroite(self):
        for titre in ("Jean cargo skinny noir", "Pantalon cargo slim", "Pantalon cargo ajusté", "Pantalon cargo ajustée"):
            ok, raison = self.garde(titre)
            self.assertFalse(ok, titre)
            self.assertIn("coupe étroite", raison)

    def test_etroit_gagne_sur_large(self):
        ok, raison = self.garde("Jean cargo skinny", "https://fr.shein.com/Tall-Skinny-Stretch-Wide-Cargo-p-1.html")
        self.assertFalse(ok)
        self.assertIn("coupe étroite", raison)

    def test_pas_un_cargo(self):
        """Changé le 22/12/2026 : Yacine élargit la niche de Vittoria à l'outdoor, « Pantalon parachute large » est donc
        gardé (voir test_niche_vittoria.py). Un pantalon ni cargo ni outdoor reste écarté."""
        ok, raison = self.garde("Pantalon large fluide")
        self.assertFalse(ok)
        self.assertIn("ni cargo ni outdoor", raison)

    def test_coupe_non_dite(self):
        ok, raison = self.garde("Pantalon cargo taille haute noir")
        self.assertFalse(ok)
        self.assertIn("coupe", raison)

    def test_pas_de_faux_ami(self):
        ok, _ = self.garde("Pantalon cargo largeur réglable")     # « largeur » n'est pas « large »
        self.assertFalse(ok)


class TestS3MotsParDefaut(unittest.TestCase):
    def setUp(self):
        base.ecrire(comptes.CLE_TOUR, "")

    def test_cherche_seul(self):
        comptes = {"vittoria_nike": "M"}
        self.assertEqual(aiguillage.ordre_cherche("cherche", comptes), ("", "vittoria_nike"))
        self.assertEqual(aiguillage.ordre_cherche("Cherche", comptes), ("", "vittoria_nike"))

    def test_a_tour_de_role(self):
        vus = [chaine.mots_suivants("vittoria_nike") for _ in range(len(config.MOTS_RECHERCHE) + 1)]
        self.assertEqual(vus[:-1], config.MOTS_RECHERCHE)
        self.assertEqual(vus[-1], config.MOTS_RECHERCHE[0])
        self.assertIn("pantalon cargo parachute femme", config.MOTS_RECHERCHE)
        self.assertIn("pantalon cargo large femme", config.MOTS_RECHERCHE)


class TestRechercheAppliqueLeStyle(unittest.TestCase):
    """shein.chercher saute (et note « vu ») un article hors style, sans fausse page Shein."""
    def setUp(self):
        with base.connexion() as c:
            c.execute("DELETE FROM shein_vus WHERE compte='style_test'")
        config.TAILLE_COMPTE["style_test"] = "M"
        self.addCleanup(config.TAILLE_COMPTE.pop, "style_test")

    def article(self, produit, titre):
        return {"produit": produit, "titre_page": titre, "dispo": True, "photos": ["p%s.jpg" % produit],
                "prix": 1990, "url": "u"}

    def test_skinny_saute_parachute_garde(self):
        liens = ["https://fr.shein.com/a-p-11.html", "https://fr.shein.com/b-p-22.html"]
        articles = {liens[0]: self.article("11", "Jean cargo skinny noir"),
                    liens[1]: self.article("22", "Pantalon cargo parachute vert")}
        with mock.patch.object(shein, "liens_resultats", side_effect=[(liens, 0), ([], 0)]), \
             mock.patch.object(shein, "controler_connexion"), \
             mock.patch.object(shein, "lire_article", side_effect=lambda p, l, t: articles[l]):
            gardes = shein.chercher("pantalon cargo", "style_test", garder=3, page=object())
        self.assertEqual([a["produit"] for a in gardes], ["22"])
        self.assertTrue(shein.deja_vu("style_test", "11", None))     # le skinny ne sera plus rouvert


if __name__ == "__main__":
    unittest.main()
