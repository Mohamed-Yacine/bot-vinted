"""Audit du 21/12/2026, lot 3 : 4 images au plus par vue, et des consignes qui ne se contredisent pas."""
import json
import unittest
from pathlib import Path
from unittest import mock

import test_studio_modele
from test_studio_modele import studio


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


class TestQuatreImagesMax(test_studio_modele._Seance):
    def seance(self, generateur, verdict=None):
        art = {"titre": "Cargo", "type": "bas", "controle": "cargo", "photos": [{"url": "u1", "angle": "face", "coloris_vendu": True}]}
        self.consignes = []

        def codex(consigne, fichier, images):
            self.consignes.append((fichier.stem, consigne))
            ok = generateur(len(self.consignes))
            if ok:
                fichier.write_bytes(b"png")
            return ok
        with mock.patch.object(studio, "trouver_claude", return_value="claude"), mock.patch.object(studio, "dire"), \
             mock.patch.object(studio, "codex_image", side_effect=codex), \
             mock.patch.object(studio, "controler", side_effect=verdict or (lambda *a: {"conforme": True, "ecarts": ""})), \
             mock.patch.object(studio, "controler_modele", return_value={"conforme": True, "ecarts": ""}):
            return studio.fabriquer("test", self.d, self.refs, art, vues=["face"])

    def test_echecs_et_refus_melanges(self):
        n = iter(range(100))
        r = self.seance(lambda i: i % 2 == 0, lambda *a: {"conforme": False, "ecarts": "défaut n%d" % next(n)})
        self.assertLessEqual(r["generees"], 4)
        self.assertEqual(r["journal"][0]["essais"], r["generees"])       # le journal dit la vérité

    def test_quatre_refus_du_controle(self):
        r = self.seance(lambda i: True, lambda *a: {"conforme": False, "ecarts": "x"})
        self.assertEqual((r["generees"], r["journal"][0]["essais"], r["journal"][0]["livree"]), (4, 4, False))

    def test_les_consignes_se_cumulent(self):
        self.seance(lambda i: i != 1, lambda *a: {"conforme": len(self.consignes) == 3, "ecarts": "cordon vert"})
        self.assertIn("RECADRAGE", self.consignes[1][1])
        self.assertIn("RECADRAGE", self.consignes[2][1])
        self.assertIn("cordon vert", self.consignes[2][1])


class TestConsignesCoherentes(unittest.TestCase):
    def controle(self, vue):
        return studio.consigne_controle([Path("/f/1.jpg")], Path("/p/x.png"), vue, "cargo")

    def generation(self, vue, cle="x"):
        r = Path("/r")
        pa = {a: Path("/f/%s.jpg" % a) for a in ("face", "dos", "profil", "detail")}
        return studio.images_de_vue(vue, r, pa, "cargo", "haut", "baskets", Path("/p/face.png"), cle=cle)[0]

    def test_cadrage_serre_accepte_par_les_deux_controles(self):
        c = self.controle("face")
        self.assertNotIn("aucun visage", c)
        self.assertIn("yeux", c)
        self.assertIn("bouche", c)

    def test_a_plat_ni_miroir_ni_telephone(self):
        for vue in ("plat", "plat_dos"):
            self.assertNotIn("miroir", self.controle(vue))
            self.assertNotIn("femme", self.controle(vue))

    def test_dos_generateur_et_controle_d_accord(self):
        self.assertIn("tourné vers le miroir", self.controle("dos"))
        self.assertNotIn("jamais devant elle", self.controle("dos"))
        self.assertNotIn("au-dessus de l'épaule", self.controle("dos"))

    def test_detail_est_un_gros_plan(self):
        g, c = self.generation("detail"), self.controle("detail")
        self.assertIn("Gros plan", g)
        for faux in ("jusqu'aux baskets", "les deux mains visibles", "Son téléphone", "miroir"):
            self.assertNotIn(faux, g)
        self.assertNotIn("miroir", c)
        self.assertIn("si un téléphone", studio.consigne_modele(Path("/r"), Path("/p"), "detail"))

    def test_serre_dit_le_miroir_et_le_haut_peut_changer(self):
        serre = next(str(n) for n in range(50) if studio.cadrage_serre(str(n)))
        self.assertIn("grand miroir", self.generation("face", serre))
        self.assertIn("seule sa tenue change", self.generation("face", serre))

    def test_dernier_controle_accepte_le_cadrage_serre(self):
        from pilote import chaine, seance_photo
        with mock.patch.object(chaine.claude, "regarder") as regarder:
            seance_photo.controle_final({"titre": "t", "couleur": "c"}, Path("/d"), Path("/d/a.jpg"), Path("/d/b.jpg"))
        self.assertNotIn("sans visage visible", regarder.call_args.args[1])
        self.assertIn("yeux", regarder.call_args.args[1])


class TestVueSurDemande(test_studio_modele._Seance):
    def test_les_autres_photos_ne_sont_pas_oubliees(self):
        from pilote import seance_photo
        self.lancer([])
        art = {"titre": "Cargo", "type": "bas", "controle": "cargo", "photos": [
            {"url": "u1", "angle": "face", "coloris_vendu": True}, {"url": "u2", "angle": "dos", "coloris_vendu": True}]}

        def demande(verdict):
            with mock.patch.object(studio, "trouver_claude", return_value="claude"), mock.patch.object(studio, "dire"), \
                 mock.patch.object(studio, "codex_image", side_effect=lambda c, f, i: f.write_bytes(b"x") > 0), \
                 mock.patch.object(studio, "controler", return_value=verdict), \
                 mock.patch.object(studio, "controler_modele", return_value=verdict):
                return studio.fabriquer("t", self.d, self.refs, art, vues=["dos"])
        for verdict in ({"conforme": True, "ecarts": ""}, {"conforme": False, "ecarts": "raté"}):
            r = demande(verdict)
            self.assertEqual([p.stem for p in r["livrees"]], ["dos"] if verdict["conforme"] else [])
            repris = seance_photo.reprendre_studio(self.d)
            self.assertEqual([p.stem for p in repris["livrees"]], ["plat", "plat_dos"])   # NM1 : l'annonce, sans aucune photo portée
        vues = [v["vue"] for v in json.loads((self.d / "studio.json").read_text())["vues"]]
        self.assertEqual(len(vues), len(set(vues)))


if __name__ == "__main__":
    unittest.main()
