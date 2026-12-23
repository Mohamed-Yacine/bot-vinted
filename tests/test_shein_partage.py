"""Correction de P5 (22/12/2026) : le contrôle du prix respecte les mêmes limites que la recherche.

  - Shein n'est ouvert que par UN programme à la fois (recherche, contrôle du prix, script lancé à la main).
  - Le contrôle du prix est une visite : au plus une visite par heure, rien la nuit après trois vérifications.
    Il ne mange pas le quota des 20 recherches par jour.
  - « Trop tôt », « occupé » ou « vérification à passer » : on publie plus tard, ce n'est pas un problème de prix,
    donc pas d'alerte « article non publié ».
"""
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import test_pilote  # noqa: F401
from pilote import base, boutique, config, controle_prix, depot_prix, shein, verrou, visites_shein


def heure(h, m=0):
    return datetime(2027, 3, 10, h, m, tzinfo=ZoneInfo(config.FUSEAU)).timestamp()


class _Neuf(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(config, "DATA", Path(tempfile.mkdtemp()))
        p.start()
        self.addCleanup(p.stop)


class TestVerrou(_Neuf):
    def test_un_seul_a_la_fois_puis_libre(self):
        with verrou.un_seul("shein"):
            with self.assertRaises(verrou.Occupe):
                with verrou.un_seul("shein"):
                    pass
            with verrou.un_seul("autre"):
                pass
        with verrou.un_seul("shein"):
            pass

    def test_libere_apres_une_panne(self):
        with self.assertRaises(RuntimeError):
            with verrou.un_seul("shein"):
                raise RuntimeError
        with verrou.un_seul("shein"):
            pass

    def test_entre_deux_programmes(self):
        code = ("import sys; sys.path.insert(0, %r)\nfrom pathlib import Path\nfrom pilote import config, verrou\n"
                "config.DATA = Path(%r)\ntry:\n  with verrou.un_seul('shein'): print('PRIS')\nexcept verrou.Occupe: print('OCCUPE')"
                % (str(config.DOSSIER), str(config.DATA)))
        lancer = lambda: subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip()
        with verrou.un_seul("shein"):
            self.assertEqual(lancer(), "OCCUPE")
        self.assertEqual(lancer(), "PRIS")

    def test_la_session_shein_le_prend_avant_d_ouvrir_adspower(self):
        with mock.patch.object(shein, "profil", return_value="x"), mock.patch.object(shein.adspower, "ouvrir") as ouvrir, \
             verrou.un_seul("shein"):
            with self.assertRaises(shein.Abandon):            # la recherche sait déjà quoi faire d'un Abandon
                with shein.session():
                    pass
            ouvrir.assert_not_called()


class TestRythme(_Neuf):
    def test_une_visite_par_heure_dans_les_deux_sens(self):
        visites_shein.noter_recherche(heure(10))
        self.assertFalse(visites_shein.visite_permise(heure(10, 30))[0])
        self.assertTrue(visites_shein.visite_permise(heure(11, 1))[0])
        visites_shein.noter_visite(heure(11, 1))
        self.assertFalse(visites_shein.feu_vert(heure(11, 30))[0])
        self.assertTrue(visites_shein.feu_vert(heure(12, 2))[0])

    def test_ne_mange_pas_le_quota_de_recherches(self):
        for h in range(9, 15):
            visites_shein.noter_visite(heure(h))
        self.assertTrue(visites_shein.feu_vert(heure(16))[0])
        for minute in range(20):                       # 20 par jour depuis le 22/12/2026 (6 avant)
            visites_shein.noter_recherche(heure(9, minute))
        self.assertFalse(visites_shein.feu_vert(heure(16))[0])
        self.assertTrue(visites_shein.visite_permise(heure(16))[0])

    def test_trois_verifications_arretent_aussi_le_controle(self):
        base.ecrire("shein_verifs_" + boutique.jour(heure(10), "%Y-%m-%d"), "3")
        ok, quand, _ = visites_shein.visite_permise(heure(10))
        self.assertFalse(ok)
        self.assertGreater(quand, heure(23))


class TestLecteurPrudent(_Neuf):
    def setUp(self):
        super().setUp()
        self.lire = mock.Mock(return_value=1000)
        self.lecteur = controle_prix.LecteurPrudent(self.lire)

    def test_note_sa_visite_puis_attend(self):
        self.assertEqual(self.lecteur("u", "M"), 1000)
        with self.assertRaises(controle_prix.PlusTard):
            self.lecteur("u", "M")
        self.assertEqual(self.lire.call_count, 1)

    def test_occupe_ne_compte_pas_comme_une_visite(self):
        self.lire.side_effect = shein.Occupe("x")
        with self.assertRaises(controle_prix.PlusTard):
            self.lecteur("u", "M")
        self.assertTrue(visites_shein.visite_permise()[0])

    def test_c_est_bien_lui_qui_sert_par_defaut(self):
        self.assertIsInstance(controle_prix.ControlePrix().lecteur, controle_prix.LecteurPrudent)


class TestVerdictPlusTard(_Neuf):
    def test_pas_d_alerte_et_une_heure(self):
        depot_prix.creer("p1", "Cargo", "vittoria_nike")
        depot_prix.releve("p1", 1000, "M")
        f = {"id": "p1", "compte": "vittoria_nike", "titre": "Cargo", "url": "u"}
        demain = time.time() + 5000
        for e in (controle_prix.PlusTard(demain, "une seule visite par heure"), shein.Verification("humain ?")):
            v = controle_prix.ControlePrix(mock.Mock(side_effect=e)).verifier(f)
            self.assertFalse(v.ok)
            self.assertGreater(v.quand, time.time())
        with base.connexion() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM problemes").fetchone()[0], 0)

    def test_vrai_refus_n_a_pas_d_heure(self):
        depot_prix.creer("p2", "Cargo", "vittoria_nike")
        depot_prix.releve("p2", 1000, "M")
        f = {"id": "p2", "compte": "vittoria_nike", "titre": "Cargo", "url": "u"}
        self.assertIsNone(controle_prix.ControlePrix(mock.Mock(return_value=9000)).verifier(f).quand)


if __name__ == "__main__":
    unittest.main()
