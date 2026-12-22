"""Règle P10 (validée par Yacine le 22/12/2026) : pas de vraie photo de la pièce reçue, pas d'annonce.

  P10a. Une annonce ne part (et sa carte n'est proposée) que s'il y a au moins une vraie photo, envoyée par Telegram
        avec la légende « photo <article> ». Un album marche aussi : la légende vaut pour toutes ses photos.
  P10b. L'annonce ne contient QUE de vraies photos. Les images du studio et du fournisseur n'y vont jamais : Vinted
        refuse les photos que le vendeur n'a pas prises lui-même.
  P10c. Une photo ajoutée ou effacée après le ✅ : la carte n'est plus bonne, il en faut une nouvelle.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import test_carte_envoi
import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import __main__ as principal
from pilote import base, carte_envoi, config, publication, stock, vinted, vraies_photos
from pilote.telegram import ErreurTelegram

C, ID = test_carte_envoi.COMPTE, test_carte_envoi.ID


class _Base(test_carte_envoi._Base):
    def setUp(self):
        super().setUp()
        vraies_photos.effacer(C, ID)                                  # ici, on part sans aucune vraie photo
        self.tg.telecharger = lambda numero: b"image " + numero.encode()
        p = mock.patch.object(config, "VINTED_RELIE", True)
        p.start()
        self.addCleanup(p.stop)
        base.ecrire("publication", "on")
        stock.fixer(C, ID, 1)

    def photo(self, numero, legende=None, album=None, chat=YACINE):
        m = {"chat": {"id": chat, "type": "private"}, "from": {"id": chat},
             "photo": [{"file_id": "petite"}, {"file_id": numero}]}
        m.update({"caption": legende} if legende else {})
        m.update({"media_group_id": album} if album else {})
        self.p.traiter({"message": m})

    def noms(self):
        return [p.read_bytes() for p in vinted.photos_de({"compte": C, "id": ID})]

    def dernier(self, chat=YACINE):
        return self.tg.textes(chat)[-1]

    def vieillir(self):
        for p in vraies_photos.de(C, ID):
            os.utime(p, (time.time() - 3600,) * 2)


class TestP10aObligatoire(_Base):
    def test_sans_vraie_photo_pas_de_carte_et_on_dit_quoi_faire(self):
        with self.assertRaises(carte_envoi.PasPrete) as e:
            carte_envoi.proposer(C, ID)
        self.assertIn("photo 1475", str(e.exception))
        self.assertIn("il manque la vraie photo", publication.resume())

    def test_l_attente_ne_met_pas_l_article_de_cote(self):
        publication.proposer_cartes()
        self.assertFalse(publication.de_cote(C, ID))
        self.assertIsNone(carte_envoi.actuelle(C, ID))

    def test_la_photo_arrive_puis_la_carte(self):
        self.photo("A", "photo 1475")
        self.assertIn("1 vraie photo", self.dernier())
        publication.proposer_cartes()
        self.assertIsNone(carte_envoi.actuelle(C, ID))                # l'album est peut-être encore en route
        self.vieillir()
        publication.proposer_cartes()
        self.assertIsNotNone(carte_envoi.actuelle(C, ID))

    def test_adnene_peut_en_envoyer(self):
        self.photo("A", "Photo 1475", chat=ADNENE)
        self.assertEqual(self.noms(), [b"image A"])

    def test_album(self):
        self.photo("A", "photo 1475", album="g1")
        self.photo("B", album="g1")
        self.photo("X", album="autre")                                # un autre album sans légende : refusé
        self.assertEqual(self.noms(), [b"image A", b"image B"])
        self.assertIn("légende", self.dernier())

    def test_album_a_la_legende_ratee(self):
        self.photo("A", "photo 1475", album="g1")
        self.photo("B", "photo 9999", album="g2")
        self.photo("D", album="g2")                                   # surtout pas rangée avec l'article d'avant
        self.assertEqual(self.noms(), [b"image A"])

    def test_sans_legende_ou_article_inconnu(self):
        self.photo("A")
        self.assertIn("légende", self.dernier())
        self.photo("A", "photo 9999")
        self.assertIn("je ne trouve pas", self.dernier())
        self.assertEqual((self.noms(), self.ia.recus), ([], []))

    def test_la_meme_photo_deux_fois(self):
        self.photo("A", "photo 1475")
        self.photo("A", "photo 1475")
        self.assertEqual(len(self.noms()), 1)

    def test_telegram_en_panne(self):
        self.tg.telecharger = mock.Mock(side_effect=ErreurTelegram(0, "réseau"))
        self.photo("A", "photo 1475")
        self.assertIn("Renvoie-la", self.dernier())
        self.assertEqual(self.noms(), [])

    def test_pas_plus_de_vingt(self):
        for n in range(vraies_photos.MAX):
            vraies_photos.ajouter(C, ID, b"%d" % n)
        self.photo("A", "photo 1475")
        self.assertEqual(len(self.noms()), vraies_photos.MAX)
        self.assertIn("maximum", self.dernier())


class TestP10bRienDAutre(_Base):
    def test_les_images_du_studio_ne_partent_jamais(self):
        self.assertTrue((config.DATA / "articles" / ID / "photos" / "face.png").is_file())
        self.assertEqual(self.noms(), [])
        self.photo("A", "photo 1475")
        self.assertEqual(self.noms(), [b"image A"])

    def test_dans_l_ordre_d_envoi(self):
        for n in range(12):
            self.photo("n%02d" % n, "photo 1475")
        self.assertEqual(self.noms(), [b"image n%02d" % n for n in range(12)])


class TestP10cApresLAccord(_Base):
    def setUp(self):
        super().setUp()
        self.photo("A", "photo 1475")
        carte_envoi.proposer(C, ID)
        self.valide()
        self.assertTrue(publication.a_envoyer(C))

    def test_photo_ajoutee(self):
        self.photo("B", "photo 1475")
        self.assertEqual(publication.a_envoyer(C), [])

    def test_photos_effacees(self):
        self.ecrit(YACINE, "photo 1475 efface")
        self.assertEqual((self.noms(), publication.a_envoyer(C)), ([], []))


class TestRedemarrage(unittest.TestCase):
    """Le pilote recharge le code quand un fichier change, y compris dans commandes/, reglages/ et comptes/."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "pilote" / "commandes").mkdir(parents=True)
        (self.d / "pilote" / "a.py").write_text("x = 1")
        self.f = self.d / "pilote" / "commandes" / "b.py"
        self.f.write_text("x = 1")
        p = mock.patch.object(config, "DOSSIER", self.d)
        p.start()
        self.addCleanup(p.stop)

    def test_un_sous_dossier_compte(self):
        os.utime(self.f, (2e9, 2e9))
        self.assertEqual(principal.version_code(), 2e9)

    def test_une_erreur_dans_un_sous_dossier_bloque_le_redemarrage(self):
        self.assertTrue(principal.code_valide())
        self.f.write_text("x = (")
        self.assertFalse(principal.code_valide())


if __name__ == "__main__":
    unittest.main()
