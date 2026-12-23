"""Règles E1 et E2 (validées par Yacine le 21/12/2026) : l'état et la marque de l'annonce.

  E1. L'annonce est en « Très bon état » (choix de Yacine). La description ne dit donc plus « neuf, jamais porté » :
      une annonce qui se contredit elle-même attire l'œil.
  E2. Le champ marque de Vinted est « Sans marque ». Ces cargos n'ont pas d'étiquette de marque cousue :
      « Sans marque » est la réponse exacte. On n'écrit JAMAIS le nom d'une marque qui n'a pas fait le vêtement.
"""
import unittest

import test_pilote  # noqa: F401  (base de test)
from pilote import carte_fiche, config, redaction

FICHE_BRUTE = {
    "est_cargo": True, "titre": "Pantalon cargo parachute vert kaki M", "type": "bas", "taille": "M / 38",
    "couleur": "vert kaki", "matiere": "100 % polyester", "mesures": "hanches 106 cm",
    "description": "Pantalon cargo parachute vert kaki, neuf, jamais porté.\nCoupe ample, taille haute.",
    "doutes": [], "remarques": [],
}


def rediger(**change):
    brute = dict(FICHE_BRUTE, **change)
    reponses = [brute]

    def demander(systeme, message, schema, delai=None):
        if "texte" in schema["properties"]:                      # la relecture
            return {"texte": reponses[0]["description"].replace("neuf, jamais porté", "en très bon état")}
        return dict(reponses[0])

    return redaction.rediger({"taille": "M", "texte": "..."}, demander=demander)


class TestE1Etat(unittest.TestCase):
    def test_reglage(self):
        self.assertEqual(config.ETAT_ANNONCE, "Très bon état")

    def test_neuf_est_une_phrase_interdite(self):
        for phrase in ("neuf, jamais porté", "Pantalon NEUF", "jamais portée", "avec étiquette",
                       "neuve et jamais mise"):
            self.assertTrue(redaction.phrases_interdites(phrase), phrase)

    def test_tres_bon_etat_passe(self):
        self.assertEqual(redaction.phrases_interdites("Pantalon cargo vert, en très bon état."), [])

    def test_la_description_ne_dit_plus_neuf(self):
        f = rediger()
        self.assertEqual(redaction.phrases_interdites(f["description"]), [])
        self.assertNotIn("neuf", f["description"].lower())
        self.assertNotIn("jamais porté", f["description"].lower())

    def test_consigne_de_redaction(self):
        self.assertIn("très bon état", redaction.SYSTEME)
        self.assertNotIn("neuf, jamais porté", redaction.SYSTEME)


class TestE2Marque(unittest.TestCase):
    def test_reglage(self):
        self.assertEqual(config.MARQUE_ANNONCE, "Sans marque")

    def test_champ_marque(self):
        self.assertEqual(rediger()["marque"], "Sans marque")

    def test_aucune_marque_dans_la_description(self):
        f = rediger(description="Pantalon cargo vert kaki.\nMarque : Shein")
        self.assertNotIn("Shein", f["description"])

    def test_une_autre_marque_est_interdite(self):
        for phrase in ("Marque : Shein", "marque Japan Style", "Marque : Zara"):
            self.assertTrue(redaction.phrases_interdites(phrase), phrase)

    def test_la_carte_affiche_la_bonne_marque(self):
        ligne = carte_fiche.texte_fiche({"titre": "T", "description": "d", "taille": "M / 38", "couleur": "vert",
                                    "matiere": "100 % polyester", "marque": "Sans marque", "id": "zz"})
        self.assertIn("Marque : Sans marque", ligne)
        self.assertNotIn("Marque : Shein", ligne)


if __name__ == "__main__":
    unittest.main()


class TestRemiseAuxRegles(unittest.TestCase):
    """Les fiches écrites AVANT E1/E2 (ex. le jogger en jean noir) sont remises aux règles avant d'être publiées."""
    def test_vieille_fiche(self):
        vieille = {"titre": "Pantalon cargo jogger jean noir M / 38",
                   "description": "Pantalon cargo en jean noir neuf, jamais porté.\nCoupe jogger.\nMarque : Shein",
                   "doutes": [], "marque": "Shein"}

        def demander(systeme, message, schema, delai=None):
            texte = message.split("TEXTE :\n", 1)[1]
            return {"texte": texte.replace(" neuf, jamais porté", ", en très bon état")}

        f = redaction.mettre_aux_regles(vieille, demander=demander)
        self.assertEqual(f["marque"], "Sans marque")
        self.assertEqual(redaction.phrases_interdites(f["description"]), [])
        self.assertNotIn("Shein", f["description"])
        self.assertIn("très bon état", f["description"])
