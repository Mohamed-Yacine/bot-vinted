"""Règles D1, D2, D3 (validées par Yacine le 21/12/2026) : la vue « détail » ne doit plus inventer la coupe.

Cause constatée sur la fiche n°14 : la photo « détail » de Shein n'était qu'un gros plan de poche. Le générateur
a inventé une jambe droite, et le contrôle (qui ne comparait qu'à ce gros plan) a dit « conforme ».
  D1. Pour la vue détail, le générateur reçoit aussi une photo complète du pantalon (la photo « face » du fournisseur).
  D2. Le contrôle de chaque vue compare aussi la photo fabriquée à cette photo complète.
  D3. Sans photo complète chez le fournisseur, la vue détail n'est pas faite.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import studio  # noqa: E402


REVEILLEES = []


def setUpModule():
    """Règle NM1 (Yacine, 23/12/2026) : plus de mannequin. Ces règles dorment ; elles restent testées allumées."""
    for nom, valeur in (("MANNEQUIN", True), ("VUES_ANNONCE", ["face", "plat", "plat_dos"])):
        p = mock.patch.object(studio, nom, valeur)
        p.start()
        REVEILLEES.append(p)


def tearDownModule():
    while REVEILLEES:
        REVEILLEES.pop().stop()


class _Dossier(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        self.refs = self.d / "references"
        self.refs.mkdir()
        for f in ("personne.png", "chambre.png", "parquet.png"):
            (self.refs / f).write_bytes(b"x")
        (self.refs / "fiche.txt").write_text("Basiques : débardeur gris\nChaussures : baskets grises\n")
        src = self.d / "fournisseur"
        src.mkdir()
        self.face, self.detail = src / "1_face.jpg", src / "2_detail.jpg"
        for f in (self.face, self.detail):
            f.write_bytes(b"x")


class TestD1Generateur(_Dossier):
    def test_detail_recoit_la_photo_complete(self):
        consigne, images = studio.images_de_vue("detail", self.refs, {"face": self.face, "detail": self.detail},
                                                "jogger vert", "a", "b", face_faite=None)
        self.assertEqual(images, [self.refs / "personne.png", self.refs / "chambre.png", self.detail, self.face])
        self.assertIn("Image 4", consigne)
        self.assertIn("bas des jambes", consigne)

    def test_les_autres_vues_ne_changent_pas(self):
        faite = self.d / "face.png"
        _, images = studio.images_de_vue("profil", self.refs, {"face": self.face, "profil": self.detail},
                                         "jogger vert", "a", "b", face_faite=faite)
        self.assertEqual(images, [self.refs / "personne.png", self.refs / "chambre.png", self.detail, faite])
        _, images = studio.images_de_vue("plat", self.refs, {"face": self.face}, "jogger vert", "a", "b", face_faite=None)
        self.assertEqual(images, [self.refs / "parquet.png", self.face])


class TestD3SansPhotoComplete(_Dossier):
    def test_detail_non_faite(self):
        with self.assertRaises(studio.VueImpossible) as e:
            studio.images_de_vue("detail", self.refs, {"detail": self.detail}, "jogger", "a", "b", face_faite=None)
        self.assertIn("photo complète", str(e.exception))

    def test_angle_absent_non_faite(self):
        with self.assertRaises(studio.VueImpossible) as e:
            studio.images_de_vue("dos", self.refs, {"face": self.face}, "jogger", "a", "b", face_faite=None)
        self.assertIn("pas de photo dos", str(e.exception))


class TestD2Controle(_Dossier):
    def test_references_du_controle(self):
        par_angle = {"face": self.face, "detail": self.detail}
        self.assertEqual(studio.references_controle("detail", "detail", par_angle), [self.detail, self.face])
        self.assertEqual(studio.references_controle("face", "face", par_angle), [self.face])   # pas de doublon
        self.assertEqual(studio.references_controle("plat", "face", par_angle), [self.face])

    def test_consigne_compare_au_pantalon_complet(self):
        photo = self.d / "photos" / "detail.png"
        c = studio.consigne_controle([self.detail, self.face], photo, "detail", "jogger vert")
        self.assertIn(str(self.detail), c)
        self.assertIn(str(self.face), c)
        self.assertIn("pantalon complet", c)
        self.assertIn("bas des jambes", c)

    def test_consigne_une_seule_reference(self):
        c = studio.consigne_controle([self.face], self.d / "face.png", "face", "jogger vert")
        self.assertIn(str(self.face), c)
        self.assertNotIn("pantalon complet", c)


class TestSeancePhoto(_Dossier):
    """De bout en bout, sans réseau : Codex et Claude sont remplacés par des faux.

    Modifié le 21/12/2026 : règles A1/A2 de Yacine, la vue détail n'est plus faite d'avance mais sur demande ;
    ces tests la demandent donc explicitement (vues=["face", "detail"]). D1 à D3 restent vraies."""
    def lancer(self, photos):
        art = {"titre": "Jogger cargo vert", "type": "bas", "controle": "jogger vert", "photos": photos}
        vus = []

        def faux_codex(consigne, fichier, images):
            fichier.write_bytes(b"png")
            return True

        def faux_controle(claude, fournisseurs, photo, vue, description):
            vus.append((vue, list(fournisseurs)))
            return {"conforme": True, "ecarts": ""}

        # Modifié le 21/12/2026 (règle PH1 de Yacine) : les photos portées passent aussi un 2e contrôle, celui de
        # la modèle ; le faux contrôleur le simule.
        with mock.patch.object(studio, "trouver_claude", return_value="claude"), \
             mock.patch.object(studio, "codex_image", side_effect=faux_codex), \
             mock.patch.object(studio, "controler", side_effect=faux_controle), \
             mock.patch.object(studio, "controler_modele", return_value={"conforme": True, "ecarts": ""}), \
             mock.patch.object(studio, "dire"):
            r = studio.fabriquer("test", self.d, self.refs, art, vues=["face", "detail"])
        return r, dict(vus)

    def test_detail_controle_avec_la_photo_complete(self):
        r, vus = self.lancer([{"url": "u1", "angle": "face", "coloris_vendu": True},
                              {"url": "u2", "angle": "detail", "coloris_vendu": True}])
        self.assertEqual(vus["detail"], [self.d / "fournisseur" / "2_detail.jpg", self.d / "fournisseur" / "1_face.jpg"])
        self.assertEqual(vus["face"], [self.d / "fournisseur" / "1_face.jpg"])

    def test_detail_sans_face_pas_faite(self):
        (self.d / "fournisseur" / "1_detail.jpg").write_bytes(b"x")
        r, vus = self.lancer([{"url": "u1", "angle": "detail", "coloris_vendu": True}])
        self.assertNotIn("detail", vus)
        self.assertTrue(any("detail" in n and "photo complète" in n for n in r["non_faites"]))


if __name__ == "__main__":
    unittest.main()
