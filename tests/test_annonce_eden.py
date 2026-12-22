"""Étape 4 d'Eden (22/12/2026) : textes et catégorie Vinted pour homme. Rien ne change pour Vittoria.

  RE1. Au masculin. RE2. PAVTROS dans le titre, champ « Sans marque ». RE3. « M / 48 ». RE4. Hors niche = doute.
  CH1. Catégories Hommes (lues sur vinted.fr) : pantalons larges, jogging, jeans coupe droite.
  EH5. Avec un pantalon noir, toujours la chemise écrue ouverte sur le t-shirt blanc.
"""
import unittest
from unittest import mock

import references_compte
import test_pilote  # noqa: F401
from pilote import annonce, champs, chaine, comptes, redaction, redaction_eden
from test_studio_modele import studio

VELOURS = {"est_cargo": True, "titre": "Pantalon large velours côtelé noir PAVTROS homme M", "type": "bas", "taille": "M / 48",
           "couleur": "noir", "matiere": "100 % polyester", "description": "Un pantalon très large qui tombe bien.",
           "mesures": "Tour de taille 82 cm", "doutes": [], "remarques": [], "type_article": "Pantalon large en velours côtelé",
           "style": "streetwear, japonais", "arguments": ["Tombe très bien sur des derbies"]}


def fiche(compte="eden", **change):
    return dict(VELOURS, id="563084742", compte=compte, url="https://fr.shein.com/PAVTROS-Men-s-Pants-p-563084742.html", **change)


class TestRedaction(unittest.TestCase):
    def preparer(self, compte, **change):
        vus = []

        def demander(systeme, message, schema, delai=0):
            vus.append(systeme)
            return dict(VELOURS, **change)
        a = {"produit": "re_%s_%d" % (compte, len(change)), "taille": "M", "bouton_taille": "48 (M)", "prix": 1399, "photos": ["p"],
             "url": "u", "texte": "."}
        with mock.patch.object(redaction.claude, "_demander", side_effect=demander):
            return chaine.preparer(a, compte), vus

    def test_chacun_sa_consigne(self):
        self.assertEqual(self.preparer("eden")[1], [redaction_eden.SYSTEME])
        self.assertEqual(self.preparer("vittoria_nike")[1], [redaction.SYSTEME])

    def test_consigne_pour_homme(self):
        s = redaction_eden.SYSTEME
        for mot in ("AU MASCULIN", "PAVTROS", "M / 48", "pour homme", "VRAIE composition", "très bon état", "style vintage"):
            self.assertIn(mot, s)
        for mot in ("femme", "vendeuse", "cargo parachute"):
            self.assertNotIn(mot, s)

    def test_annonce_finie(self):
        f, _ = self.preparer("eden")
        self.assertEqual(f["doutes"], [])
        self.assertEqual(redaction.phrases_interdites(f["titre"] + "\n" + f["description"], f["matiere"]), [])
        self.assertIn("• Taille : M / 48", f["description"])
        self.assertIn("• Type : Pantalon large en velours côtelé", f["description"])
        self.assertNotIn("cm", f["description"])

    def test_re5_jamais_pretendre_l_avoir_porte(self):
        # Règle AC2 (22/12/2026) : les phrases ne sont plus publiées, elles ne peuvent donc plus rien prétendre.
        for d in ("Je le portais avec un gros sweat.", "Je le mets souvent avec des derbies."):
            f = self.preparer("eden", description=d)[0]
            self.assertIsNone(redaction_eden.FAUX_VECU.search(f["description"]), d)
            self.assertIsNotNone(redaction_eden.FAUX_VECU.search(d), d)
        self.assertTrue(redaction.phrases_interdites("Je l'ai porté deux fois."))      # déjà interdit pour tous
        for d in ("Ça va bien avec un gros sweat.", "Je le vends car il est trop grand."):
            self.assertIsNone(redaction_eden.FAUX_VECU.search(d), d)

    def test_hors_niche(self):
        self.assertIn(redaction_eden.HORS_NICHE, self.preparer("eden", est_cargo=False)[0]["doutes"])
        self.assertIn("cargo", " ".join(self.preparer("vittoria_nike", est_cargo=False)[0]["doutes"]))


class TestCategorieHomme(unittest.TestCase):
    def test_ch1(self):
        for titre, feuille in (("Pantalon large velours côtelé noir PAVTROS", "Pantalons à jambes larges"),
                               ("Jogging large gris PAVTROS", "Jogging"), ("Jean large noir PAVTROS", "Jeans coupe droite")):
            c = annonce.chemin_categorie(fiche(titre=titre))
            self.assertEqual((c[0], c[-1]), ("Hommes", feuille), titre)
        self.assertEqual(annonce.chemin_categorie(fiche())[2], "Pantalons")

    def test_vittoria_reste_femme(self):
        self.assertEqual(annonce.chemin_categorie(fiche("vittoria_nike"))[0], "Femmes")

    def test_annonce_complete(self):
        a = annonce.depuis_fiche(fiche(), 3590, ["/p/face.png"])
        self.assertEqual((a.taille, a.couleur, a.materiau, a.marque, a.problemes()), ("M", "Noir", None, "Sans marque", []))

    def test_correction_de_la_carte(self):
        self.assertEqual(champs.Regles(fiche()).categorie("jogging"), annonce.CATEGORIES_HOMME["Jogging"])
        with self.assertRaises(champs.Refus):
            champs.Regles(fiche("vittoria_nike")).categorie("jogging")


class TestEH5(unittest.TestCase):
    FICHE = references_compte.profil_de("eden").fiche("eden", references_compte.EDEN_STYLES[0])

    def test_pantalon_noir_chemise_ecrue(self):
        for article in map(str, range(12)):
            self.assertIn("écrue", studio.haut_porte(self.FICHE, article, "noir"))
        autres = {studio.haut_porte(self.FICHE, str(n), "beige") for n in range(30)}
        self.assertEqual(len(autres), 3)

    def test_vittoria_inchangee(self):
        f = "Hauts portés : a | b | c\nBasiques : x"
        for n in map(str, range(9)):
            self.assertEqual(studio.haut_porte(f, n, "noir"), studio.haut_porte(f, n))


if __name__ == "__main__":
    unittest.main()
