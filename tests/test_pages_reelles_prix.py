"""Les vraies pages Shein, plus exigeant (22/12/2026) : la bonne taille, sa matière et assez de photos.

Un test sauté sans que personne ne le voie ne sert à rien : `outils/tests.sh` échoue si les pages manquent.
"""
import re
import unittest

import test_pilote  # noqa: F401
from pilote import shein
from test_pages_reelles import PAGES


class TestPagesReellesExigeant(unittest.TestCase):
    @unittest.skipUnless(PAGES, "aucune vraie page Shein dans tests/pages")
    def test_photos_et_composition(self):
        for page in PAGES:
            html = page.read_text(errors="ignore")
            with self.subTest(page=page.name):
                self.assertGreaterEqual(len(shein.galerie_complete(html, page.stem)), 3)
                matiere = next(l for l in shein.donnees_structurees(html, "M").split("\n") if l.startswith("MATIÈRE"))
                self.assertRegex(matiere, r"\d+\s*%")

    @unittest.skipUnless(PAGES, "aucune vraie page Shein dans tests/pages")
    def test_tableau_des_tailles_en_centimetres(self):
        avec = [p for p in PAGES if re.search(r"taille M : .*\d", shein.donnees_structurees(p.read_text(errors="ignore"), "M"))]
        self.assertGreaterEqual(len(avec), len(PAGES) - 2, "le tableau des tailles n'est presque plus lu")


if __name__ == "__main__":
    unittest.main()
