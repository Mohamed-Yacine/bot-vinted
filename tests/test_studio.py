"""Tests du studio photo : verrous c et d, et la ligne du récap du soir."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_pilote  # noqa: F401  (prépare une base de test)
from pilote import boutique

RACINE = Path(__file__).resolve().parent.parent


def lancer_studio(compte, dossier, comptes):
    env = dict(os.environ, STUDIO_COMPTES=str(comptes))
    r = subprocess.run([sys.executable, str(RACINE / "studio.py"), compte, str(dossier)],
                       capture_output=True, text=True, cwd=RACINE, env=env)
    return r.returncode, r.stderr + r.stdout


class TestStudio(unittest.TestCase):
    def lancer(self, article):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "article.json").write_text(json.dumps(article))
            return lancer_studio("inexistant", d, Path(d) / "comptes")

    def test_sans_references_rien(self):
        code, sortie = self.lancer({"titre": "x", "type": "bas", "photos": []})
        self.assertNotEqual(code, 0)
        self.assertIn("incomplètes", sortie)

    def test_recap_compte_le_studio(self):
        avant = boutique.studio_du_jour()
        boutique.noter_studio(4, 0)
        apres = boutique.studio_du_jour()
        self.assertEqual(apres["articles"], avant["articles"] + 1)
        self.assertEqual(apres["photos"], avant["photos"] + 4)
        self.assertIn("Studio photo", boutique.recap())


class TestVerrous(unittest.TestCase):
    """Verrous c et d, testés directement sur les règles du script."""
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        self.refs = self.d / "comptes" / "_test_verrous" / "references"
        self.refs.mkdir(parents=True, exist_ok=True)
        for f in ("personne.png", "chambre.png", "parquet.png"):
            (self.refs / f).write_bytes(b"x")
        (self.refs / "fiche.txt").write_text("Basiques : a\nChaussures : b\n")

    def lancer(self, article):
        (self.d / "article.json").write_text(json.dumps(article))
        return lancer_studio("_test_verrous", self.d, self.d / "comptes")

    def test_verrou_c_sans_titre(self):
        code, sortie = self.lancer({"titre": "", "type": "bas", "photos": [{"url": "u", "angle": "face", "coloris_vendu": True}]})
        self.assertNotEqual(code, 0)
        self.assertIn("verrou c", sortie)

    def test_verrou_c_sans_type(self):
        code, sortie = self.lancer({"titre": "Cargo", "photos": [{"url": "u", "angle": "face", "coloris_vendu": True}]})
        self.assertIn("verrou c", sortie)

    def test_verrou_d_autre_coloris(self):
        code, sortie = self.lancer({"titre": "Cargo", "type": "bas", "photos": [
            {"url": "u", "angle": "face", "coloris_vendu": True}, {"url": "v", "angle": "dos", "coloris_vendu": False}]})
        self.assertNotEqual(code, 0)
        self.assertIn("verrou d", sortie)


if __name__ == "__main__":
    unittest.main()
