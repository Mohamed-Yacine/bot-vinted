"""/photo (demandé par Yacine le 23/12/2026) : un vêtement qu'il a en main, posé sur son parquet.

  DC1. Le vêtement n'est jamais modifié : seul le fond change, par une vraie photo du parquet.
  DC2. Vêtement coupé par le bord de la photo : le bot le dit, et de quel côté.
  DC3. Détourage raté : pas de photo moche, un conseil pour la refaire.
  DC4. Une photo avec la légende /parquet devient le nouveau sol.
  DC5. Toute photo reçue d'un membre est traitée, une à la fois ; un inconnu est ignoré ; rien n'est publié.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

import test_pilote
from test_pilote import ADNENE, INTRUS, YACINE
from pilote import aiguillage, config, decor, detourage, photo_produit, publication
from pilote.telegram import ErreurTelegram, Telegram

BLEU, SOL = (20, 40, 160), (190, 170, 140)


def photo(boite=(200, 300, 600, 900), taille=(800, 1200)):
    i = Image.new("RGB", taille, (240, 240, 240))
    ImageDraw.Draw(i).rectangle(boite, fill=BLEU)
    return i


def masque(boite=(200, 300, 600, 900), taille=(800, 1200)):
    m = Image.new("L", taille, 0)
    ImageDraw.Draw(m).rectangle(boite, fill=255)
    return m


class TestDecor(unittest.TestCase):
    sol = Image.new("RGB", (900, 1200), SOL)

    def test_dc1_le_vetement_garde_ses_couleurs_et_le_fond_change(self):
        r = decor.composer(photo(), masque(), self.sol)
        self.assertEqual(r.size, (decor.LARGEUR, decor.HAUTEUR))
        self.assertEqual(r.getpixel((600, 800)), BLEU)
        self.assertEqual(r.getpixel((5, 5)), SOL)
        self.assertNotIn((240, 240, 240), {r.getpixel((x, 800)) for x in range(0, 1200, 1)})        # plus rien de l'ancien fond

    def test_dc1_proportions_gardees(self):
        r = decor.composer(photo((200, 500, 600, 700)), masque((200, 500, 600, 700)), self.sol)
        large = sum(r.getpixel((x, 800)) == BLEU for x in range(1200))
        haut = sum(r.getpixel((600, y)) == BLEU for y in range(1600))
        self.assertAlmostEqual(large / haut, 2, delta=0.1)

    def test_dc2_de_quel_cote(self):
        self.assertEqual(decor.coupes(masque()), [])
        self.assertEqual(decor.coupes(masque((0, 300, 600, 900))), ["à gauche"])
        self.assertEqual(decor.coupes(masque((200, 0, 799, 900))), ["en haut", "à droite"])
        self.assertEqual(decor.coupes(masque((200, 300, 600, 1199))), ["en bas"])

    def test_dc3_detourage_rate(self):
        for m in (Image.new("L", (800, 1200), 0), Image.new("L", (800, 1200), 255), Image.new("L", (800, 1200), 128),
                  masque((400, 600, 420, 620))):
            with self.assertRaises(decor.PhotoARefaire):
                decor.composer(photo(), m, self.sol)


class TestAiguillage(unittest.TestCase):
    def test_photo_ou_fichier(self):
        self.assertEqual(aiguillage.photo_recue({"photo": [{"file_id": "petite"}, {"file_id": "grande"}]}), "grande")
        self.assertEqual(aiguillage.photo_recue({"document": {"file_id": "f", "mime_type": "image/jpeg"}}), "f")
        self.assertIsNone(aiguillage.photo_recue({"document": {"file_id": "f", "mime_type": "application/pdf"}}))
        self.assertIsNone(aiguillage.photo_recue({"text": "photo"}))

    def test_parquet(self):
        self.assertTrue(aiguillage.est_parquet(" /Parquet "))
        for non in (None, "", "/photo", "chemise sur mon parquet"):
            self.assertFalse(aiguillage.est_parquet(non))


class TestTelegram(unittest.TestCase):
    def test_le_jeton_n_apparait_pas_dans_l_erreur(self):
        tg = Telegram("JETON-SECRET")
        with mock.patch.object(tg, "appel", return_value={"file_path": "x.jpg"}), \
             mock.patch("urllib.request.urlopen", side_effect=OSError("https://api.telegram.org/file/botJETON-SECRET/x.jpg")), \
             self.assertRaises(ErreurTelegram) as e:
            tg.telecharger("f", "/tmp/rien")
        self.assertNotIn("JETON-SECRET", str(e.exception))


class TestPilote(unittest.TestCase):
    ecrit = test_pilote.Test.ecrit

    def setUp(self):
        test_pilote.Test.setUp(self)
        photo_produit.sol().parent.mkdir(parents=True)
        Image.new("RGB", (900, 1200), SOL).save(photo_produit.sol())
        self.image, self.masque = photo(), masque()
        self.tg.telecharger = lambda f, d: self.image.save(d, "JPEG")
        p = mock.patch.object(photo_produit.mettre_en_scene, "__defaults__", (lambda source, sortie: self.masque.save(sortie),))
        p.start()
        self.addCleanup(p.stop)

    def envoie(self, chat, **plus):
        self.p.traiter({"message": dict({"chat": {"id": chat, "type": "private"}, "from": {"id": chat},
                                         "photo": [{"file_id": "a"}]}, **plus)})

    def rendues(self):
        return [p for m, p in self.tg.envois if m == "sendPhoto"]

    def test_dc5_elle_revient_sur_le_parquet_et_rien_n_est_publie(self):
        for chat in (YACINE, ADNENE):
            self.envoie(chat)
        self.assertEqual([p["chat_id"] for p in self.rendues()], [YACINE, ADNENE])
        self.assertIn("rien n'est publié", self.rendues()[0]["caption"])
        self.assertFalse(publication.ouverte())
        faites = list(photo_produit.dossier().glob("*_studio.jpg"))
        self.assertEqual(len(faites), 2)
        with Image.open(faites[0]) as i:
            self.assertEqual(i.size, (decor.LARGEUR, decor.HAUTEUR))

    def test_dc5_un_inconnu_est_ignore(self):
        self.envoie(INTRUS)
        self.assertEqual(self.tg.envois, [])

    def test_dc2_coupee(self):
        self.masque = masque((0, 300, 600, 900))
        self.envoie(YACINE)
        self.assertIn("coupé à gauche", self.rendues()[0]["caption"])

    def test_dc3_un_morceau_manque_au_milieu(self):
        """Vu en vrai le 23/12/2026 : le kimono blanc sur un mur blanc a perdu son dos, sans un mot du bot."""
        ImageDraw.Draw(self.masque).rectangle((300, 350, 500, 900), fill=0)
        self.envoie(YACINE)
        self.assertIn("il manque sûrement un morceau", self.rendues()[0]["caption"])
        self.masque = masque()
        ImageDraw.Draw(self.masque).rectangle((380, 600, 420, 900), fill=0)          # deux jambes : normal
        self.envoie(YACINE)
        self.assertNotIn("morceau", self.rendues()[1]["caption"])

    def test_dc3_a_refaire(self):
        self.masque = Image.new("L", (800, 1200), 0)
        self.envoie(YACINE)
        self.assertEqual(self.rendues(), [])
        self.assertIn("Photo à refaire", self.tg.textes(YACINE)[-1])

    def test_dc4_nouveau_parquet(self):
        self.image = Image.new("RGB", (1200, 900), (90, 60, 30))
        self.envoie(YACINE, caption="/parquet")
        self.assertIn("Nouveau parquet", self.tg.textes(YACINE)[-1])
        i = Image.open(photo_produit.sol())
        self.assertLess(i.width, i.height)
        self.assertLess(i.getpixel((10, 10))[0], 110)

    def test_sans_parquet_il_le_demande(self):
        photo_produit.sol().unlink()
        self.envoie(YACINE)
        self.assertIn("/parquet", self.tg.textes(YACINE)[-1])

    def test_fichier_illisible(self):
        self.tg.telecharger = lambda f, d: Path(d).write_bytes(b"HEIC")
        self.envoie(YACINE)
        self.assertIn("lire ce fichier", self.tg.textes(YACINE)[-1])

    def test_panne_dite_et_notee(self):
        with mock.patch.object(photo_produit.mettre_en_scene, "__defaults__",
                               (mock.Mock(side_effect=detourage.ErreurDetourage("mémoire")),)), self.assertLogs("pilote", "ERROR"):
            self.envoie(YACINE)
        self.assertIn("pas pu préparer", self.tg.textes(YACINE)[-1])

    def test_slash_photo_explique(self):
        self.ecrit(YACINE, "/photo")
        self.assertIn("Envoie-moi la photo", self.tg.textes(YACINE)[-1])


class TestDetourage(unittest.TestCase):
    def test_panne_du_programme_a_part(self):
        with mock.patch.object(detourage, "MODELE", config.DATA / "absent.onnx"), tempfile.TemporaryDirectory() as d, \
             self.assertRaises(detourage.ErreurDetourage):
            detourage.detourer(Path(d) / "absente.jpg", Path(d) / "m.png")


if __name__ == "__main__":
    unittest.main()
