"""Tests des alertes, du récap, du bouton Corriger et du tableau de bord."""
import re
import subprocess
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from test_pilote import ADNENE, INTRUS, YACINE, FauxClaude, FauxTelegram
from pilote import alertes, base, boutique, config, correcteur, envoi, ordres, tableau
from pilote.__main__ import Pilote

RACINE = Path(__file__).resolve().parent.parent


class Base(unittest.TestCase):
    def setUp(self):
        config.DATA = Path(tempfile.mkdtemp())
        self.tg = FauxTelegram()
        self.corriges = []
        self.p = Pilote(self.tg, FauxClaude(), en_fond=False, reparateur=lambda p: self.corriges.append(p["id"]) or "rapport")
        for nom, chat in (("yacine", YACINE), ("adnene", ADNENE)):
            base.utiliser_invitation(base.inviter(nom, 5), chat)

    def recus(self, chat=YACINE):
        self.p.envoyer_alertes()
        return self.tg.textes(chat)

    def vieillir(self, secondes):
        with base.connexion() as c:
            c.execute("UPDATE alertes SET le=le-?", (secondes,))
            c.execute("UPDATE problemes SET ouvert_le=ouvert_le-?", (secondes,))


class Alertes(Base):
    def test_une_seule_fonction_denvoi(self):
        for f in (RACINE / "pilote").glob("*.py"):
            if f.name != "envoi.py":
                self.assertIsNone(re.search(r"sendMessage|sendPhoto", f.read_text()), f.name)

    def test_cinq_fois_la_meme(self):
        r = [alertes.signaler("compte", "Compte X déconnecté depuis %d min" % i, cle="compte:x") for i in range(5)]
        self.assertEqual(r, [True, False, False, False, False])
        self.assertEqual(len(self.recus()), 1)
        self.assertEqual(len(alertes.tus()), 4)

    def test_memes_mots_chiffres_differents(self):
        self.assertTrue(alertes.signaler("vente", "Pull à 12,50 €"))
        self.assertFalse(alertes.signaler("vente", "Pull à 9 €"))
        self.vieillir(config.SILENCE + 1)
        self.assertTrue(alertes.signaler("vente", "Pull à 9 €"))

    def test_deux_vraies_ventes_sonnent_toutes_les_deux(self):
        boutique.enregistrer_vente("A1", "vittoria", "Pull", 2500, cout=1000)
        boutique.enregistrer_vente("A2", "vittoria", "Pull", 2600, cout=1000)
        boutique.enregistrer_vente("A1", "vittoria", "Pull", 2500, cout=1000)
        self.assertEqual(len(self.recus()), 2)
        self.assertEqual(len(self.recus(ADNENE)), 2)

    def test_regle_une_fois_et_seulement_si_annonce(self):
        alertes.signaler("compte", "Compte X déconnecté", cle="c")
        self.recus()
        self.assertTrue(alertes.regler("c"))
        self.assertFalse(alertes.regler("c"))
        self.assertTrue(self.recus()[-1].startswith("✅ Réglé"))
        self.assertEqual(len(self.recus()), 2)

    def test_echec_isole_est_tu(self):
        self.assertFalse(alertes.signaler("panne", "Analyse ratée", cle="a"))
        self.assertFalse(alertes.regler("a"))
        self.assertEqual(self.recus(), [])
        self.assertFalse(alertes.signaler("panne", "Analyse ratée", cle="a"))
        self.assertTrue(alertes.signaler("panne", "Analyse ratée", cle="a"))

    def test_panne_unique_jamais_reglee_finit_par_sonner(self):
        alertes.signaler("panne", "Analyse ratée", cle="a")
        alertes.relancer_les_oublies()
        self.assertEqual(self.recus(), [])
        self.vieillir(config.PATIENCE_PANNE + 1)
        alertes.relancer_les_oublies()
        alertes.relancer_les_oublies()
        self.assertEqual(len(self.recus()), 1)

    def test_le_reste_est_tu(self):
        self.assertFalse(alertes.signaler("lancement", "Je lance la publication"))
        self.assertIsNone(envoi.envoyer(self.tg, YACINE, "c'est fait", "info"))
        self.assertEqual(self.recus(), [])
        self.p.dire(YACINE, ordres.commande("tus", "yacine"))
        self.assertIn("Je lance la publication", self.tg.textes(YACINE)[-1])

    def test_pause_ne_bloque_pas_les_alertes(self):
        base.ecrire("pause", "oui")
        alertes.signaler("compte", "déconnecté", cle="c")
        self.assertEqual(len(self.recus()), 1)

    def test_envoi_en_danger(self):
        boutique.enregistrer_vente("A1", "v", "Pull", 100, date_limite=time.time() + 3600)
        boutique.verifier_envois()
        boutique.verifier_envois()
        self.assertEqual(sum("Envoi en danger" in t for t in self.recus()), 1)
        boutique.colis_arrive("A1")
        self.assertEqual(sum("✅ Réglé" in t for t in self.recus()), 1)

    def test_compte_arrete(self):
        boutique.arreter_compte("v", "captcha")
        self.assertFalse(boutique.compte_autorise("v"))
        boutique.compte_reconnecte("v")
        self.assertTrue(boutique.compte_autorise("v"))

    def test_recap_une_fois_a_21h(self):
        self.p.envoyer_recap(datetime(2026, 12, 19, 20, 59))
        self.assertEqual(self.tg.textes(YACINE), [])
        for _ in range(3):
            self.p.envoyer_recap(datetime(2026, 12, 19, 21, 0))
        self.assertEqual(len(self.tg.textes(YACINE)), 1)

    def test_bouton_corriger(self):
        alertes.signaler("compte", "déconnecté", cle="c")
        self.recus()
        boutons = {p["chat_id"]: p.get("reply_markup") for m, p in self.tg.envois if m == "sendMessage"}
        self.assertIsNone(boutons[ADNENE])
        donnee = boutons[YACINE]["inline_keyboard"][0][0]["callback_data"]
        for chat in (INTRUS, ADNENE, YACINE, YACINE):
            self.p.traiter({"callback_query": {"id": "q", "from": {"id": chat}, "data": donnee, "message": {"message_id": 1}}})
        self.assertEqual(len(self.corriges), 1)
        self.assertEqual(self.tg.textes(YACINE)[-1], "rapport")

    def test_correction_ratee_rend_le_bouton(self):
        self.p.reparateur = lambda p: correcteur.RIEN_CHANGE + " : x"
        alertes.signaler("compte", "déconnecté", cle="c")
        self.recus()
        for _ in range(2):
            self.p.traiter({"callback_query": {"id": "q", "from": {"id": YACINE}, "data": "c:1", "message": {"message_id": 1}}})
        rapports = [p for m, p in self.tg.envois if m == "sendMessage" and p["text"].startswith(correcteur.RIEN_CHANGE)]
        self.assertEqual(len(rapports), 2)
        self.assertTrue(all("reply_markup" in r for r in rapports))


class Correcteur(unittest.TestCase):
    def setUp(self):
        config.DATA = Path(tempfile.mkdtemp())
        correcteur.CORRECTIFS = config.DATA / "correctifs"
        self.faux = Path(tempfile.mkdtemp()) / "projet"
        (self.faux / "pilote").mkdir(parents=True)
        (self.faux / "tests").mkdir()
        (self.faux / "pilote" / "alertes.py").write_text("x = 1\n")
        (self.faux / "outil.py").write_text("x = 1\n")
        (self.faux / "tests" / "test_a.py").write_text("x = 1\n")
        (self.faux / ".env").write_text("SECRET\n")
        self.ancien, config.DOSSIER = config.DOSSIER, self.faux
        with base.connexion() as c:
            c.execute("INSERT INTO problemes(cle,type,texte,ouvert_le) VALUES('a','panne','cassé',1)")
        self.probleme = alertes.probleme(1)

    def tearDown(self):
        config.DOSSIER = self.ancien

    def corriger(self, changer, verdict="corrige", tests=None):
        def demander(d, echec=None):
            self.demandes = getattr(self, "demandes", 0) + 1
            self.assertFalse((d / ".env").exists())
            changer(d)
            return {"verdict": verdict, "cause": "c", "changement": "x"}
        with mock.patch.object(correcteur, "demander", demander), mock.patch.object(correcteur, "tester", tests or (lambda d: None)):
            return correcteur.corriger(self.probleme)

    def test_applique_et_prepare_le_patch(self):
        r = self.corriger(lambda d: (d / "outil.py").write_text("x = 2\n"))
        self.assertIn("Corrigé", r)
        self.assertEqual((self.faux / "outil.py").read_text(), "x = 2\n")
        patch = list((config.DATA / "correctifs" / "a_recuperer").glob("*.patch"))
        copie = Path(tempfile.mkdtemp())
        (copie / "outil.py").write_text("x = 1\n")
        subprocess.run(["git", "apply", str(patch[0])], cwd=str(copie), check=True)
        self.assertEqual((copie / "outil.py").read_text(), "x = 2\n")

    def test_refuse_de_faire_taire(self):
        for nom in ("pilote/alertes.py", "tests/test_a.py", "nouveau.sh"):
            r = self.corriger(lambda d: (d / nom).write_text("x = 2\n"))
            self.assertIn("refusée", r, nom)
        self.assertEqual((self.faux / "pilote" / "alertes.py").read_text(), "x = 1\n")

    def test_tests_rates(self):
        def rate(d):
            raise correcteur.TestsRates("détails")
        self.assertIn("refusée", self.corriger(lambda d: (d / "outil.py").write_text("x = 2\n"), tests=rate))
        self.assertEqual(self.demandes, 2)
        self.assertEqual((self.faux / "outil.py").read_text(), "x = 1\n")

    def test_code_change_entre_temps(self):
        def changer(d):
            (d / "outil.py").write_text("x = 2\n")
            (self.faux / "outil.py").write_text("x = 3\n")
        self.assertIn("refusée", self.corriger(changer))
        self.assertEqual((self.faux / "outil.py").read_text(), "x = 3\n")

    def test_hors_code_ne_change_rien(self):
        self.assertIn("pas en cause", self.corriger(lambda d: (d / "outil.py").write_text("x = 2\n"), verdict="hors_code"))
        self.assertEqual((self.faux / "outil.py").read_text(), "x = 1\n")


class Tableau(Base):
    def test_mot_de_passe_et_session(self):
        config.SECRETS, config.MOT_DE_PASSE_TABLEAU = config.DATA, config.DATA / "mdp"
        self.assertFalse(tableau.mot_de_passe_juste(""))
        tableau.choisir_mot_de_passe("un-bon-mot-de-passe")
        self.assertNotIn("bon", config.MOT_DE_PASSE_TABLEAU.read_text())
        self.assertTrue(tableau.mot_de_passe_juste("un-bon-mot-de-passe"))
        self.assertFalse(tableau.mot_de_passe_juste("autre"))
        self.assertTrue(tableau.session_valide(tableau.ouvrir_session()))
        self.assertFalse(tableau.session_valide("faux"))

    def test_pages(self):
        boutique.enregistrer_vente("A1", "<b>x</b>", "<script>", 2500, frais=100, cout=1000, acheteuse="lea")
        boutique.enregistrer_vente("E1", "demo", "Exemple", 999, essai=1)
        for page in (tableau.page_expeditions, tableau.page_ventes, tableau.page_analyse):
            self.assertNotIn("<script>", page(False))
            self.assertNotIn("Exemple", page(False))
        self.assertIn("14,00 €", tableau.page_ventes(False))
        self.assertIn("Exemple", tableau.page_ventes(True))
        self.assertEqual(boutique.total(boutique.ventes())["ca"], 2500)

    def test_fichiers(self):
        (config.DATA / "a.png").write_text("x")
        self.assertIsNotNone(tableau.fichier_autorise(str(config.DATA / "a.png")))
        for mauvais in ("/etc/passwd", str(config.DATA / ".." / "x.png"), str(config.DATA / "pilote.db"), None):
            self.assertIsNone(tableau.fichier_autorise(mauvais))


if __name__ == "__main__":
    unittest.main()
