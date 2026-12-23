"""Règles PL1 à PL5 (validées par Yacine le 21/12/2026) : le plancher garanti en UN SEUL endroit.

Audit de Fable (point I3) : six fonctions écrivaient un prix chacune de leur côté, et plusieurs pouvaient
passer sous le plancher. Obligatoire AVANT d'ouvrir la publication sur Vinted.
  PL1. Un seul point d'écriture : toute écriture de prix passe par prix.au_dessus_du_plancher().
  PL2. Pas de prix d'achat connu, pas de prix à la main.
  PL3. « achat <payé> » recalcule le plancher ET remonte le prix affiché s'il est passé dessous.
  PL4. La grille ne peut jamais descendre sous le coefficient du plancher (1,4).
  PL5. Offres et baisses ne passent jamais sous le plancher, même si le prix affiché est déjà dessous.
"""
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401  (base de test)
from pilote import base, config, depot_prix, prix


class TestPL1UnSeulEndroit(unittest.TestCase):
    def test_fonction_de_garde(self):
        self.assertEqual(prix.au_dessus_du_plancher(3000, 4200), 4200)   # trop bas : remonté
        self.assertEqual(prix.au_dessus_du_plancher(5000, 4200), 5000)   # au-dessus : inchangé
        self.assertEqual(prix.au_dessus_du_plancher(4200, 4200), 4200)   # pile dessus : accepté
        self.assertIsNone(prix.au_dessus_du_plancher(None, 4200))

    def test_grille_basse_ne_passe_pas_sous_le_plancher(self):
        """Avec une grille à 1,3 (sous le coef 1,4), prix_affiche() tomberait sous le plancher."""
        basse = [(100, 1.3), (4000, 1.3)]
        self.assertGreaterEqual(prix.prix_affiche(4000, basse), prix.plancher(4000))

    def test_releve_ne_descend_jamais_sous_le_plancher(self):
        ident = "pl%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo plancher")
        with mock.patch.object(depot_prix, "grille", return_value=[(100, 1.3), (4000, 1.3)]):
            a = depot_prix.releve(ident, 4000, "M")
        self.assertGreaterEqual(a["prix"], a["plancher"])


class TestPL2PasDAchatPasDePrixALaMain(unittest.TestCase):
    def test_refuse_sans_plancher(self):
        ident = "pl2_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo sans achat %s" % ident)
        with self.assertRaises(prix.PrixInterdit) as e:
            depot_prix.fixer_a_la_main(ident, 500)
        self.assertIn("prix d'achat", str(e.exception))

    def test_accepte_une_fois_l_achat_connu(self):
        ident = "pl2b_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo avec achat %s" % ident)
        depot_prix.releve(ident, 1000, "M")
        a = depot_prix.fixer_a_la_main(ident, 2500)          # plancher = max(10+10, 14) = 20 €
        self.assertEqual(a["prix"], 2500)
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.fixer_a_la_main(ident, 1500)


class TestPL3AchatReel(unittest.TestCase):
    def test_remonte_le_prix_si_il_passe_sous_le_nouveau_plancher(self):
        ident = "pl3_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo achat réel %s" % ident)
        depot_prix.releve(ident, 1000, "M")                  # achat 10 € → prix 28,90, plancher 20 €
        avant = depot_prix.article(ident)["prix"]
        a, _ = depot_prix.achat_reel(ident, 3000)            # payé 30 € en vrai → plancher 42 €
        self.assertEqual(a["plancher"], 4200)
        self.assertGreaterEqual(a["prix"], 4200)
        self.assertGreater(a["prix"], avant)

    def test_ne_touche_pas_un_prix_deja_au_dessus(self):
        ident = "pl3b_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo achat réel ok %s" % ident)
        depot_prix.releve(ident, 1000, "M")
        avant = depot_prix.article(ident)["prix"]
        a, _ = depot_prix.achat_reel(ident, 900)             # payé moins cher : rien à remonter
        self.assertEqual(a["prix"], avant)

    def test_meme_un_prix_fixe_a_la_main_est_remonte(self):
        ident = "pl3c_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo manuel %s" % ident)
        depot_prix.releve(ident, 1000, "M")
        depot_prix.fixer_a_la_main(ident, 2500)
        a, _ = depot_prix.achat_reel(ident, 3000)            # plancher 42 € > 25 €
        self.assertGreaterEqual(a["prix"], 4200)


class TestPL4Recalage(unittest.TestCase):
    def test_jamais_sous_le_coefficient_du_plancher(self):
        ventes = [{"prix": 2890, "cout": 1000, "frais": 0, "premier_prix": 3290,
                   "vendu_le": time.time(), "annonce": "x"} for _ in range(10)]
        _, proposition = prix.bilan(ventes, [], [(100, 1.5), (4000, 1.5)])                 # ça traîne → −5 % → 1,425
        for _, m in proposition:
            self.assertGreaterEqual(m, config.PLANCHER["coef_min"])

    def test_le_plancher_du_coefficient_suit_la_config(self):
        self.assertEqual(config.PLANCHER["coef_min"], 1.4)


class TestPL5OffresEtBaisses(unittest.TestCase):
    def test_contre_offre_jamais_sous_le_plancher(self):
        """Cas limite : le prix affiché est DÉJÀ sous le plancher (Shein a monté entre-temps)."""
        for offre in (1000, 2000, 3000):
            for deja in (0, 1):
                quoi, montant = prix.repondre_offre(offre, prix=3000, plancher_=4200, contre_offres_deja=deja)
                if montant is not None:
                    self.assertGreaterEqual(montant, 4200, "offre=%d deja=%d → %s" % (offre, deja, quoi))

    def test_offre_acceptee_jamais_sous_le_plancher(self):
        quoi, montant = prix.repondre_offre(4100, prix=5000, plancher_=4200)
        self.assertNotEqual((quoi, montant), ("accepter", 4100))

    def test_offre_favoris_jamais_sous_le_plancher(self):
        self.assertGreaterEqual(prix.offre_favoris(3000, 4200), 4200)

    def test_baisse_jamais_sous_le_plancher(self):
        ident = "pl5_%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo baisse %s" % ident)
        depot_prix.releve(ident, 1000, "M")
        plancher_ = depot_prix.article(ident)["plancher"]
        self.assertFalse(depot_prix.baisse_verifiee(ident, 500, 500))   # une baisse à 5 €, sous le plancher de 20 €
        self.assertGreaterEqual(depot_prix.article(ident)["prix"], plancher_)

    def test_prochaine_baisse_s_arrete_au_plancher(self):
        self.assertIsNone(prix.prochaine_baisse(2000, 2000, 0))
        self.assertEqual(prix.prochaine_baisse(5000, 4200, 0), 4490)


class TestAucunPrixSousLePlancherEnBase(unittest.TestCase):
    """Balayage : après toutes ces manœuvres, aucun article de la base n'est sous son plancher."""
    def test_base_saine(self):
        with base.connexion() as c:
            mauvais = c.execute("SELECT id, prix, plancher FROM prix_articles "
                                "WHERE prix IS NOT NULL AND plancher IS NOT NULL AND prix < plancher").fetchall()
        self.assertEqual([dict(m) for m in mauvais], [])


if __name__ == "__main__":
    unittest.main()
