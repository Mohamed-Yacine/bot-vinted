"""Le studio au masculin (compte Eden, demandes de Yacine du 22/12/2026) — et rien de changé pour Vittoria.

  EH1. Son visage n'est jamais visible, même en partie.
  EH3. Du torse aux chaussures, téléphone hors du cadre.
  EH4. Rien de lisse, rien qui fasse « IA » : consigne, grain de capteur, 3e contrôle.
  EH2. Toujours classe : style japonais / coréen, manches relevées, montre au poignet gauche.
"""
import re
import unittest
from pathlib import Path
from unittest import mock

import references_compte
import studio_homme
from test_studio_modele import _Seance, studio

R = Path("/r")
ANGLES = {a: R / a for a in ("face", "profil", "dos", "detail")}
FEMININ = re.compile(r"\b(elle|femme|vendeuse|féminine|la modèle|seule qui|tournée de|débardeur|baskets)\b", re.I)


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


def consigne(vue, cle="1", homme=True):
    return studio.images_de_vue(vue, R, ANGLES, "pantalon", "chemise noire", "derbies noires", R / "f.png", cle=cle,
                                cheveux="noirs", **({"homme": True} if homme else {}))[0]


class TestConsignes(unittest.TestCase):
    def test_tout_au_masculin(self):
        for vue in ("face", "profil", "dos", "detail", "plat"):
            for cle in map(str, range(6)):
                self.assertIsNone(FEMININ.search(consigne(vue, cle)), vue)
        c = studio.consigne_controle([R / "a", R / "b"], R / "p", "face", "pantalon", homme=True)
        self.assertIsNone(FEMININ.search(c))
        self.assertIsNone(FEMININ.search(studio_homme.consigne_modele(R / "p", R / "f", "face")))

    def test_eh1_eh3_ni_visage_ni_telephone(self):
        for vue in ("face", "profil", "dos"):
            for cle in map(str, range(6)):
                c = consigne(vue, cle)
                for mot in ("VISAGE N'EST JAMAIS VISIBLE", "TORSE AUX CHAUSSURES", "NI TÉLÉPHONE", "mêmes largeurs de jambe"):
                    self.assertIn(mot, c)
                self.assertNotIn("menton", c)
        controle = studio_homme.consigne_modele(R / "p", R / "f", "face")
        self.assertIn("aucun TÉLÉPHONE dans l'image", controle)

    def test_eh4_rien_de_lisse(self):
        for vue in ("face", "dos", "plat", "plat_dos", "detail"):
            c = consigne(vue)
            for mot in ("Grain de capteur", "rendu lisse ou plastique", "motif répété"):
                self.assertIn(mot, c, vue)
        self.assertIn("PAS symétrique", consigne("plat"))
        self.assertNotIn("Grain de capteur", consigne("plat", homme=False))

    def test_eh2_classe(self):
        for texte in (consigne("face"), studio_homme.consigne_modele(R / "p", R / "f", "face")):
            for mot in ("manches", "montre", "poignet gauche"):
                self.assertIn(mot, texte.lower())
        self.assertIn("japonais / coréen", consigne("face"))

    def test_vittoria_inchangee(self):
        c = consigne("face", homme=False)
        self.assertIn("vendeuse", c)
        self.assertNotIn("montre fine", c)
        self.assertIn("femme seule", studio.consigne_controle([R / "a"], R / "p", "face", "cargo"))


class TestGenreDuCompte(_Seance):
    def test_la_fiche_decide(self):
        eden = references_compte.profil_de("eden")
        for s in eden.styles:
            self.assertTrue(studio_homme.est_homme(eden.fiche("eden", s)))
        self.assertFalse(studio_homme.est_homme("Basiques : débardeur gris\nChaussures : baskets beige\n"))

    def seance(self, rendus, fiche="Genre : homme\nBasiques : chemise noire\nChaussures : derbies noires unies\n"):
        (self.refs / "fiche.txt").write_text(fiche)
        art = {"titre": "Pantalon", "type": "bas", "photos": [{"url": "u1", "angle": "face", "coloris_vendu": True}]}
        oui = {"conforme": True, "ecarts": ""}
        self.consignes = []
        with mock.patch.object(studio, "dire"), mock.patch.object(studio, "trouver_claude", return_value="claude"), \
             mock.patch.object(studio, "codex_image", side_effect=lambda c, f, i: self.consignes.append(c) or f.write_bytes(b"p") or True), \
             mock.patch.object(studio.grain, "appliquer") as self.grain, \
             mock.patch.object(studio, "controler", return_value=oui) as self.c1, \
             mock.patch.object(studio, "controler_modele", return_value=oui) as self.c2, \
             mock.patch.object(studio, "controler_rendu", side_effect=list(rendus)) as self.c3:
            return studio.fabriquer("eden", self.d, self.refs, art, vues=["face"])

    def test_seance_homme(self):
        self.seance([{"conforme": True, "ecarts": ""}])
        self.assertIn("vendeur lui-même", self.consignes[0])
        self.assertTrue(self.c1.call_args.kwargs["homme"])
        self.assertTrue(self.c2.call_args.kwargs["homme"])
        self.assertEqual(self.grain.call_count, 1)

    def test_eh4_trop_lisse_refaite(self):
        r = self.seance([{"conforme": False, "ecarts": "peau plastique"}, {"conforme": True, "ecarts": ""}])
        self.assertTrue(r["journal"][0]["livree"])
        self.assertIn("peau plastique", self.consignes[1])

    def test_eh4_pas_de_reponse_pas_livree(self):
        self.assertFalse(self.seance([None])["journal"][0]["livree"])

    def test_vittoria_sans_grain_ni_3e_controle(self):
        self.seance([], fiche="Basiques : débardeur gris\nChaussures : baskets beige\n")
        self.assertEqual((self.grain.call_count, self.c3.call_count), (0, 0))


class TestGrain(unittest.TestCase):
    def test_du_grain_mais_la_meme_couleur(self):
        try:
            from PIL import Image, ImageStat
        except ImportError:
            self.skipTest("Pillow absent")
        for couleur in ((190, 180, 165), (28, 28, 30), (150, 95, 60)):
            avant = Image.new("RGB", (400, 400), couleur)
            s = ImageStat.Stat(studio.grain.comme_un_telephone(avant))
            self.assertTrue(all(1 < e < 8 for e in s.stddev), s.stddev)
            self.assertTrue(all(abs(m - c) < 3 for m, c in zip(s.mean, couleur)), s.mean)


del _Seance      # sinon ses tests vides sont relus ici
if __name__ == "__main__":
    unittest.main()
