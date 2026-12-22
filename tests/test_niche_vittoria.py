"""La niche de Vittoria (précisée par Yacine le 22/12/2026) : pantalons cargo ET outdoor amples, Y2K, vintage 90.

  S1 élargie : cargo, parachute, nylon, gorpcore, outdoor… à condition que ce soit un pantalon AMPLE, pour femme.
  N1. « vintage » se dit toujours « style vintage » : l'article est récent, il n'est pas d'époque.
  N2. « nylon » n'est écrit que si la vraie composition en contient (sur Shein, « nylon » est souvent du polyester).
"""
import unittest

import test_pilote  # noqa: F401
from pilote import champs, config, redaction, style
from test_description_liste import FICHE


class TestS1Elargie(unittest.TestCase):
    def test_outdoor_ample_garde(self):
        for t in ("Pantalon parachute large", "Pantalon outdoor en nylon ample", "Pantalon gorpcore baggy",
                  "Pantalon de randonnée ample", "Jogging en nylon large femme", "Pantalon utilitaire oversize",
                  "Pantalon ample multi-poches Y2K"):
            self.assertEqual(style.Style().verdict(t), (True, ""), t)

    def test_lien_anglais(self):
        self.assertTrue(style.Style().verdict("Pantalon femme", "https://fr.shein.com/Women-s-90s-Vintage-Hiking-Baggy-Pants-p-1.html")[0])

    def test_hors_niche(self):
        for t, mot in (("Pantalon large fluide", "ni cargo ni outdoor"), ("Jean baggy Y2K", "ni cargo ni outdoor"),
                       ("Pantalon de survêtement large", "ni cargo ni outdoor"),
                       ("Pantalon en nylon taille haute", "coupe"), ("Pantalon outdoor slim ample", "coupe étroite"),
                       ("Veste coupe-vent nylon ample", "pas un pantalon"), ("Short cargo large", "pas un pantalon"),
                       ("Jupe cargo ample", "pas un pantalon"), ("Ensemble veste et pantalon cargo ample", "pas un pantalon"),
                       ("Pantalon cargo ample pour hommes", "homme")):
            ok, raison = style.Style().verdict(t)
            self.assertFalse(ok, t)
            self.assertIn(mot, raison, t)

    def test_homme_dans_le_lien_mais_pas_women(self):
        v = lambda l: style.Style().verdict("Pantalon cargo ample", "https://fr.shein.com/%s-p-1.html" % l)[0]
        self.assertFalse(v("Men-s-Loose-Cargo-Pants"))
        self.assertTrue(v("Women-s-Loose-Cargo-Pants"))
        self.assertTrue(v("Unisex-Men-s-And-Women-s-Loose-Cargo-Pants"))

    def test_les_mots_de_recherche_couvrent_la_niche(self):
        tous = " ".join(config.MOTS_RECHERCHE).lower()
        for mot in ("cargo", "parachute", "baggy", "gorpcore", "y2k", "vintage 90", "nylon", "outdoor"):
            self.assertIn(mot, tous)
        self.assertTrue(all("femme" in m for m in config.MOTS_RECHERCHE))


class TestN1Vintage(unittest.TestCase):
    def test_style_oui_epoque_non(self):
        for t in ("Cargo style vintage 90", "Un esprit vintage années 90", "look Y2K et vintage", "Inspiration vintage 90s",
                  "• Style : Y2K, vintage 90"):
            self.assertEqual(redaction.phrases_interdites(t), [], t)
        for t in ("Pantalon cargo vintage 90", "Un vrai vintage.", "Style Y2K.\nPantalon vintage"):
            self.assertTrue(redaction.phrases_interdites(t), t)

    def test_la_ligne_style_garde_vintage(self):
        f = redaction.avec_liste(dict(FICHE, description="Un cargo.", style="Y2K, vintage 90"))
        self.assertIn("• Style : Y2K, vintage 90", f["description"])


class TestN2Nylon(unittest.TestCase):
    def rediger(self, matiere, titre="Pantalon outdoor nylon ample M", reecrit=None):
        def demander(systeme, message, schema, delai=None):
            if "texte" in schema["properties"]:
                self.message = message
                return {"texte": reecrit or titre}
            return dict(FICHE, titre=titre, matiere=matiere)
        return redaction.rediger({"taille": "M", "texte": "..."}, demander=demander)

    def test_vrai_nylon(self):
        for m in ("100 % nylon", "95 % Polyamide, 5 % élasthanne"):
            f = self.rediger(m)
            self.assertIn("nylon", f["titre"])
            self.assertFalse([d for d in f["doutes"] if "interdite" in d])

    def test_polyester_le_mot_est_reecrit_sinon_doute(self):
        self.assertEqual(self.rediger("100 % polyester", reecrit="Pantalon outdoor ample M")["titre"], "Pantalon outdoor ample M")
        self.assertIn("nylon", self.message)
        self.assertTrue(any("titre" in d for d in self.rediger("100 % polyester")["doutes"]))

    def test_carte_corrigee(self):
        r = champs.Regles({"id": "x", "url": "", "matiere": "100 % polyester"})
        with self.assertRaises(champs.Refus):
            r.verifier("titre", "Pantalon nylon ample")
        self.assertEqual(champs.Regles({"id": "x", "url": "", "matiere": "Nylon 100 %"}).verifier("titre", "Pantalon nylon ample"),
                         "Pantalon nylon ample")


if __name__ == "__main__":
    unittest.main()
