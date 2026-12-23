"""Audit du 21/12/2026, lot 2 : « neuf », les marques et la relecture du formulaire Vinted."""
import tempfile
import unittest
from pathlib import Path

import test_pilote  # noqa: F401
from pilote import annonce, depot_prix, redaction, vinted
from test_annonce import FICHE as FICHE_A
from test_description_liste import FICHE


def rediger(reecrit=None, **change):
    def demander(systeme, message, schema, delai=None):
        return {"texte": reecrit if reecrit is not None else "inchangé SHEIN"} if "texte" in schema["properties"] else dict(FICHE, **change)
    return redaction.rediger({"taille": "M", "texte": "..."}, demander=demander)


class TestNeufEtMarquesPartout(unittest.TestCase):
    def test_arguments_et_style_interdits_retires(self):
        f = rediger(arguments=["Neuf avec étiquette", "Facile à porter"], style="style Zara", type_article="Cargo SHEIN EZwear")
        self.assertNotIn("✨", f["description"])                                             # règle AC2 (22/12/2026)
        for mot in ("neuf", "étiquette", "zara", "shein", "ezwear"):
            self.assertNotIn(mot, f["description"].lower())
        self.assertIn("• Type : Pantalon cargo parachute vert kaki", f["description"])      # retombe sur le titre

    def test_marque_seule_interdite(self):
        for t in ("SHEIN EZwear Pantalon cargo", "look Zara", "façon Nike", "Coolane cargo", "• Marque : EZwear", "ROMWE"):
            self.assertTrue(redaction.phrases_interdites(t), t)

    def test_pas_de_faux_positif(self):
        for t in ("Un style Japan Style et Y2K", "Le bouton est marqué", "Une coupe remarquable", "couleur mangue", "19 poches",
                  "Idéal pour la ville"):
            self.assertEqual(redaction.phrases_interdites(t), [], t)

    def test_marque_dans_le_titre(self):
        self.assertEqual(rediger("Pantalon cargo vert M", titre="SHEIN EZwear cargo vert M")["titre"], "Pantalon cargo vert M")
        f = rediger(titre="SHEIN EZwear cargo vert M")                                    # la réécriture échoue
        self.assertTrue(any("titre" in d for d in f["doutes"]))

    def test_puce_marque_retiree(self):
        f = rediger(description="Un cargo ample.\n• Marque : EZwear\n- marque : Bidule")
        self.assertNotIn("arque :", f["description"])

    def test_puces_de_claude_la_liste_est_ajoutee_quand_meme(self):
        f = rediger(description="Un cargo ample.\n• Très confortable")
        self.assertIn("• Matière : 100 % polyester, fluide, légère", f["description"])  # AC1 (22/12/2026)
        self.assertEqual(redaction.avec_liste(f)["description"], f["description"])


class TestRelectureStricte(unittest.TestCase):
    def setUp(self):
        self.a = annonce.depuis_fiche(FICHE_A, 890, ["/p/face.png", "/p/plat.png", "/p/plat_dos.png"])
        self.lu = {"titre": self.a.titre, "description": self.a.description, "prix": "8,90 €", "marque": "Sans marque",
                   "categorie": "Pantalons à jambes larges", "taille": "M", "etat": "Très bon état", "couleur": "Kaki",
                   "materiau": None, "colis_petit": True, "photos": 3}      # AC1 : case vide pour le polyester

    def test_tout_bon(self):
        for p in ("8,90 €", "8.90", "8,9\xa0€", "8,90"):
            self.assertEqual(vinted.ecarts(self.a, dict(self.lu, prix=p)), [], p)

    def test_chaque_faute_est_vue(self):
        for champ, faux in (("prix", "58,90 €"), ("prix", "890"), ("prix", ""), ("taille", "Sélectionne une taille"), ("taille", "XM"),
                            ("couleur", "Kaki, Vert"), ("couleur", None), ("photos", 0), ("photos", 2), ("photos", None),
                            ("categorie", "Jeans boyfriend"), ("materiau", "Polyester, Coton"), ("marque", "Sans marque connue")):
            self.assertTrue(vinted.ecarts(self.a, dict(self.lu, **{champ: faux})), "%s = %r" % (champ, faux))

    def test_vert_ne_vaut_pas_vert_fonce(self):
        a = annonce.depuis_fiche(dict(FICHE_A, couleur="vert"), 890, self.a.photos)
        self.assertTrue(vinted.ecarts(a, dict(self.lu, couleur="Vert foncé")))

    def test_jean_la_sous_categorie_est_verifiee(self):
        a = annonce.depuis_fiche(dict(FICHE_A, titre="Jean cargo large vert kaki M"), 890, self.a.photos)
        lu = dict(self.lu, titre=a.titre)
        self.assertEqual(vinted.ecarts(a, dict(lu, categorie="Jeans boyfriend")), [])
        for faux in ("Jeans skinny", "Sélectionne une catégorie", None):
            self.assertTrue(vinted.ecarts(a, dict(lu, categorie=faux)), faux)


class TestAnnonce(unittest.TestCase):
    def test_photo_a_plat_obligatoire(self):
        """Règle A1 changée par NM1 (Yacine, 23/12/2026) : à plat, plus jamais portée."""
        self.assertTrue(any("à plat" in p for p in annonce.depuis_fiche(FICHE_A, 3090, ["/p/face.png"]).problemes()))
        self.assertFalse(any("photo" in p for p in annonce.depuis_fiche(FICHE_A, 3090, ["/p/plat.png"]).problemes()))

    def test_nm1_une_ancienne_photo_portee_n_est_jamais_reprise(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "photos").mkdir()
            for n in ("face.png", "plat.png", "plat_dos.png"):
                (Path(d) / "photos" / n).write_bytes(b"x")
            self.assertEqual([p.name for p in vinted.photos_de({"dossier": d})], ["plat.png", "plat_dos.png"])

    def test_jean_dans_la_description_ne_change_pas_la_categorie(self):
        f = dict(FICHE_A, description="Plus léger qu'un jean, en très bon état.")
        self.assertEqual(annonce.chemin_categorie(f)[-1], "Pantalons à jambes larges")

    def test_fibre_la_plus_presente(self):
        self.assertEqual(annonce.materiau_vinted("65 % polyester et 35 % coton"), "Polyester")
        self.assertEqual(annonce.materiau_vinted("35 % coton, 65 % polyester"), "Polyester")

    def test_couleurs_accordees(self):
        self.assertEqual(annonce.couleur_vinted("gris argenté"), "Gris")
        self.assertEqual(annonce.couleur_vinted("argentée"), "Argenté")
        self.assertEqual(annonce.couleur_vinted("lilas"), "Lila")


class TestBaisseSansPlancher(unittest.TestCase):
    def test_refusee(self):
        depot_prix.creer("sans_plancher", "Cargo sans plancher")
        self.assertFalse(depot_prix.baisse_verifiee("sans_plancher", 100, 100))


if __name__ == "__main__":
    unittest.main()
