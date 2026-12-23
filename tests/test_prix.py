"""Tests des prix : grille, plancher, relevé, prix manuel, baisses, offres, recalage, commandes Telegram."""
import json
import time
import unittest

import test_pilote  # noqa: F401  (base de test)
from pilote import aiguillage, base, boutique, cartes, config, depot_prix, prix, recalage


class TestGrille(unittest.TestCase):
    def test_points_exacts(self):
        # Règle PL1 de Yacine (21/12/2026) : un prix ne passe jamais sous le plancher. Pour un achat à 1 €,
        # la grille donnait 6,90 €, sous le plancher de 11 € (achat + 10 €) : il est maintenant remonté.
        self.assertEqual(depot_prix.prix_affiche(100), 1190)     # 1 € : plancher 11 € → 11,90
        self.assertEqual(depot_prix.prix_affiche(1000), 2890)    # 10 € × 2,8 = 28,00 → 28,90
        self.assertEqual(depot_prix.prix_affiche(4000), 7290)    # 40 € × 1,8 = 72,00 → 72,90
        self.assertEqual(depot_prix.prix_affiche(8000), 14490)   # au-delà de 40 € : × 1,8

    def test_prorata(self):
        self.assertAlmostEqual(prix.multiplicateur(750, config.GRILLE), 3.2)        # entre 5 € (3,6) et 10 € (2,8)
        self.assertEqual(depot_prix.prix_affiche(732), 2390)               # Coolane : 23,64 → 23,90

    def test_arrondis(self):
        self.assertEqual(prix.au_90_dessus(3750), 3790)
        self.assertEqual(prix.au_90_dessus(3790), 3790)
        self.assertEqual(prix.au_90_dessous(3411), 3390)
        self.assertEqual(prix.au_90_dessous(3390), 3390)

    def test_plancher(self):
        self.assertEqual(prix.plancher(500), 1500)      # +10 € gagne
        self.assertEqual(prix.plancher(4000), 5600)     # × 1,4 gagne

    def test_grille_dans_un_seul_reglage(self):
        self.assertEqual(depot_prix.grille()[0], (100, 6.0))


class TestArticle(unittest.TestCase):
    def setUp(self):
        self.id = "t%d" % time.time_ns()
        depot_prix.creer(self.id, "Cargo test vert %s" % self.id)

    def test_pas_de_carte_sans_releve(self):
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.ligne_carte(self.id)

    def test_releve_trop_vieux(self):
        depot_prix.releve(self.id, 732, "M")
        with base.connexion() as c:
            c.execute("UPDATE prix_articles SET releve_le=? WHERE id=?", (time.time() - 25 * 3600, self.id))
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.ligne_carte(self.id)

    def test_ligne_carte(self):
        depot_prix.releve(self.id, 732, "M", coupon=150)
        ligne = depot_prix.ligne_carte(self.id)
        self.assertIn("en M", ligne)
        self.assertIn("23,90", ligne)
        self.assertIn("Plancher 17,32", ligne)
        self.assertIn("Marché —", ligne)

    def test_taille_hors_boutique(self):
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.releve(self.id, 732, "L")

    def test_marche_ne_change_pas_le_prix(self):
        depot_prix.releve(self.id, 732, "M")
        depot_prix.marche(self.id, [1500, 1800, 2000])
        self.assertEqual(depot_prix.article(self.id)["prix"], 2390)
        self.assertIn("18,00", depot_prix.ligne_carte(self.id))

    def test_prix_manuel_jamais_recalcule(self):
        depot_prix.releve(self.id, 732, "M")
        depot_prix.fixer_a_la_main(self.id, 2990)
        depot_prix.releve(self.id, 900, "M")
        self.assertEqual(depot_prix.article(self.id)["prix"], 2990)

    def test_prix_manuel_sous_plancher_refuse(self):
        depot_prix.releve(self.id, 732, "M")
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.fixer_a_la_main(self.id, 1500)

    def test_shein_augmente_on_remonte(self):
        depot_prix.releve(self.id, 732, "M")
        with base.connexion() as c:
            c.execute("UPDATE prix_articles SET publie_le=?, prix=1800 WHERE id=?", (time.time(), self.id))
        depot_prix.releve(self.id, 1200, "M")              # nouveau plancher 22 € > 18 €
        self.assertEqual(depot_prix.article(self.id)["prix"], depot_prix.prix_affiche(1200))
        self.assertTrue(any("remontés" in l for l in depot_prix.lignes_recap()))

    def test_achat_reel(self):
        depot_prix.releve(self.id, 732, "M")
        a, n = depot_prix.achat_reel(self.id, 650)
        self.assertEqual(a["achat"], 650)
        self.assertEqual(a["plancher"], 1650)


class TestBaissesOffres(unittest.TestCase):
    def test_deux_baisses_max_et_plancher(self):
        p1 = prix.prochaine_baisse(3790, 2200, 0)
        self.assertEqual(p1, 3390)
        p2 = prix.prochaine_baisse(p1, 2200, 1)
        self.assertEqual(p2, 2990)
        self.assertIsNone(prix.prochaine_baisse(p2, 2200, 2))
        self.assertEqual(prix.prochaine_baisse(2390, 2200, 0), 2200)   # s'arrête au plancher
        self.assertIsNone(prix.prochaine_baisse(2200, 2200, 0))

    def test_baisse_seulement_si_relue(self):
        i = "b%d" % time.time_ns()
        depot_prix.creer(i, "Cargo baisse %s" % i)
        depot_prix.releve(i, 1200, "S")
        self.assertFalse(depot_prix.baisse_verifiee(i, 3190, 2990))
        self.assertEqual(depot_prix.article(i)["baisses"], 0)

    def test_offres(self):
        self.assertEqual(prix.repondre_offre(3050, 3290, 2200), ("accepter", 3050))
        self.assertEqual(prix.repondre_offre(2200, 3290, 2200), ("contre", 3000))
        self.assertEqual(prix.repondre_offre(1500, 3290, 2200, contre_offres_deja=1), ("contre", 2200))
        self.assertEqual(prix.repondre_offre(1500, 3290, 2200, contre_offres_deja=2), ("refuser", None))

    def test_jamais_sous_plancher(self):
        for offre in range(100, 5000, 37):
            for deja in (0, 1, 2):
                for fav in (0, 50):
                    action, montant = prix.repondre_offre(offre, 2390, 2200, fav, deja)
                    if montant is not None:
                        self.assertGreaterEqual(montant, 2200)

    def test_pas_de_contre_offre_egale_a_l_offre(self):
        self.assertEqual(prix.repondre_offre(3000, 3290, 2200), ("accepter", 3000))

    def test_favoris_plus_souple(self):
        self.assertEqual(prix.repondre_offre(2900, 3290, 2200)[0], "contre")
        self.assertEqual(prix.repondre_offre(2900, 3290, 2200, favoris=40)[0], "accepter")


class TestRecalageEtTelegram(unittest.TestCase):
    def test_grille_change_seulement_apres_validation(self):
        avant = depot_prix.grille()
        for k in ("recalage_carte", "recalage_grille", "grille"):
            base.ecrire(k, "")
        base.ecrire("recalage_fait", "0")
        for n in range(10):
            boutique.enregistrer_vente("rv%d-%d" % (time.time_ns(), n), "test", "Cargo", 2990, cout=800)
        recalage.verifier_recalage()
        numero = int(base.lire("recalage_carte"))
        self.assertEqual(cartes.lire(numero)["type"], "finance")
        self.assertEqual(depot_prix.grille(), avant)
        cartes.changer(numero, "a_envoyer", "valide")
        recalage.verifier_recalage()
        self.assertEqual(depot_prix.grille(), [tuple(p) for p in json.loads(base.lire("recalage_grille"))])
        base.ecrire("grille", "")

    def test_ordres(self):
        self.assertEqual(aiguillage.ordre_prix("prix cargo vert 29,90"), ("prix", "cargo vert", "29,90"))
        self.assertEqual(aiguillage.ordre_prix("achat cargo vert 6,90 €"), ("achat", "cargo vert", "6,90"))
        self.assertIsNone(aiguillage.ordre_prix("prix"))
        self.assertIsNone(aiguillage.ordre_prix("prix de quoi ?"))
        self.assertEqual(aiguillage.commande("prix"), "prix")
        self.assertEqual(prix.lire_montant("29,90"), 2990)


if __name__ == "__main__":
    unittest.main()
