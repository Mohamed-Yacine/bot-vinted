"""Audit du 21/12/2026, lot 4 : ✏️ sur une fiche, ruptures réessayées après 7 jours, fiches refusées jamais prises."""
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401
from pilote import base, carte_fiche, cartes, config, depot_fiches, depot_prix, shein, vinted
from test_chaine import FICHE


def valider(n):
    cartes.changer(n, "a_envoyer", "en_attente")
    assert cartes.changer(n, "en_attente", "valide")


class TestCrayon(unittest.TestCase):
    def setUp(self):
        self.id = "cr%d" % time.time_ns()
        depot_prix.creer(self.id, "Cargo %s" % self.id, "crayon")
        depot_prix.releve(self.id, 1100, "M")
        self.f = dict(FICHE, id=self.id, compte="crayon", remarques=[], statut="doute", doute="couleur ?\n\nbizarre",
                      description="Un cargo ample.\n\n• Couleur : vert kaki\n\n✨ Facile à porter")
        self.f["carte"] = carte_fiche.carte_doute(self.f, carte_fiche.texte_fiche(self.f))
        depot_fiches.enregistrer(self.f)

    def corriger(self, *remplacements):
        n = self.f["carte"]
        cartes.changer(n, "a_envoyer", "en_correction")
        texte = cartes.lire(n)["texte"]
        for avant, apres in remplacements:
            self.assertIn(avant, texte)
            texte = texte.replace(avant, apres)
        return cartes.remplacer(n, "corrige", texte, "yacine")

    def fiche(self):
        with base.connexion() as c:
            return c.execute("SELECT * FROM fiches WHERE id=?", (self.id,)).fetchone()

    def test_la_correction_arrive_dans_la_fiche(self):
        n = self.corriger(("vert kaki", "noir"), ("Un cargo ample.", "Un cargo très ample."))
        carte_fiche.suivre_cartes("crayon")
        self.assertEqual(self.fiche()["statut"], "doute")                 # la nouvelle carte attend encore
        valider(n)
        carte_fiche.suivre_cartes("crayon")
        f = self.fiche()
        self.assertEqual((f["statut"], f["couleur"], f["taille"]), ("prete", "noir", "M / 38"))
        self.assertEqual(f["description"], "Un cargo très ample.\n\n• Couleur : noir\n\n✨ Facile à porter")
        self.assertIn("noir", f["titre"])

    def test_deux_corrections_de_suite(self):
        n = self.corriger(("vert kaki", "noir"))
        cartes.changer(n, "a_envoyer", "en_correction")
        n2 = cartes.remplacer(n, "encore", cartes.lire(n)["texte"].replace("noir", "beige"), "yacine")
        valider(n2)
        carte_fiche.suivre_cartes("crayon")
        self.assertEqual(self.fiche()["couleur"], "beige")

    def test_prix_corrige(self):
        n = self.corriger(("Prix affiché 30,90", "Prix affiché 25,90"))
        valider(n)
        carte_fiche.suivre_cartes("crayon")
        self.assertEqual(depot_prix.article(self.id)["prix"], 2590)

    def test_prix_sous_le_plancher_reste_en_doute(self):
        n = self.corriger(("Prix affiché 30,90", "Prix affiché 12,00"))
        valider(n)
        carte_fiche.suivre_cartes("crayon")
        self.assertEqual(depot_prix.article(self.id)["prix"], 3090)
        nouvelle = cartes.lire(self.fiche()["carte"])
        self.assertEqual(self.fiche()["statut"], "doute")
        self.assertNotEqual(nouvelle["id"], n)                            # une nouvelle carte explique pourquoi
        self.assertIn("plancher", nouvelle["texte"])

    def test_nouvelle_version_refusee(self):
        n = self.corriger(("vert kaki", "noir"))
        cartes.changer(n, "a_envoyer", "refuse")
        carte_fiche.suivre_cartes("crayon")
        self.assertEqual(self.fiche()["statut"], "refusee")


class TestRuptures(unittest.TestCase):
    def setUp(self):
        self.compte = "rupt%d" % time.time_ns()
        self.p = str(time.time_ns())

    def chercher(self, mots="cargo"):
        lien = "https://fr.shein.com/a-p-%s.html" % self.p
        a = {"produit": self.p, "titre_page": "Cargo large", "dispo": False, "photos": ["f"], "prix": 1000, "url": lien}
        with mock.patch.dict(config.TAILLE_COMPTE, {self.compte: "M"}), mock.patch.object(shein, "controler_connexion"), \
             mock.patch.object(shein, "liens_resultats", side_effect=[([lien], 0), ([], 0), ([], 0)]), \
             mock.patch.object(shein, "lire_article", return_value=a) as lire:
            shein.chercher(lien if mots == "lien" else mots, self.compte, page=object())
        return lire.call_count

    def test_pas_rouverte_avant_7_jours(self):
        self.assertEqual(self.chercher(), 1)
        self.assertEqual(self.chercher(), 0)
        self.assertEqual(self.chercher("lien"), 1)                        # un lien envoyé seul passe toujours
        with mock.patch.object(shein.time, "time", return_value=time.time() + 7 * 86400 + 60):
            self.assertEqual(self.chercher(), 1)


class TestFicheChoisie(unittest.TestCase):
    def test_jamais_une_fiche_refusee(self):
        for s in ("refusee", "ecartee"):
            depot_fiches.enregistrer({"id": "ref_" + s, "compte": "choix", "titre": "Cargo rouge", "statut": s})
        with self.assertRaises(vinted.Abandon):
            vinted.trouver_fiche("choix", "cargo rouge")


if __name__ == "__main__":
    unittest.main()
