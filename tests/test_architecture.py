"""Règles DEV1 et DEV2 (CLAUDE.md) : les fichiers de RÈGLES ne connaissent ni la base, ni une page, ni Telegram, ni Claude,
et ne lisent jamais l'heure ni le hasard eux-mêmes. Un fichier rangé entre dans RANGES et n'en ressort plus."""
import ast
import re
import unittest
from pathlib import Path

PILOTE = Path(__file__).resolve().parent.parent / "pilote"
# Règles pures : on n'enlève jamais un nom.
RANGES = {"prix", "calendrier", "style", "comptes", "rythme", "champs", "annonce", "redaction", "redaction_eden", "entrepot",
          "limites_shein"}
AUTORISES = RANGES | {"config"}
# Tout le reste de Python est interdit : la base, le réseau, les fichiers, l'heure…
PYTHON_PERMIS = {"re", "math", "statistics", "unicodedata", "collections", "dataclasses", "datetime", "zoneinfo", "random", "logging"}
HORLOGES = {"now", "today", "utcnow", "time", "time_ns", "monotonic"}
APPELS_INTERDITS = {"open", "eval", "exec", "compile", "__import__", "input"}


def modules_utilises(arbre):
    """(modules du bot, modules de Python), imports à l'intérieur des fonctions compris."""
    bot, python = set(), set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.ImportFrom) and (n.level or n.module.split(".")[0] == "pilote"):
            chemin = [m for m in (n.module or "").split(".") if m and m != "pilote"]
            bot |= {chemin[0]} if chemin else {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            python.add(n.module.split(".")[0])
        elif isinstance(n, ast.Import):
            for a in n.names:
                morceaux = a.name.split(".")
                bot.update(morceaux[1:2] or ["pilote"]) if morceaux[0] == "pilote" else python.add(morceaux[0])
    return bot, python


def horloges_ou_hasard_lus(arbre):
    """Les lignes qui lisent l'heure, le hasard ou un fichier. Seul hasard permis : random.Random(graine), toujours pareil."""
    lignes = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Attribute) and (n.attr in HORLOGES or (
                isinstance(n.value, ast.Name) and n.value.id == "random" and n.attr != "Random")):
            lignes.add(n.lineno)
        elif isinstance(n, ast.ImportFrom) and n.module == "random" or \
                isinstance(n, ast.Import) and any(a.name == "random" and a.asname for a in n.names):
            lignes.add(n.lineno)
        elif isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and n.func.id in APPELS_INTERDITS
                                          or isinstance(n.func, ast.Attribute) and n.func.attr == "Random" and not n.args):
            lignes.add(n.lineno)
    return sorted(lignes)


def fautes(texte):
    arbre = ast.parse(texte)
    bot, python = modules_utilises(arbre)
    return sorted(bot - AUTORISES) + sorted(python - PYTHON_PERMIS) + horloges_ou_hasard_lus(arbre)


class TestReglesPures(unittest.TestCase):
    def test_une_regle_ne_connait_pas_la_technique(self):
        for nom in RANGES:
            with self.subTest(nom):
                self.assertEqual(fautes((PILOTE / (nom + ".py")).read_text(encoding="utf-8")), [])

    def test_le_detecteur_detecte(self):
        """Il doit voir ce qu'il interdit, même caché dans une fonction (contournements trouvés par l'audit du 23/12/2026)."""
        for ligne in ("from . import base", "from pilote import base", "import pilote.base", "from .base import lire",
                      "from random import random", "import random as r", "random.random()", "random.Random()",
                      "from time import time", "time.time()", "import datetime as d; d.datetime.now()", "date.today()",
                      "import os", "import importlib", "import http.client", "import sqlite3", "open('x')"):
            with self.subTest(ligne):
                self.assertNotEqual(fautes("def f():\n    " + ligne), [])
        self.assertEqual(fautes("import re\nfrom . import config\nrandom.Random(graine).uniform(0, 1)"), [])

    def test_aucune_erreur_avalee_en_silence(self):
        """DEV7 : un `except` qui ne fait que `pass` cache une panne. Au minimum : une ligne au journal."""
        for f in PILOTE.glob("*.py"):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.ExceptHandler):
                    self.assertFalse(all(isinstance(b, ast.Pass) for b in n.body), "%s:%d" % (f.name, n.lineno))

    def test_un_seul_fichier_touche_la_table_des_prix(self):
        """publieur note la date de mise en ligne dans la même opération que l'annonce : c'est la seule exception."""
        for f in PILOTE.glob("*.py"):
            if f.stem not in ("depot_prix", "base", "publieur"):
                self.assertNotIn("prix_articles", f.read_text(encoding="utf-8"), f.name)

    def test_un_seul_fichier_ecrit_les_fiches(self):
        """publieur change le statut dans la même opération que la publication : c'est la seule exception."""
        ecrit = re.compile(r"(UPDATE|INTO|DELETE FROM) fiches\b")
        for f in PILOTE.glob("*.py"):
            if f.stem not in ("depot_fiches", "base", "publieur"):
                self.assertIsNone(ecrit.search(f.read_text(encoding="utf-8")), f.name)

    def test_les_ordres_ne_connaissent_pas_telegram(self):
        """Ils renvoient une phrase ; __main__ l'envoie."""
        for nom in ("ordres", "surveillance"):
            bot, _ = modules_utilises(ast.parse((PILOTE / (nom + ".py")).read_text(encoding="utf-8")))
            self.assertFalse(bot & {"telegram", "envoi", "__main__", "guichet_cartes", "courrier"}, nom)


if __name__ == "__main__":
    unittest.main()
