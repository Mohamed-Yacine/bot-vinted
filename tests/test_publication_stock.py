"""Règles P1 et P2 (validées par Yacine le 22/12/2026).

  P1. Rien ne part tant que Yacine n'a pas envoyé « publication on ». « publication off » coupe tout.
      Coupée par défaut. Tant que le bot ne sait pas publier (VINTED_RELIE), « on » est refusé et n'est PAS gardé en
      mémoire : sinon tout partirait tout seul le jour où la publication sera construite.
  P2. « stock <article> <nombre> » = le nombre de pièces que Yacine a vraiment. À zéro, l'article n'est pas publiable.
      Article = n° de carte, 4 derniers chiffres (ou plus) de sa référence Shein, ou mots du titre.
"""
import time
import unittest
from unittest import mock

import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import aiguillage, base, cartes, config, publication, stock

COMPTE = "vittoria_nike"


def fiche(id_, titre, statut="prete", carte=None, compte=COMPTE):
    with base.connexion() as c:
        c.execute("INSERT INTO fiches(id,compte,titre,statut,carte,cree_le) VALUES(?,?,?,?,?,?)",
                  (id_, compte, titre, statut, carte, time.time()))


class _Base(unittest.TestCase):
    setUp = test_pilote.Test.setUp
    ecrit = test_pilote.Test.ecrit

    def dernier(self, chat=YACINE):
        return self.tg.textes(chat)[-1]

    def relie(self, oui=True):
        p = mock.patch.object(config, "VINTED_RELIE", oui)
        p.start()
        self.addCleanup(p.stop)


class TestMessages(unittest.TestCase):
    def test_publication(self):
        self.assertEqual(aiguillage.ordre_publication("publication on"), "on")
        self.assertEqual(aiguillage.ordre_publication(" Publication  OFF "), "off")
        for t in ("publication", "publication on demain", "mets la publication on", "publication oui", ""):
            self.assertIsNone(aiguillage.ordre_publication(t), t)

    def test_stock(self):
        self.assertEqual(aiguillage.ordre_stock("stock 19 3"), ("19", 3))
        self.assertEqual(aiguillage.ordre_stock("Stock cargo kaki 0"), ("cargo kaki", 0))
        for t in ("stock", "stock 19", "stock 19 trois", "stock 19 -1", "stock 19 2,5", "mon stock 19 3", "stock 19 ²"):
            self.assertIsNone(aiguillage.ordre_stock(t), t)


class TestP1Interrupteur(_Base):
    def test_coupee_par_defaut(self):
        self.relie()
        self.assertFalse(publication.ouverte())

    def test_on_puis_off(self):
        self.relie()
        self.ecrit(YACINE, "publication on")
        self.assertTrue(publication.ouverte())
        self.ecrit(YACINE, "publication off")
        self.assertFalse(publication.ouverte())
        self.assertEqual(self.ia.recus, [])                    # jamais envoyé à Claude

    def test_seul_yacine_ouvre_mais_adnene_peut_couper(self):
        self.relie()
        self.ecrit(ADNENE, "publication on")
        self.assertFalse(publication.ouverte())
        self.assertIn("réservé", self.dernier(ADNENE))
        self.ecrit(YACINE, "publication on")
        self.ecrit(ADNENE, "publication off")
        self.assertFalse(publication.ouverte())

    def test_pas_encore_relie_refuse_et_rien_en_memoire(self):
        self.relie(False)      # depuis le 22/12/2026 le bot sait publier : le réglage est vrai par défaut
        self.ecrit(YACINE, "publication on")
        self.assertIn("pas encore", self.dernier())
        self.relie()                                           # le jour où la publication existe…
        self.assertFalse(publication.ouverte())                # … elle est toujours coupée

    def test_ouverte_en_base_mais_non_relie_reste_coupee(self):
        self.relie(False)
        base.ecrire("publication", "on")
        self.assertFalse(publication.ouverte())

    def test_valeur_abimee_vaut_coupee(self):
        self.relie()
        base.ecrire("publication", "oui")
        self.assertFalse(publication.ouverte())

    def test_etat(self):
        self.ecrit(YACINE, "publication")
        self.assertIn("coupée", self.dernier())


class TestP2Stock(_Base):
    def setUp(self):
        super().setUp()
        fiche("579833477", "Pantalon cargo noir droit")
        fiche("469411475", "Pantalon cargo kaki")

    def test_zero_par_defaut(self):
        self.assertEqual(stock.combien(COMPTE, "469411475"), 0)

    def test_par_les_derniers_chiffres(self):
        self.ecrit(YACINE, "stock 1475 3")
        self.assertEqual(stock.combien(COMPTE, "469411475"), 3)
        self.assertEqual(stock.combien(COMPTE, "579833477"), 0)
        self.assertIn("kaki", self.dernier())

    def test_le_nombre_remplace_l_ancien(self):
        self.ecrit(YACINE, "stock 1475 3")
        self.ecrit(ADNENE, "stock cargo kaki 1")
        self.assertEqual(stock.combien(COMPTE, "469411475"), 1)

    def test_par_numero_de_carte(self):
        n = cartes.creer("fiche", "Cargo ample")
        fiche("428378636", "Pantalon cargo noir ample", "doute", carte=n)
        self.ecrit(YACINE, "stock %d 2" % n)
        self.assertEqual(stock.combien(COMPTE, "428378636"), 2)

    def test_ambigu_ou_inconnu_ne_change_rien(self):
        for t in ("stock cargo 5", "stock 999 5", "stock 0000 5", "stock 77 5"):
            self.ecrit(YACINE, t)
            self.assertIn("❌", self.dernier(), t)
        self.assertEqual([stock.combien(COMPTE, i) for i in ("579833477", "469411475")], [0, 0])

    def test_fiche_refusee_introuvable(self):
        fiche("111118888", "Pantalon refusé", "refusee")
        self.ecrit(YACINE, "stock 8888 1")
        self.assertIn("❌", self.dernier())

    def test_nombre_absurde_refuse(self):
        self.ecrit(YACINE, "stock 1475 2990")
        self.assertIn("❌", self.dernier())
        self.assertEqual(stock.combien(COMPTE, "469411475"), 0)

    def test_deux_comptes_ne_se_melangent_pas(self):
        stock.fixer(COMPTE, "469411475", 2)
        self.assertEqual(stock.combien("autre", "469411475"), 0)

    def test_liste(self):
        self.ecrit(YACINE, "stock 1475 3")
        self.ecrit(YACINE, "stock")
        self.assertIn("1475", self.dernier())
        self.assertIn("3477", self.dernier())


class TestPubliables(_Base):
    def setUp(self):
        super().setUp()
        self.relie()
        fiche("469411475", "Kaki")
        fiche("579833477", "Noir")
        stock.fixer(COMPTE, "469411475", 1)

    def ids(self):
        return [f["id"] for f in publication.publiables(COMPTE)]

    def test_rien_si_coupee(self):
        self.assertEqual(self.ids(), [])

    @mock.patch.object(config, "STOCK_EXIGE", True)  # règle P2 en sommeil depuis le 22/12/2026 (Yacine) : testée allumée
    def test_seulement_ceux_en_stock(self):
        base.ecrire("publication", "on")
        self.assertEqual(self.ids(), ["469411475"])

    def test_doute_jamais_meme_en_stock_puis_ok_apres_validation(self):
        base.ecrire("publication", "on")
        n = cartes.creer("fiche", "Ample")
        fiche("428378636", "Ample", "doute", carte=n)
        stock.fixer(COMPTE, "428378636", 1)
        self.assertNotIn("428378636", self.ids())
        cartes.changer(n, "a_envoyer", "valide")
        self.assertIn("428378636", self.ids())


if __name__ == "__main__":
    unittest.main()
