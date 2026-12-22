"""Règle P6 (validée par Yacine le 22/12/2026) : l'arrêt d'urgence sur Vinted.

  - Vérification « êtes-vous humain », déconnexion, ou page de vente qui n'est pas comme d'habitude : le bot s'arrête
    TOUT DE SUITE sur ce compte, garde la page ouverte, prévient une seule fois. Les autres comptes continuent.
  - Il ne clique jamais sur une vérification et ne tape jamais d'identifiant : c'est Yacine qui la passe.
  - Tant que le compte est arrêté, il n'ouvre même plus Vinted. L'arrêt survit à un redémarrage.
  - « compte ok » (Yacine seul) : le bot RELIT la page de vente avant de reprendre. Encore bloqué = il reste arrêté.
"""
import contextlib
import unittest
from pathlib import Path
from unittest import mock

import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import aiguillage, base, boutique, gardien, verrou, vinted

C = "vittoria_nike"


class Page:
    def __init__(self, texte="Vends ton article", formulaire=True, url=vinted.URL_VENDRE, humain=False):
        self.texte, self.formulaire, self.url, self.humain = texte, formulaire, url, humain
        self.actions, self.gardee = [], False
        self.keyboard = self.mouse = mock.Mock(side_effect=AssertionError("aucune touche, aucun clic"))

    def goto(self, url, **_):
        self.actions.append("ouvrir")

    def title(self):
        return "Vinted"

    def screenshot(self, path, **_):
        Path(path).write_bytes(b"x")

    def evaluate(self, js, *a):
        if js == vinted.FORMULAIRE_LA:
            return self.formulaire
        if js == gardien.PSEUDO:                 # règle MC3 (22/12/2026) : la page dit quel compte est connecté
            return C
        if js == gardien.MARQUER:
            self.gardee = True
            return None
        return self.texte


class _Base(unittest.TestCase):
    ecrit = test_pilote.Test.ecrit

    def setUp(self):
        test_pilote.Test.setUp(self)
        self.page, self.ouvertures = Page(), 0
        p = mock.patch.object(vinted.verifications.Detecteur, "verification_visible", lambda d: d.page.humain)
        p.start(), self.addCleanup(p.stop)
        p = mock.patch.object(gardien.Gardien, "ONGLET", staticmethod(self.onglet))
        p.start(), self.addCleanup(p.stop)
        p = mock.patch.object(gardien.time, "sleep")
        p.start(), self.addCleanup(p.stop)

    @contextlib.contextmanager
    def onglet(self, compte):
        self.ouvertures += 1
        yield self.page

    def entrer(self):
        with gardien.Gardien(C).page_de_vente() as page:
            return page

    def alertes(self):
        with base.connexion() as c:
            return c.execute("SELECT * FROM alertes WHERE type='compte'").fetchall()


class TestArret(_Base):
    def test_page_normale(self):
        self.assertIs(self.entrer(), self.page)
        self.assertTrue(boutique.compte_autorise(C))
        self.assertFalse(self.page.gardee)

    def test_chaque_probleme_arrete(self):
        for page, mot in ((Page(humain=True), "humain"), (Page(url="https://www.vinted.fr/member/signup"), "déconnecté"),
                          (Page("Accès restreint", formulaire=False), "pas comme d'habitude")):
            with self.subTest(mot):
                boutique.compte_reconnecte(C)
                self.page = page
                with self.assertRaises(gardien.CompteArrete):
                    self.entrer()
                self.assertFalse(boutique.compte_autorise(C))
                self.assertTrue(page.gardee)                       # la page reste ouverte pour Yacine
                self.assertIn(mot, self.alertes()[-1]["texte"])
                self.assertIn("compte ok", self.alertes()[-1]["texte"])

    def test_arrete_il_n_ouvre_plus_rien_et_ne_previent_qu_une_fois(self):
        self.page = Page(humain=True)
        for _ in range(3):
            with self.assertRaises(gardien.CompteArrete):
                self.entrer()
        self.assertEqual((self.ouvertures, len(self.alertes())), (1, 1))

    def test_verification_qui_arrive_pendant_le_remplissage(self):
        with self.assertRaises(gardien.CompteArrete):
            with gardien.Gardien(C).page_de_vente() as page:
                page.humain = True
                gardien.Gardien(C).controler(page)
        self.assertFalse(boutique.compte_autorise(C))

    def test_les_autres_comptes_continuent(self):
        self.page = Page(humain=True)
        with self.assertRaises(gardien.CompteArrete):
            self.entrer()
        self.assertTrue(boutique.compte_autorise("eden"))

    def test_un_seul_programme_par_compte(self):
        with verrou.un_seul("vinted_" + C):
            with self.assertRaises(verrou.Occupe):
                self.entrer()
        self.assertTrue(boutique.compte_autorise(C))              # occupé n'est pas un problème de compte


class TestCompteOk(_Base):
    def bloquer(self):
        self.page = Page(humain=True)
        with self.assertRaises(gardien.CompteArrete):
            self.entrer()

    def test_message(self):
        for t in ("compte ok", "Compte OK", " compte  ok "):
            self.assertTrue(aiguillage.est_compte_ok(t), t)
        for t in ("ok", "compte", "le compte est ok ?", "compte ok demain"):
            self.assertFalse(aiguillage.est_compte_ok(t), t)

    def test_relit_puis_reprend(self):
        self.bloquer()
        self.page = Page()
        self.ecrit(YACINE, "compte ok")
        self.assertTrue(boutique.compte_autorise(C))
        self.assertIn("reprend", self.tg.textes(YACINE)[-1])

    def test_encore_bloque_il_reste_arrete_sans_nouvelle_alerte(self):
        self.bloquer()
        self.ecrit(YACINE, "compte ok")
        self.assertFalse(boutique.compte_autorise(C))
        self.assertIn("encore", self.tg.textes(YACINE)[-1])
        self.assertEqual(len(self.alertes()), 1)

    def test_yacine_seul(self):
        self.bloquer()
        self.page = Page()
        self.ecrit(ADNENE, "compte ok")
        self.assertFalse(boutique.compte_autorise(C))

    def test_rien_d_arrete(self):
        self.ecrit(YACINE, "compte ok")
        self.assertIn("Aucun compte", self.tg.textes(YACINE)[-1])
        self.assertEqual(self.ouvertures, 0)


if __name__ == "__main__":
    unittest.main()
