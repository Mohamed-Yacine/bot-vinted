"""Règles A1 à A6 (validées par Yacine le 21/12/2026, d'après la vérité terrain d'Adnene : ça part plus vite).

  A1. Une annonce = 2 photos : à plat de face, à plat de dos (NM1, 23/12/2026 : plus de photo portée).
  A2. Les vues portées de dos et de profil (et le détail) ne sont plus faites d'avance : seulement sur demande.
  A3. La photo à plat de dos n'est faite que si le fournisseur a une photo de dos (verrou a).
  A4. Les photos à plat restent sur le parquet de la chambre (pas de tapis), format portrait 3:4.
  A5. À plat : vue de dessus au téléphone, lumière du jour, bien étalé sans gros plis, rien d'autre, ni texte ni logo.
  A6. Le pantalon reste identique au fournisseur ; la vue à plat de dos est contrôlée avec la photo de dos ET la face.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import studio  # noqa: E402


class _Seance(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        self.refs = self.d / "references"
        self.refs.mkdir()
        for f in ("personne.png", "chambre.png", "parquet.png"):
            (self.refs / f).write_bytes(b"x")
        (self.refs / "fiche.txt").write_text("Basiques : débardeur gris\nChaussures : baskets grises\n"
                                             "Aux pieds : baskets beige unies\n")
        (self.d / "fournisseur").mkdir()

    def lancer(self, angles, vues=None):
        photos = []
        for i, angle in enumerate(angles, 1):
            (self.d / "fournisseur" / ("%d_%s.jpg" % (i, angle))).write_bytes(b"x")
            photos.append({"url": "u%d" % i, "angle": angle, "coloris_vendu": True})
        art = {"titre": "Cargo parachute", "type": "bas", "controle": "cargo parachute", "photos": photos}
        self.generees, self.controles = {}, {}

        def faux_codex(consigne, fichier, images):
            fichier.write_bytes(b"png")
            self.generees[fichier.stem] = (consigne, list(images))
            return True

        def faux_controle(claude, fournisseurs, photo, vue, description):
            self.controles[vue] = list(fournisseurs)
            return {"conforme": True, "ecarts": ""}

        # Modifié le 21/12/2026 (règle PH1 de Yacine) : les photos portées passent aussi un 2e contrôle, celui de
        # la modèle ; le faux contrôleur le simule.
        with mock.patch.object(studio, "trouver_claude", return_value="claude"), \
             mock.patch.object(studio, "codex_image", side_effect=faux_codex), \
             mock.patch.object(studio, "controler", side_effect=faux_controle), \
             mock.patch.object(studio, "controler_modele", return_value={"conforme": True, "ecarts": ""}), \
             mock.patch.object(studio, "dire"):
            return studio.fabriquer("test", self.d, self.refs, art, vues=vues)

    def f(self, nom):
        return self.d / "fournisseur" / nom


class TestA1A2AnnonceParDefaut(_Seance):
    def test_deux_photos_sans_mannequin(self):
        r = self.lancer(["face", "dos", "profil", "detail"])
        self.assertEqual(sorted(self.generees), ["plat", "plat_dos"])
        self.assertEqual([p.name for p in r["livrees"]], ["plat.png", "plat_dos.png"])
        self.assertFalse(any("profil" in n or n.startswith("dos") for n in r["non_faites"]))   # pas « non faite » : pas demandée

    def test_nm1_jamais_de_photo_portee_meme_sur_demande(self):
        for vue in studio.VUES_PORTEES:
            with self.assertRaises(studio.Ecarte):
                self.lancer(["face", "dos", "profil", "detail"], vues=[vue])
            self.assertEqual(self.generees, {})

    @mock.patch.object(studio, "MANNEQUIN", True)                      # en sommeil depuis NM1
    @mock.patch.object(studio, "VUES_ANNONCE", ["face", "plat"])
    def test_a2_sur_demande(self):
        self.lancer(["face", "dos"])                                   # séance de l'annonce : la face existe
        self.lancer(["face", "dos"], vues=["dos"])                     # plus tard, une acheteuse demande le dos
        consigne, images = self.generees["dos"]
        self.assertIn(self.d / "photos" / "face.png", images)          # même scène que la photo de face déjà faite
        self.assertEqual(sorted(self.generees), ["dos"])

    def test_vue_inconnue_refusee(self):
        with self.assertRaises(studio.Ecarte):
            self.lancer(["face"], vues=["dessus"])


class TestA3SansDos(_Seance):
    def test_pas_de_plat_dos(self):
        r = self.lancer(["face", "profil"])
        self.assertEqual(sorted(self.generees), ["plat"])
        self.assertTrue(any(n.startswith("plat_dos") and "pas de photo dos" in n for n in r["non_faites"]))


class TestA4A5A6PlatDeDos(_Seance):
    def test_images_et_consigne(self):
        self.lancer(["face", "dos"])
        consigne, images = self.generees["plat_dos"]
        self.assertEqual(images, [self.refs / "parquet.png", self.f("2_dos.jpg"), self.f("1_face.jpg")])
        self.assertIn("DOS", consigne)
        self.assertIn("parquet", consigne)
        self.assertIn("portrait 3:4", consigne)
        self.assertIn("sans gros plis", consigne)
        self.assertNotIn("tapis", consigne)
        consigne_face, images_face = self.generees["plat"]
        self.assertEqual(images_face, [self.refs / "parquet.png", self.f("1_face.jpg")])
        self.assertIn("sans gros plis", consigne_face)

    def test_controle_dos_et_face(self):
        self.lancer(["face", "dos"])
        self.assertEqual(self.controles["plat_dos"], [self.f("2_dos.jpg"), self.f("1_face.jpg")])
        c = studio.consigne_controle([self.f("2_dos.jpg"), self.f("1_face.jpg")], self.d / "p.png", "plat_dos", "cargo")
        self.assertIn("aucun pied", c)
        self.assertNotIn("bande décorative", c)          # pas de chaussures à contrôler à plat


if __name__ == "__main__":
    unittest.main()
