"""Des règles anciennes qu'aucun test ne protégeait (casses faites exprès par l'audit externe du 23/12/2026)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import alertes, base, cartes, carte_fiche, config, depot_fiches, ordres, surveillance
from pilote.telegram import ErreurTelegram

V, E, ART = "vittoria_nike", "eden", "469411475"


class _Base(unittest.TestCase):
    setUp = test_pilote.Test.setUp
    clique = test_pilote.Test.clique

    def alertes(self):
        with base.connexion() as c:
            return [tuple(l) for l in c.execute("SELECT texte, statut FROM alertes")]


class TestFiches(_Base):
    def test_changer_ne_touche_que_son_compte(self):
        """Règle MC1 : le même article est sur les deux comptes."""
        for compte in (V, E):
            depot_fiches.enregistrer({"id": ART, "compte": compte, "titre": "Cargo", "statut": "prete"})
        depot_fiches.changer(V, ART, titre="Cargo kaki")
        self.assertEqual((depot_fiches.lire(V, ART)["titre"], depot_fiches.lire(E, ART)["titre"]), ("Cargo kaki", "Cargo"))

    def test_un_mot_interdit_dans_la_correction_reste_un_doute(self):
        f = {"id": ART, "compte": V, "titre": "Cargo", "description": "ample", "taille": "M", "couleur": "Kaki",
             "matiere": "Coton", "statut": "doute", "doute": "x", "url": "u"}
        depot_fiches.enregistrer(f)
        texte = "Cargo neuf\n\nample\n\nTaille : M · Couleur : Kaki · Matière : Coton · Marque : Sans marque"
        carte_fiche.reporter_correction(depot_fiches.lire(V, ART), {"texte": texte, "photo": None})
        apres = depot_fiches.lire(V, ART)
        self.assertEqual(apres["statut"], "doute")
        self.assertIn("mots interdits", apres["doute"])


class TestEnvois(_Base):
    def test_une_alerte_pas_partie_repart(self):
        alertes.signaler("panne", "AdsPower est arrêté", cle="service:x", immediat=True)
        self.tg.panne = ErreurTelegram(0, "réseau")
        self.p.envoyer_alertes()
        self.assertEqual(self.alertes()[0][1], "a_envoyer")
        self.tg.panne = None
        self.p.envoyer_alertes()
        self.assertIn("AdsPower est arrêté", self.tg.textes(YACINE)[-1])

    def test_une_carte_refusee_par_telegram_est_signalee(self):
        self.tg.panne = ErreurTelegram(400, "chat introuvable")
        n = cartes.creer("fiche", "Pull")
        self.p.envoyer_cartes()
        self.assertEqual(cartes.lire(n)["statut"], "erreur")
        self.assertIn("carte n°%d" % n, self.alertes()[0][0])

    def test_la_decision_d_adnene_se_voit_chez_yacine(self):
        n = cartes.creer("fiche", "Pull", pour="adnene")
        self.p.envoyer_cartes()
        self.clique(ADNENE, "v", n)
        chez = {p["chat_id"] for m, p in self.tg.envois if m == "editMessageText" and "Validé par Adnene" in p["text"]}
        self.assertEqual(chez, {ADNENE, YACINE})


class TestDivers(_Base):
    def test_l_invitation_est_pour_adnene(self):
        base.ecrire("robot", "RobotTest")
        code = ordres.commande("invite", config.ADMIN).split("start=")[1]
        self.assertEqual(base.utiliser_invitation(code, 99), "adnene")

    def test_un_code_casse_ne_fait_pas_redemarrer(self):
        d = Path(tempfile.mkdtemp())
        (d / "pilote").mkdir()
        f = d / "pilote" / "a.py"
        with mock.patch.object(config, "DOSSIER", d):
            f.write_text("x = 1")
            os.utime(str(f), (1000, 1000))
            self.assertEqual((surveillance.version_code(), surveillance.code_valide()), (1000, True))
            f.write_text("x = (")
            os.utime(str(f), (2000, 2000))
            self.assertEqual((surveillance.version_code(), surveillance.code_valide()), (2000, False))


if __name__ == "__main__":
    unittest.main()
