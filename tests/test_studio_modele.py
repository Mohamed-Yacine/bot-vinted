"""Règles PH1 et PH2 (validées par Yacine le 21/12/2026, après un téléphone énorme sur une photo portée).

  PH1. Deuxième contrôle, séparé, UNIQUEMENT sur la modèle (photos portées) : téléphone de taille réelle, mains
       normales, même silhouette et mêmes proportions que la référence (pas de hanches ni fesses grossies), yeux
       jamais visibles, pose possible. Un défaut = photo refaite (3 essais), sinon écartée.
  PH2. Une photo portée sur deux (choix stable par article) est cadrée serré : coupée au niveau du nez,
       téléphone incliné vers le bas. Le bas du visage (bouche, menton) peut alors apparaître, JAMAIS les yeux.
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


class TestConsigneModele(unittest.TestCase):
    def test_ce_qu_il_regarde(self):
        c = studio.consigne_modele(Path("/r/personne.png"), Path("/p/face.png"), "face")
        for mot in ("/r/personne.png", "/p/face.png", "téléphone", "taille réelle", "mains", "silhouette",
                    "proportions", "hanches", "fesses", "yeux"):
            self.assertIn(mot, c)


class _Seance(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name) / "123456"
        self.refs = self.d.parent / "references"
        self.refs.mkdir(parents=True)
        for f in ("personne.png", "chambre.png", "parquet.png"):
            (self.refs / f).write_bytes(b"x")
        (self.refs / "fiche.txt").write_text("Basiques : débardeur gris\nChaussures : baskets beige\n")
        (self.d / "fournisseur").mkdir(parents=True)
        for n in ("1_face.jpg", "2_dos.jpg"):
            (self.d / "fournisseur" / n).write_bytes(b"x")

    def lancer(self, verdicts_modele):
        art = {"titre": "Cargo", "type": "bas", "controle": "cargo",
               "photos": [{"url": "u1", "angle": "face", "coloris_vendu": True},
                          {"url": "u2", "angle": "dos", "coloris_vendu": True}]}
        self.consignes, self.appels_modele = [], []
        verdicts = list(verdicts_modele)

        def codex(consigne, fichier, images):
            fichier.write_bytes(b"png")
            self.consignes.append((fichier.stem, consigne))
            return True

        def modele(claude, personne, photo, vue):
            self.appels_modele.append((vue, personne))
            return verdicts.pop(0) if verdicts else {"conforme": True, "ecarts": ""}

        with mock.patch.object(studio, "trouver_claude", return_value="claude"), \
             mock.patch.object(studio, "codex_image", side_effect=codex), \
             mock.patch.object(studio, "controler", return_value={"conforme": True, "ecarts": ""}), \
             mock.patch.object(studio, "controler_modele", side_effect=modele), \
             mock.patch.object(studio, "dire"):
            return studio.fabriquer("test", self.d, self.refs, art)


class TestPH1(_Seance):
    def test_seulement_les_photos_portees(self):
        self.lancer([])
        self.assertEqual([v for v, _ in self.appels_modele], ["face"])          # pas les vues à plat
        self.assertEqual(self.appels_modele[0][1], self.refs / "personne.png")

    def test_defaut_photo_refaite(self):
        r = self.lancer([{"conforme": False, "ecarts": "téléphone deux fois trop grand"}])
        face = [j for j in r["journal"] if j["vue"] == "face"][0]
        self.assertTrue(face["livree"])
        self.assertEqual(face["essais"], 2)
        refaites = [c for v, c in self.consignes if v == "face"]
        self.assertIn("téléphone deux fois trop grand", refaites[1])

    def test_trop_de_defauts_ecartee(self):
        r = self.lancer([{"conforme": False, "ecarts": "mains"}] * 10)
        face = [j for j in r["journal"] if j["vue"] == "face"][0]
        self.assertFalse(face["livree"])

    def test_pas_de_reponse_pas_livree(self):
        r = self.lancer([None])
        self.assertFalse([j for j in r["journal"] if j["vue"] == "face"][0]["livree"])


class TestPH2(unittest.TestCase):
    def test_une_sur_deux_stable(self):
        serres = [studio.cadrage_serre(str(n)) for n in range(200)]
        self.assertTrue(70 < sum(serres) < 130)
        self.assertEqual(studio.cadrage_serre("4242"), studio.cadrage_serre("4242"))

    def test_consigne_serree(self):
        refs, faite = Path("/r"), None
        par_angle = {"face": Path("/f/1_face.jpg")}
        large = next(str(n) for n in range(50) if not studio.cadrage_serre(str(n)))
        serre = next(str(n) for n in range(50) if studio.cadrage_serre(str(n)))
        c_serre, _ = studio.images_de_vue("face", refs, par_angle, "cargo", "haut", "baskets", faite, cle=serre)
        c_large, _ = studio.images_de_vue("face", refs, par_angle, "cargo", "haut", "baskets", faite, cle=large)
        self.assertIn("nez", c_serre)
        self.assertIn("incliné vers le bas", c_serre)
        self.assertIn("jamais les yeux", c_serre)
        self.assertNotIn("nez", c_large)
        for c in (c_serre, c_large):
            self.assertIn("taille réelle", c)          # PH1 aussi dans la consigne du générateur


if __name__ == "__main__":
    unittest.main()
