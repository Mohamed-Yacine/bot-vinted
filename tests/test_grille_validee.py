"""La grille validée par Yacine (recalage) passe partout avant celle de config.py (audit externe du 23/12/2026)."""
import json
import time
import unittest

import test_pilote  # noqa: F401  (base de test)
from pilote import base, boutique, config, depot_prix, ordres, recalage

VALIDEE = [(100, 9.0), (4000, 5.0)]                       # loin de config.GRILLE : impossible de les confondre
C = "vittoria_nike"


class TestGrilleValidee(unittest.TestCase):
    def setUp(self):
        for cle in ("recalage_carte", "recalage_grille", "grille"):
            self.addCleanup(base.ecrire, cle, "")
        base.ecrire("recalage_carte", "")
        base.ecrire("grille", json.dumps(VALIDEE))
        self.assertNotEqual(VALIDEE, list(config.GRILLE))

    def test_prix_affiche(self):
        self.assertEqual(depot_prix.prix_affiche(4000), 20090)                      # 40 € × 5

    def test_releve_et_coupon(self):
        ident = "g%d" % time.time_ns()
        depot_prix.creer(ident, "Cargo", C)
        a = depot_prix.releve(ident, 4000, "M", coupon=150, compte=C)
        self.assertEqual((a["prix"], a["coupon"]), (20090, 150))

    def test_commande_prix(self):
        avec = ordres.commande("prix", config.ADMIN)
        base.ecrire("grille", "")
        self.assertNotEqual(avec, ordres.commande("prix", config.ADMIN))

    def test_le_recalage_part_de_la_grille_validee(self):
        base.ecrire("recalage_fait", "0")
        for n in range(config.RECALAGE_TOUTES):
            boutique.enregistrer_vente("gv%d-%d" % (time.time_ns(), n), "test", "Cargo", 2990, cout=800)
        recalage.verifier_recalage()
        self.assertEqual([tuple(p) for p in json.loads(base.lire("recalage_grille"))], VALIDEE)   # « garder la grille »


if __name__ == "__main__":
    unittest.main()
