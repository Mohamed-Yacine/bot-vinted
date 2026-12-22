"""Règle DS1 (validée par Yacine le 21/12/2026) : les gens n'aiment pas lire, la description est en liste.

  2 à 4 phrases naturelles (style, confort, coupe), puis une liste à puces construite PAR LE CODE à partir de la fiche
  (type, vraie matière, couleur, style, état « très bon état », taille et mesures), puis 1 ou 2 arguments de vente.
  Toujours : aucune marque, jamais « neuf », jamais « authentique », rien d'inventé.
"""
import unittest

import test_pilote  # noqa: F401
from pilote import redaction

FICHE = {"est_cargo": True, "titre": "Pantalon cargo parachute vert kaki M / 38", "type": "bas", "taille": "M / 38",
         "couleur": "vert kaki", "matiere": "100 % polyester", "mesures": "hanches 106 cm, entrejambe 71,5 cm",
         "description": "Un cargo parachute fluide et léger, parfait pour un look streetwear.\nLa coupe ample tombe bien.",
         "type_article": "Pantalon cargo parachute", "style": "streetwear, Y2K",
         "arguments": ["Tendance et facile à porter", "Idée cadeau"], "doutes": [], "remarques": []}


# Modifié le 21/12/2026 au soir : règle DS2 de Yacine, plus de mesures dans l'annonce (données en message).
class TestListe(unittest.TestCase):
    def test_structure(self):
        # Modifié le 21/12/2026 (règle DS3 de Yacine) : le polyester est décrit par ses qualités, le champ Vinted dit Polyester.
        d = redaction.rediger({"taille": "M", "texte": "..."}, demander=lambda *a, **k: dict(FICHE))["description"]
        lignes = d.splitlines()
        self.assertTrue(lignes[0].startswith("• Type"))                     # AC2 (Yacine, 22/12/2026) : que les puces
        for attendu in ("• Type : Pantalon cargo parachute", "• Matière : 100 % polyester, fluide, légère, solide et qui sèche vite", "• Couleur : vert kaki",
                        "• Style : streetwear, Y2K", "• État : très bon état",
                        "• Taille : M / 38"):
            self.assertIn(attendu, lignes)
        self.assertNotIn("✨", d)
        self.assertEqual(redaction.phrases_interdites(d), [])

    def test_la_matiere_est_toujours_la_vraie(self):
        f = redaction.rediger({"taille": "M", "texte": "..."}, demander=lambda *a, **k: dict(FICHE, matiere="52 % coton, 48 % polyester"))
        self.assertIn("• Matière : 52 % coton, 48 % polyester", f["description"])

    def test_sans_style_ni_arguments(self):
        f = redaction.rediger({"taille": "M", "texte": "..."},
                              demander=lambda *a, **k: {k2: v for k2, v in FICHE.items() if k2 not in ("style", "arguments", "type_article")})
        self.assertIn("• Type : Pantalon cargo parachute vert kaki", f["description"])   # le titre sans la taille
        self.assertNotIn("• Style", f["description"])
        self.assertNotIn("✨", f["description"])

    def test_pas_deux_fois(self):
        f = redaction.rediger({"taille": "M", "texte": "..."}, demander=lambda *a, **k: dict(FICHE))
        self.assertEqual(redaction.avec_liste(f)["description"], f["description"])

    def test_vieille_fiche_recoit_la_liste(self):
        vieille = dict(FICHE, description="Pantalon cargo vert, en très bon état.")
        for k in ("style", "arguments", "type_article"):
            vieille.pop(k)
        f = redaction.mettre_aux_regles(vieille, demander=lambda *a, **k: {"texte": ""})
        self.assertIn("• État : très bon état", f["description"])

    def test_consigne(self):
        for mot in ("2 à 4 phrases", "type_article", "style", "arguments", "PAS de liste"):
            self.assertIn(mot, redaction.SYSTEME)
        for champ in ("type_article", "style", "arguments"):
            self.assertIn(champ, redaction.SCHEMA["properties"])


if __name__ == "__main__":
    unittest.main()
