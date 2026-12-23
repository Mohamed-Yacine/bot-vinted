"""Demandes de Yacine du 21/12/2026 au soir.

  DS2. Aucune mesure dans l'annonce (hanches, entrejambe…) : Yacine les donne en message si on les demande. Elles
       restent dans la fiche et sur la carte Telegram.
  RF1. Refaire la photo portée d'une fiche, sans toucher aux photos à plat ; ratée = la fiche repasse en doute.
  Le conseil de prix de Vinted est écrit en clair.
"""
import json
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401
from pilote import base, boutique, carte_fiche, cartes, config, depot_fiches, depot_prix, redaction, seance_photo, vinted
from test_chaine import FICHE as FICHE_C
from test_description_liste import FICHE

VIEILLE = ("Pantalon cargo camouflage vert militaire, en très bon état.\nCoupe ample, taille naturelle.\n"
           "Tissu tissé léger, 100 % polyester, sans doublure.\nTaille M (38) : hanches 112 cm, entrejambe 72,3 cm.")


class TestDS2(unittest.TestCase):
    def test_nouvelle_fiche(self):
        f = redaction.rediger({"taille": "M", "texte": "."}, demander=lambda *a, **k: dict(FICHE))
        self.assertIn("• Taille : M / 38", f["description"].splitlines())
        self.assertNotRegex(f["description"], r"\d\s*cm")
        self.assertIn("106 cm", f["mesures"])                        # gardées pour répondre en message

    def test_vieille_fiche_nettoyee_sans_repetition(self):
        # la composition n'est plus répétée dans les phrases
        f = redaction.mettre_aux_regles(dict(FICHE, description=VIEILLE), demander=None)
        self.assertNotRegex(f["description"], r"\d\s*cm")
        self.assertEqual(f["description"].count("polyester"), 1)            # AC1 et AC2 (22/12/2026) : une fois, dans la liste
        self.assertNotIn("Coupe ample, taille naturelle.", f["description"])

    def test_liste_deja_la_avec_mesures(self):
        d = VIEILLE + "\n\n• Matière : 100 % polyester\n• État : très bon état\n• Taille : M / 38 (Tour de hanches : 112 cm ; entrejambe : 72,3 cm)"
        f = redaction.mettre_aux_regles(dict(FICHE, description=d))
        self.assertTrue(f["description"].endswith("• Taille : M / 38"))
        self.assertIn("• Matière : 100 % polyester, fluide, légère", f["description"])  # AC1 (22/12/2026)
        self.assertEqual(redaction.mettre_aux_regles(f)["description"], f["description"])

    def test_tout_en_une_ligne_il_ne_reste_que_la_liste(self):
        f = redaction.mettre_aux_regles(dict(FICHE, description="Cargo ample, hanches 112 cm, très confortable."))
        self.assertNotIn("112", f["description"])
        self.assertTrue(f["description"].startswith("• Type"))              # AC2 (22/12/2026)

    def test_la_carte_montre_les_mesures_a_yacine(self):
        f = dict(FICHE_C, id="zz", mesures="hanches 112 cm")
        texte = carte_fiche.texte_fiche(f)
        self.assertIn("📏 Mesures (pour répondre en message, pas dans l'annonce) : hanches 112 cm", texte)
        self.assertNotIn("112", carte_fiche.CARTE.match(texte).group("description"))


class TestTypeSansTaille(unittest.TestCase):
    def test_taille_enlevee_du_type(self):
        for t in ("Cargo jogger kaki taille M 38", "Cargo jogger kaki taille M / 38", "Cargo jogger kaki M 38", "Cargo jogger kaki M"):
            f = redaction.avec_liste(dict(titre=t, description="x", taille="M / 38"))
            self.assertIn("• Type : Cargo jogger kaki\n", f["description"], t)


class TestConseil(unittest.TestCase):
    def test_en_clair(self):
        brut = "Recommandation de prix En savoir plus 2,00 € Bonne affaire 3,00 € Prix idéal 5,00 € Premium Voir le prix de vente"
        self.assertEqual(vinted.conseil_prix(brut), "Vinted conseille entre 2,00 € et 5,00 € pour cet article (idéal : 3,00 €). "
                                                    "C'est son avis, notre prix ne change pas.")
        self.assertEqual(vinted.conseil_prix(""), "")


class FauxStudio:
    class Ecarte(Exception):
        pass

    def __init__(self, reussit=True, panne=False):
        self.reussit, self.panne = reussit, panne

    def fabriquer(self, compte, dossier, refs, art, vues=None):
        self.vues = vues
        face = dossier / "photos" / "face.png"
        face.unlink()
        if self.panne:
            raise OSError("Codex en panne")
        s = json.loads((dossier / "studio.json").read_text())
        s["vues"][0] = {"vue": "face", "livree": self.reussit, "controle": "MODÈLE : téléphone géant"}
        (dossier / "studio.json").write_text(json.dumps(s))
        if self.reussit:
            face.write_bytes(b"neuve")
        return {"livrees": [face] if self.reussit else [], "journal": [s["vues"][0]], "non_faites": [], "generees": 1, "cout": 0}

    def planche(self, photos, sortie):
        self.montrees = [p.stem for p in photos]
        sortie.write_bytes(b"x")


class TestRF1(unittest.TestCase):
    def refaire(self, studio, final=None):
        self.id, self.messages = "rf%d" % time.time_ns(), []
        depot_prix.creer(self.id, "Cargo " + self.id, "rf")
        depot_prix.releve(self.id, 1100, "M")
        self.d = depot_fiches.dossier_article("rf", self.id)
        for sous in ("photos", "fournisseur"):
            (self.d / sous).mkdir(exist_ok=True)
        for v in ("face", "plat", "plat_dos"):
            (self.d / "photos" / (v + ".png")).write_bytes(b"vieille")
        (self.d / "fournisseur" / "1_face.jpg").write_bytes(b"x")
        (self.d / "article.json").write_text("{}")
        (self.d / "studio.json").write_text(json.dumps({"vues": [{"vue": v, "livree": True, "controle": "ok"} for v in ("face", "plat", "plat_dos")]}))
        depot_fiches.enregistrer(dict(FICHE_C, id=self.id, compte="rf", dossier=str(self.d), statut="prete"))
        avant = boutique.studio_du_jour()["articles"]
        with mock.patch.object(seance_photo, "controle_final", return_value=final or {"conforme": True, "couleur_ok": True, "raison": ""}):
            seance_photo.refaire_photo("rf", self.id, lambda t, photo=None: self.messages.append((t, photo)), studio_mod=studio)
        self.comptees = boutique.studio_du_jour()["articles"] - avant
        with base.connexion() as c:
            return c.execute("SELECT * FROM fiches WHERE id=?", (self.id,)).fetchone()

    def test_reussie(self):
        s = FauxStudio()
        f = self.refaire(s)
        self.assertEqual((f["statut"], s.vues, s.montrees, self.comptees), ("prete", ["face"], ["face", "plat", "plat_dos"], 1))
        self.assertEqual((self.d / "photos/face.png").read_bytes(), b"neuve")
        self.assertTrue(self.messages[-1][1])                        # la planche est envoyée

    def test_ratee_la_fiche_repasse_en_doute(self):
        f = self.refaire(FauxStudio(reussit=False))
        self.assertEqual(f["statut"], "doute")
        self.assertIn("téléphone géant", cartes.lire(f["carte"])["texte"])

    def test_dernier_controle_refuse(self):
        self.assertEqual(self.refaire(FauxStudio(), {"conforme": False, "couleur_ok": True, "raison": "poches"})["statut"], "doute")

    def test_panne_mauvaise_photo_jamais_prete(self):
        f = self.refaire(FauxStudio(panne=True))
        self.assertEqual(f["statut"], "doute")                       # l'ancienne photo est remise, mais pas « prête »
        self.assertEqual((self.d / "photos/face.png").read_bytes(), b"vieille")


if __name__ == "__main__":
    unittest.main()
