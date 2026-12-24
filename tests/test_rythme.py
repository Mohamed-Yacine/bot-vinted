"""Règle P4 (validée par Yacine le 22/12/2026) : le rythme de publication.

  - Entre 9 h et 22 h seulement. La journée commence à une heure un peu différente chaque jour.
  - Au plus le nombre d'annonces de la rampe, ce compte seulement : 1, puis 2, puis 3, puis 5 par jour, comptés à partir
    de la PREMIÈRE annonce (décidé par Yacine le 22/12/2026). Un jour sans annonce ne fait pas monter la rampe.
  - Un écart au hasard entre deux annonces (45 min à 1 h 30 ; 2 h 30 avant le 24/12/2026, changé par Yacine), gardé en mémoire : un redémarrage n'efface rien.
  - Le retard n'est jamais rattrapé en rafale.
"""
import random
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import test_pilote
from pilote import annonce, base, boutique, chaine, config, memoire_rythme, publication, rythme

C = "vittoria_nike"


def h(jour, heure, minute=0):
    return datetime(2027, 3, jour, heure, minute, tzinfo=ZoneInfo(config.FUSEAU)).timestamp()


def quand(t):
    return datetime.fromtimestamp(t, ZoneInfo(config.FUSEAU))


class _Base(unittest.TestCase):
    setUp = test_pilote.Test.setUp

    def publier(self, t, compte=C):
        boutique.annonce_publiee("a%s%s" % (compte, t), compte, "Cargo", 3000, publiee_le=t)
        memoire_rythme.rythme_de(compte).noter_passage(t)

    def permis(self, t, compte=C):
        return memoire_rythme.rythme_de(compte).permis(t)


class TestP4(_Base):
    def test_jamais_la_nuit(self):
        for heure, minute in ((0, 0), (5, 0), (8, 59), (21, 55), (22, 0), (23, 30)):
            ok, prochaine, raison = self.permis(h(10, heure, minute))
            self.assertFalse(ok, heure)
            self.assertGreater(prochaine, h(10, heure, minute))
            self.assertTrue(9 <= quand(prochaine).hour < 22, quand(prochaine))
        self.assertTrue(self.permis(h(10, 14))[0])

    def test_l_ouverture_change_chaque_jour_mais_pas_dans_la_journee(self):
        ouvertures = [memoire_rythme.rythme_de(C).ouverture(h(j, 12)) for j in range(1, 15)]
        self.assertGreater(len({quand(o).strftime("%H:%M") for o in ouvertures}), 5)
        self.assertTrue(all(quand(o).hour == 9 for o in ouvertures))
        self.assertEqual(memoire_rythme.rythme_de(C).ouverture(h(3, 12)), memoire_rythme.rythme_de(C).ouverture(h(3, 20)))
        self.assertNotEqual(memoire_rythme.rythme_de(C).ouverture(h(3, 12)), memoire_rythme.rythme_de("autre").ouverture(h(3, 12)))

    def test_ecart_irregulier_et_garde_en_memoire(self):
        ecarts = set()
        base_ = mock.patch.object(rythme.Rythme, "permises", return_value=9)      # l'écart seul, sans la rampe
        base_.start(), self.addCleanup(base_.stop)
        for j in range(1, 20):
            self.publier(h(j, 11))
            ok, prochaine, _ = self.permis(h(j, 11, 1))          # un nouvel objet : rien n'est gardé en mémoire vive
            self.assertFalse(ok)
            ecart = prochaine - h(j, 11)
            self.assertTrue(45 * 60 <= ecart <= 90 * 60, ecart)
            ecarts.add(round(ecart))
            self.assertFalse(self.permis(prochaine - 1)[0])
            self.assertTrue(self.permis(prochaine + 1)[0])
        self.assertGreater(len(ecarts), 15)

    def test_rampe(self):
        for jour, maximum in ((10, 1), (11, 2), (12, 3), (13, 5), (20, 5)):
            faites, t = 0, h(jour, 9)
            while t < h(jour, 23, 59):
                if self.permis(t)[0]:
                    self.publier(t)
                    faites += 1
                t += 60
            self.assertLessEqual(faites, maximum)
            self.assertGreaterEqual(faites, min(maximum, 3), jour)

    def test_un_jour_sans_annonce_ne_fait_pas_monter(self):
        self.assertEqual(chaine.permises(C, h(25, 12)), 1)            # compte créé depuis longtemps, rien publié : 1
        self.publier(h(10, 11))
        self.assertEqual([chaine.permises(C, h(j, 12)) for j in (10, 11, 20)], [1, 2, 2])

    def test_quota_atteint_demain(self):
        self.publier(h(11, 11))
        ok, prochaine, raison = self.permis(h(11, 18))
        self.assertEqual((ok, quand(prochaine).day), (False, 12))
        self.assertIn("1 annonce", raison)

    def test_les_comptes_ne_se_melangent_pas(self):
        self.publier(h(10, 11))
        self.assertTrue(self.permis(h(10, 11, 5), "autre_compte")[0])
        self.assertIsNone(base.lire(memoire_rythme.CLE % "autre_compte"))

    def test_le_retard_ne_part_pas_en_rafale(self):
        self.publier(h(10, 11))
        self.assertTrue(self.permis(h(12, 15))[0])                  # deux jours sans rien : UNE annonce…
        self.publier(h(12, 15))
        self.assertFalse(self.permis(h(12, 15, 1))[0])              # … puis de nouveau un écart


class TestUnSeulPassage(_Base):
    """publication.depart : la seule porte de sortie. Tout doit être vert en même temps."""

    def setUp(self):
        super().setUp()
        p = mock.patch.object(config, "VINTED_RELIE", True)
        p.start()
        self.addCleanup(p.stop)
        base.ecrire("publication", "on")
        self.a = annonce.Annonce("t", "d", ["x"], "Noir", "", "30,00")
        p = mock.patch.object(publication, "a_envoyer", return_value=[({"id": "1"}, self.a), ({"id": "2"}, self.a)])
        p.start()
        self.addCleanup(p.stop)

    def test_tout_vert_une_seule_annonce(self):
        d = publication.depart(C, h(10, 14))
        self.assertEqual((d.fiche["id"], d.annonce), ("1", self.a))

    def test_bloque(self):
        self.assertIsNone(publication.depart(C, h(10, 23)).fiche)                     # P4
        boutique.arreter_compte(C, "vérification")
        d = publication.depart(C, h(10, 14))
        self.assertIsNone(d.fiche)                                                      # P6
        self.assertIn("arrêté", d.raison)
        boutique.compte_reconnecte(C)
        self.assertTrue(publication.depart(C, h(10, 14)).fiche)
        publication.couper()
        self.assertIsNone(publication.depart(C, h(10, 14)).fiche)                     # P1

    def test_rien_a_envoyer(self):
        with mock.patch.object(publication, "a_envoyer", return_value=[]):
            self.assertIn("aucune annonce", publication.depart(C, h(10, 14)).raison)


if __name__ == "__main__":
    unittest.main()
