"""Règle P5 (validée par Yacine le 22/12/2026).

  Le prix Shein est relu juste avant de publier. S'il a trop monté, on ne publie pas et Yacine est prévenu.
  « Trop monté » = au prix Shein du jour, notre prix affiché passerait sous le plancher (achat + 10 €, achat × 1,4).
  Le contrôle ne change JAMAIS notre prix ni le prix d'achat : il dit oui ou non.
  Page illisible ou vérification humaine : pas de prix lu = pas de publication. Rupture chez Shein : on publie, la
  pièce est déjà en main (règle P2).
"""
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401  (prépare une base de test)
from pilote import alertes, base, config, controle_prix, depot_prix, shein

N = iter(range(10**6))


class TestP5(unittest.TestCase):
    def setUp(self):
        self.id = "p5%d%d" % (time.time_ns(), next(N))
        depot_prix.creer(self.id, "Cargo kaki", "vittoria_nike")
        depot_prix.releve(self.id, 1000, "M")                    # achat 10 €, affiché 28,90 €, plancher 20 €
        self.fiche = {"id": self.id, "compte": "vittoria_nike", "titre": "Cargo kaki", "url": "https://x-p-1.html"}
        self.avant = dict(depot_prix.article(self.id))

    def controle(self, lu):
        lecteur = mock.Mock(side_effect=lu) if isinstance(lu, Exception) else mock.Mock(return_value=lu)
        self.lecteur = lecteur
        return controle_prix.ControlePrix(lecteur).verifier(self.fiche)

    def alerte(self):
        with base.connexion() as c:
            return c.execute("SELECT * FROM problemes WHERE cle=? AND regle_le IS NULL", ("prix_shein:" + self.id,)).fetchone()

    def test_prix_stable_ou_en_baisse(self):
        self.assertTrue(self.controle(1000).ok)
        self.assertTrue(self.controle(700).ok)
        self.assertIsNone(self.alerte())
        self.assertEqual(self.lecteur.call_args[0], ("https://x-p-1.html", "M"))

    def test_petite_hausse_encore_au_dessus_du_plancher(self):
        self.assertTrue(self.controle(self.avant["prix"] - 1000).ok)       # plancher pile égal à notre prix

    def test_trop_monte(self):
        v = self.controle(self.avant["prix"] - 999)                        # un centime de trop
        self.assertFalse(v.ok)
        self.assertIn("monté", v.raison)
        self.assertIn("Cargo kaki", self.alerte()["texte"])

    def test_ne_change_jamais_les_prix(self):
        for lu in (300, 1000, 5000, None, shein.Abandon("x")):
            self.controle(lu)
        self.assertEqual(dict(depot_prix.article(self.id)), self.avant)

    def test_alerte_fermee_quand_ca_redevient_bon(self):
        self.controle(5000)
        self.controle(1000)
        self.assertIsNone(self.alerte())

    def test_une_seule_alerte(self):
        with mock.patch.object(alertes, "signaler", wraps=alertes.signaler) as s:
            self.controle(5000)
            self.controle(5000)
        self.assertEqual(len({c[1]['cle'] for c in s.call_args_list}), 1)
        with base.connexion() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM alertes WHERE cle=?", ("prix_shein:" + self.id,)).fetchone()[0], 1)

    def test_illisible_ou_verification_bloque(self):
        for e in (shein.Verification("humain ?"), shein.ClicImpossible("fenêtre"), RuntimeError("réseau")):
            self.assertFalse(self.controle(e).ok, e)
        self.assertFalse(self.controle(controle_prix.PrixIllisible("x")).ok)

    @mock.patch.object(config, "STOCK_EXIGE", True)  # règle P2 en sommeil depuis le 22/12/2026 (Yacine) : testée allumée
    def test_rupture_chez_shein_ne_bloque_pas(self):
        v = self.controle(None)
        self.assertTrue(v.ok)
        self.assertIn("rupture", v.raison)

    def test_sans_prix_connu_jamais(self):
        self.fiche["id"] = self.id + "inconnu"
        self.assertFalse(self.controle(1000).ok)
        self.lecteur.assert_not_called()                                    # inutile d'ouvrir Shein

    def test_prix_a_la_main_plus_haut_debloque(self):
        self.assertFalse(self.controle(2500).ok)
        depot_prix.fixer_a_la_main(self.id, 3990)
        self.assertTrue(self.controle(2500).ok)


class FaussePage:
    def __init__(self, tailles, prix_):
        self.tailles, self.prix = tailles, prix_

    def evaluate(self, _):
        return {"tailles": self.tailles, "prix": self.prix, "titre": "x", "gal": [], "lang": "fr"}


class TestLecture(unittest.TestCase):
    def lire(self, tailles, prix_, clic=True):
        with mock.patch.object(shein, "aller") as aller, mock.patch.object(shein, "defiler"), \
             mock.patch.object(shein, "cliquer_texte", return_value=clic) as self.clic:
            r = controle_prix.lire_sur_shein("https://x-p-1.html", "M", page=FaussePage(tailles, prix_))
            aller.assert_called_once()
            return r

    def test_prix_dans_la_bonne_taille(self):
        self.assertEqual(self.lire([{"t": "36 (S)", "off": False}, {"t": "38 (M)", "off": False}], "12,49 €"), 1249)
        self.assertEqual(self.clic.call_args[0][1], "38 (M)")

    def test_rupture(self):
        self.assertIsNone(self.lire([{"t": "38 (M)", "off": True}], "12,49 €"))

    def test_page_sans_tailles_ou_sans_prix_est_illisible_pas_en_rupture(self):
        for tailles, prix_, clic in (([], "12,49 €", True), ([{"t": "M", "off": False}], "", True),
                                     ([{"t": "M", "off": False}], "12,49 €", False)):
            with self.assertRaises(controle_prix.PrixIllisible):
                self.lire(tailles, prix_, clic)


if __name__ == "__main__":
    unittest.main()
