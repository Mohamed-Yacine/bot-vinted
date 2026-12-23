"""Demandes de Yacine du 21/12/2026, 23 h 18.

  PH3. La modèle est sportive mais féminine : bras, avant-bras et épaules fins et doux, jamais musclés ni secs, pas de
       buste en V. Dans la consigne du générateur ET dans le contrôle de la modèle.
  DS3. Quand la matière principale est le polyester, la description dit ses qualités (solide, sèche vite ; fluide et
       légère si c'est vrai) au lieu du mot « polyester ». Le champ Matériau de Vinted, lui, dit toujours Polyester,
       et la vraie composition reste dans la fiche et sur la carte Telegram.
"""
import unittest
from pathlib import Path

import test_pilote  # noqa: F401
from pilote import annonce, carte_fiche, redaction
from test_chaine import FICHE as FICHE_C
from test_description_liste import FICHE
from test_studio_modele import studio


def liste(**change):
    f = redaction.rediger({"taille": "M", "texte": "."}, demander=lambda *a, **k: dict(FICHE, **change))
    return f, [l for l in f["description"].splitlines() if l.startswith("• Matière")]


class TestPH3(unittest.TestCase):
    def test_generateur(self):
        r = Path("/r")
        for vue in ("face", "profil", "dos"):
            c, _ = studio.images_de_vue(vue, r, {a: r / a for a in ("face", "profil", "dos")}, "cargo", "haut", "baskets", r / "f.png")
            for mot in ("féminine", "avant-bras", "épaules", "jamais musclés", "en V"):
                self.assertIn(mot, c, vue)

    def test_controle(self):
        c = studio.consigne_modele(Path("/r/p.png"), Path("/p/f.png"), "face")
        for mot in ("féminine", "avant-bras", "biceps", "triceps", "épaules", "buste en V"):
            self.assertIn(mot, c)


class TestDS3(unittest.TestCase):
    def test_polyester(self):
        f, l = liste()
        self.assertEqual(l, ["• Matière : 100 % polyester, fluide, légère, solide et qui sèche vite"])      # AC1 (22/12/2026) : la fibre est dite ici…
        self.assertEqual(f["matiere"], "100 % polyester")                         # la vérité reste dans la fiche…
        self.assertIsNone(annonce.depuis_fiche(f, 3090, ["/p/face.png"]).materiau)              # … et la case Vinted reste vide
        self.assertIn("Matière : 100 % polyester", carte_fiche.texte_fiche(dict(FICHE_C, id="zz")))      # … et sur la carte

    def test_polyester_majoritaire(self):
        self.assertIn("sèche vite", liste(matiere="97 % polyester, 3 % élasthanne")[1][0])

    def test_autres_matieres_telles_quelles(self):
        for m in ("100 % coton", "52 % coton, 25 % polyester, 21 % viscose"):
            self.assertEqual(liste(matiere=m)[1], ["• Matière : " + m])

    def test_fluide_seulement_si_c_est_vrai(self):
        for change in ({"titre": "Jean cargo large noir M"}, {"description": "Un cargo en tissu épais et chaud."},
                       {"description": "Doublure polaire toute douce."}):
            self.assertEqual(liste(**change)[1], ["• Matière : 100 % polyester, solide et qui sèche vite"], change)

    def test_annonces_deja_ecrites(self):
        d = "Un cargo ample.\n\n• Type : Cargo ample kaki taille M 38\n• Matière : 100 % polyester\n• État : très bon état\n• Taille : M / 38"
        f = redaction.mettre_aux_regles(dict(FICHE, description=d))
        self.assertIn("• Type : Cargo ample kaki\n• Matière : 100 % polyester, fluide, légère, solide et qui sèche vite\n", f["description"])
        self.assertEqual(redaction.mettre_aux_regles(f)["description"], f["description"])


if __name__ == "__main__":
    unittest.main()
