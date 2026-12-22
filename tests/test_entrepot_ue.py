"""Entrepôt UE (règle de Yacine, 22/12/2026) : TOUJOURS en entrepôt UE, dans LA taille vendue, pour le compte Eden.

  UE1. Shein peut avoir un article en entrepôt UE dans certaines tailles seulement : on regarde la taille vendue.
  UE2. La ligne « Expédié à partir de SHEIN Entrepôt UE » ne suffit pas : elle reste affichée pour une taille qui n'y est
       pas (vu en direct le 22/12/2026 sur 39009958, taille L).
  UE3. Pas sûr = pas pris. Vrai aussi pour un lien envoyé seul.
"""
import unittest
from pathlib import Path
from unittest import mock

import test_pilote  # noqa: F401
from pilote import config, entrepot, shein

PAGES = Path(__file__).resolve().parent / "pages"
OUI = "La sélection actuelle 38 (M) est éligible pour Prévue 6-7 j. ouvrés"
NON = "Le produit actuellement sélectionné 40/42 (L) n'est pas éligible pour Prévue 6-7 j. ouvrés."


def page(drapeau="true", expedie="Expédié à partir de <b>SHEIN</b> <span>Entrepôt UE</span>"):
    return ('<body>%s<p>Informations et obligations du vendeur</p></body><script>"skuMap":{"Taille__417,":"skuM","Taille__387,":'
            '"skuL"} "attr_value_id":"417","attr_value_name":"M" "attr_value_id":"387","attr_value_name":"L" '
            '"sku_code":"skuM","stock":"20","mall_stock":[{"mall_code":"1","isSupportQuickShip":%s}] '
            '"sku_code":"skuL","stock":"20","mall_stock":[{"mall_code":"1","isSupportQuickShip":false}]</script>' % (expedie, drapeau))


class TestVerdict(unittest.TestCase):
    def ok(self, *a):
        return entrepot.verdict(*a)[0]

    def test_la_taille_vendue_decide(self):
        self.assertTrue(self.ok(page(), "M", OUI))
        self.assertFalse(self.ok(page(), "L", NON))
        self.assertFalse(self.ok(page(), "L", ""))

    def test_les_deux_sources_se_contredisent(self):
        self.assertFalse(self.ok(page(), "M", NON))
        self.assertFalse(self.ok(page("false"), "M", OUI))

    def test_pas_expedie_d_europe(self):
        self.assertFalse(self.ok(page(expedie="Expédié à partir de SHEIN"), "M", OUI))
        self.assertFalse(self.ok(page(expedie='<a href="#">Entrepôt UE</a> Expédié à partir de SHEIN'), "M", OUI))

    def test_pas_sur_pas_pris(self):
        ok, raison = entrepot.verdict("<p>page changée</p>", "M", "")
        self.assertFalse(ok)
        self.assertIn("M", raison)
        self.assertFalse(self.ok("Expédié à partir de SHEIN Entrepôt UE", "M", ""))
        self.assertTrue(self.ok("Expédié à partir de SHEIN Entrepôt UE", "M", OUI))     # la phrase de Shein suffit


class TestPagesReelles(unittest.TestCase):
    ATTENDU = {"39009958": {"M": True, "L": False, "XL": True}, "29315843": {"M": True, "S": False},
               "44244414": {"M": True, "XXL": False}, "227182274": {"M": False}, "579833477": {"M": False},
               "428378636": {"M": False}, "412572494": {"M": True}}

    def test_pages(self):
        lues = 0
        for produit, tailles in self.ATTENDU.items():
            f = PAGES / (produit + ".html")
            if not f.is_file():
                continue                            # les pages sont renouvelées : on teste celles qui sont encore là
            html, lues = f.read_text(errors="ignore"), lues + 1
            for taille, attendu in tailles.items():
                with self.subTest(produit=produit, taille=taille):
                    self.assertEqual(entrepot.verdict(html, taille)[0], attendu)

    def test_toute_page_reelle_repond(self):
        """Si Shein change sa page, ce test casse avant que le bot ne trouve plus rien."""
        for f in PAGES.glob("*.html"):
            html = f.read_text(errors="ignore")
            if '"attr_value_name":"M"' in html:
                self.assertIsNotNone(entrepot.drapeau(html, "M"), f.name)


class FaussePage:
    """Juste ce que lire_article demande à la page."""
    def __init__(self, html, phrase):
        self.html, self.phrase, self.clics = html, phrase, []
        self.keyboard = mock.Mock()

    def content(self):
        return self.html

    def evaluate(self, js):
        if js == entrepot.PHRASE_JS:
            return self.phrase
        if js == shein.LIRE_ARTICLE:
            return {"titre": "Pantalon", "gal": [], "tailles": [{"t": "48 (M)", "off": False}], "prix": "25,99€", "lang": "fr"}
        return "texte"


class TestLireArticle(unittest.TestCase):
    def lire(self, html, phrase):
        p = FaussePage(html, phrase)
        with mock.patch.object(shein, "aller"), mock.patch.object(shein, "defiler"), mock.patch.object(shein, "pause"), \
             mock.patch.object(shein, "garder_copie"), \
             mock.patch.object(shein, "cliquer_texte", side_effect=lambda pg, t, exact=True: p.clics.append(t) or True):
            return shein.lire_article(p, "https://fr.shein.com/a-p-77001.html", "M"), p

    def test_en_europe(self):
        a, _ = self.lire(page(), OUI)
        self.assertEqual(a["en_europe"], (True, ""))
        self.assertEqual(a["prix"], 2599)

    def test_non_apres_le_clic(self):
        a, _ = self.lire(page(), NON)
        self.assertFalse(a["en_europe"][0])

    def chercher(self, a, compte):
        a = dict(a, photos=["ue.jpg"])
        with mock.patch.dict(config.TAILLE_COMPTE, {compte: "M"}), mock.patch.object(shein, "lire_article", return_value=a), \
             mock.patch.object(shein.alertes, "noter") as noter:
            return shein.chercher(a["url"], compte, page=object()), [n.args[0] for n in noter.call_args_list]

    def test_eden_refuse_meme_un_lien_seul(self):
        a, _ = self.lire(page("false"), "")
        gardes, notes = self.chercher(a, "eden")
        self.assertEqual(gardes, [])
        self.assertIn("entrepôt UE", notes[0])

    def test_eden_garde_en_europe(self):
        a, _ = self.lire(page(), OUI)
        self.assertEqual(len(self.chercher(a, "eden")[0]), 1)

    def test_eden_refuse_si_pas_verifie(self):
        a, _ = self.lire(page(), OUI)
        del a["en_europe"]
        self.assertEqual(self.chercher(a, "eden")[0], [])

    def test_rien_ne_change_pour_les_autres(self):
        a, _ = self.lire(page("false"), "")
        self.assertEqual(len(self.chercher(a, "vittoria_nike")[0]), 1)


if __name__ == "__main__":
    unittest.main()
