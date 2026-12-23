"""Règles de Yacine (22/12/2026, 23 h 02) :

  AC1. Matière principale polyester : la case « Matériau » de Vinted reste vide, « car c'est déjà dans le descriptif ».
       Donc le descriptif le dit toujours : la ligne « • Matière » commence par la vraie composition.
  AC2. La description ne garde QUE la liste à puces : ni phrases au-dessus, ni ligne « ✨ ».
  AC3. Le prix qui sera mis sur Vinted est en haut de la carte, avec l'achat, le plancher et la marge ; ✏️ le change.
"""
import unittest
from unittest import mock

import test_carte_envoi
import test_pilote  # noqa: F401
from test_carte_envoi import COMPTE, ID
from test_description_liste import FICHE
from test_pilote import YACINE
from pilote import annonce, carte_envoi, claude, depot_prix, redaction, seance_photo


def rediger(**change):
    return redaction.rediger({"taille": "M", "texte": "."}, demander=lambda *a, **k: dict(FICHE, **change))


def matiere(f):
    return next(l for l in f["description"].split("\n") if l.startswith("• Matière"))


class TestAC1(unittest.TestCase):
    def test_case_vide_pour_le_polyester_et_lui_seul(self):
        for m, voulu in (("100 % polyester", None), ("97 % polyester, 3 % élasthanne", None), ("100 % coton", "Coton"),
                         ("52 % coton, 48 % polyester", "Coton"), ("100 % nylon", "Nylon")):
            self.assertEqual(annonce.depuis_fiche(rediger(matiere=m), 3090, ["/p/face.png"]).materiau, voulu, m)

    def test_le_descriptif_dit_toujours_la_vraie_composition(self):
        self.assertEqual(matiere(rediger()), "• Matière : 100 % polyester, fluide, légère, solide et qui sèche vite")
        self.assertIn("97 % polyester, 3 % élasthanne", matiere(rediger(matiere="97 % polyester, 3 % élasthanne")))
        self.assertEqual(matiere(rediger(matiere="100 % coton")), "• Matière : 100 % coton")

    def test_une_ancienne_annonce_se_met_a_la_regle(self):
        for qualites in ("fluide, légère, solide et qui sèche vite", "solide et qui sèche vite"):
            f = dict(FICHE, description="• Type : Cargo\n• Matière : %s\n• État : très bon état" % qualites)
            une = redaction.mettre_aux_regles(f)
            self.assertEqual(matiere(une), "• Matière : 100 % polyester, " + qualites)
            self.assertEqual(redaction.mettre_aux_regles(une)["description"], une["description"])


class TestAC2(unittest.TestCase):
    def test_que_des_puces(self):
        for l in rediger()["description"].split("\n"):
            self.assertTrue(l.startswith("• "), l)

    def test_ancienne_fiche(self):
        f = dict(FICHE, description="Un cargo ample.\nSuper.\n\n• Type : Cargo\n• État : très bon état\n\n✨ Facile à porter")
        self.assertEqual(redaction.mettre_aux_regles(f)["description"], "• Type : Cargo\n• État : très bon état")

    def test_une_phrase_jamais_publiee_ne_fait_pas_douter(self):
        appels = []

        def demander(*a, **k):
            appels.append(a)
            return dict(FICHE, description="Neuf, jamais porté.")
        f = redaction.rediger({"taille": "M", "texte": "."}, demander=demander)
        self.assertEqual((f["doutes"], len(appels)), ([], 1))

    def test_le_controle_des_photos_garde_les_details(self):
        """Les phrases ne sont plus publiées, mais le contrôle des photos s'en sert encore (coupe, poches, cordon)."""
        import json
        f = rediger()
        self.assertIn("La coupe ample tombe bien", f["details"])
        f.update(id="ac2", compte=COMPTE, doutes=[])
        studio = mock.Mock(Ecarte=type("Ecarte", (Exception,), {}))
        studio.fabriquer.side_effect = studio.Ecarte("stop")
        with mock.patch.object(seance_photo, "lire_photos", return_value=[{"angle": "face", "fichier": "x", "coloris_vendu": True}]):
            seance_photo.photos_et_validation(f, COMPTE, studio)
        self.assertIn("La coupe ample tombe bien", studio.fabriquer.call_args[0][3]["controle"])


class TestAC3(test_carte_envoi._Base):
    def setUp(self):
        super().setUp()
        carte_envoi.proposer(COMPTE, ID)

    def test_le_prix_vinted_en_haut(self):
        lignes = self.texte().split("\n")
        self.assertEqual(lignes[1], "💶 PRIX SUR VINTED : 28,90 €")
        self.assertIn("Achat 10,00 € · Plancher 20,00 € · Marge 18,90 €", lignes[2])
        self.assertIn("✏️", lignes[3])

    def test_il_suit_ma_modification(self):
        t = self.corrige(Prix="35")
        self.assertIn("💶 PRIX SUR VINTED : 35,00 €", t)
        self.assertIn("Marge 25,00 €", t)
        self.assertIn("Prix : 35,00 €", t)
        self.assertNotIn("28,90 €\n", t.split("✏️ Changé")[0])
        self.valide()
        self.assertEqual(carte_envoi.validee(COMPTE, ID).prix, "35,00")
        self.assertEqual(depot_prix.article(ID, COMPTE)["prix"], 3500)

    def test_claude_ne_voit_que_l_annonce(self):
        """Un seul prix sous ses yeux : il ne peut pas changer celui du haut en oubliant le vrai."""
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])
        vu = []
        self.ia.corriger = lambda t, p: vu.append(t) or t
        self.ecrit(YACINE, "prix 35")
        self.assertTrue(vu[0].startswith("Titre : "))
        self.assertTrue(vu[0].endswith(carte_envoi.FIN))
        self.assertEqual(vu[0].count("28,90"), 1)


if __name__ == "__main__":
    unittest.main()
