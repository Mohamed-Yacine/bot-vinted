"""Tests sur de VRAIES pages Shein (copiées par Recuperer_pages_shein.command dans tests/pages/).

Pour chaque page : on doit savoir lire la galerie du coloris vendu, la matière et le tableau des tailles.
Quand Shein change sa page, on récupère les nouvelles pages et ces tests montrent tout de suite ce qui casse.
"""
import re
import unittest
from pathlib import Path

import test_pilote  # noqa: F401  (base de test)
from pilote import shein

PAGES = sorted((Path(__file__).resolve().parent / "pages").glob("*.html"))


class TestPagesReelles(unittest.TestCase):
    @unittest.skipUnless(PAGES, "aucune vraie page Shein dans tests/pages (lance Recuperer_pages_shein.command)")
    def test_chaque_page(self):
        for page in PAGES:
            html = page.read_text(errors="ignore")
            produit = page.stem
            with self.subTest(page=page.name):
                photos = shein.galerie_complete(html, produit)
                self.assertGreaterEqual(len(photos), 1, "galerie du coloris introuvable")
                self.assertTrue(all(re.match(r"https://img\.ltwebstatic\.com/.+_thumbnail_900x\.jpg$", p) for p in photos))
                donnees = shein.donnees_structurees(html, "M") + shein.donnees_structurees(html, "S")
                self.assertIn("MATIÈRE", donnees, "composition introuvable")


if __name__ == "__main__":
    unittest.main()
