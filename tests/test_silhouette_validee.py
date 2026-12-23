"""Règle PH4 (21/12/2026) : Yacine a trouvé « parfaite » la photo portée du camouflage vert. Rangée sous
references/silhouette.png, elle donne la silhouette au générateur (dernière image) ET au contrôle de la modèle.
Sans ce fichier, tout marche comme avant."""
import unittest
from unittest import mock
from pathlib import Path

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


class TestPH4(test_studio_modele._Seance):
    def test_controle_compare_a_la_silhouette_validee(self):
        (self.refs / "silhouette.png").write_bytes(b"x")
        self.lancer([])
        self.assertEqual(self.appels_modele[0][1], self.refs / "silhouette.png")

    def test_generateur(self):
        pa = {a: Path("/f") / a for a in ("face", "dos", "detail")}
        def images(vue):
            return studio.images_de_vue(vue, self.refs, pa, "cargo", "haut", "baskets", Path("/p/face.png"))
        sans = {v: images(v) for v in ("face", "dos", "detail", "plat")}
        (self.refs / "silhouette.png").write_bytes(b"x")
        for v in ("face", "dos"):
            c, im = images(v)
            self.assertEqual(im, sans[v][1] + [self.refs / "silhouette.png"])
            self.assertIn("DERNIÈRE image", c)
            self.assertIn("ni son pantalon", c)
        for v in ("detail", "plat"):
            self.assertEqual(images(v), sans[v])


if __name__ == "__main__":
    unittest.main()
