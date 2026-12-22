"""Tests du pilote, sans vrai Telegram ni vrai Claude : python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["PILOTE_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pilote import aiguillage, base, cartes, claude, config  # noqa: E402
from pilote.__main__ import Pilote  # noqa: E402
from pilote.telegram import ErreurTelegram  # noqa: E402

YACINE, ADNENE, INTRUS = 11, 22, 99


class FauxTelegram:
    def __init__(self):
        self.envois, self.panne = [], None

    def appel(self, methode, photo=None, delai=30, **p):
        if self.panne and methode in ("sendMessage", "sendPhoto"):
            raise self.panne
        self.envois.append((methode, p))
        return {"message_id": len(self.envois)}

    def textes(self, chat):
        return [p["text"] for m, p in self.envois if m == "sendMessage" and p["chat_id"] == chat]


class FauxClaude:
    def __init__(self):
        self.recus, self.reponse = [], {"nature": "question", "action": "aucune", "reponse": "réponse"}

    def comprendre(self, nom, chat, texte, etat):
        self.recus.append(texte)
        return dict(self.reponse)

    def corriger(self, texte, correction):
        if correction == "panne":
            raise claude.ErreurClaude("x")
        return texte + " [" + correction + "]"


class Test(unittest.TestCase):
    def setUp(self):
        config.DATA = Path(tempfile.mkdtemp())
        self.tg, self.ia = FauxTelegram(), FauxClaude()
        self.p = Pilote(self.tg, self.ia, en_fond=False)
        for nom, chat in (("yacine", YACINE), ("adnene", ADNENE)):
            self.assertEqual(base.utiliser_invitation(base.inviter(nom, 5), chat), nom)

    def ecrit(self, chat, texte, type_="private", auteur=None):
        self.p.traiter({"message": {"chat": {"id": chat, "type": type_}, "from": {"id": auteur or chat}, "text": texte}})

    def clique(self, chat, action, n):
        self.p.traiter({"callback_query": {"id": "q", "from": {"id": chat}, "data": "%s:%d" % (action, n)}})

    def carte(self, type_="fiche", texte="Pull beige"):
        n = cartes.creer(type_, texte)
        self.p.envoyer_cartes()
        return n

    def test_aiguillage(self):
        for mot in ("statut", "Statut", " pause ", "/ventes", "TUS", "tableau", "aide", "reprends"):
            self.assertEqual(aiguillage.commande(mot), mot.strip().strip("/").lower())
        for phrase in ("statut de la commande de Léa ?", "pause café", "ventes hier", "statut ?", "aide-moi", "", "/", "bonjour"):
            self.assertIsNone(aiguillage.commande(phrase))

    def test_phrase_va_a_claude_et_commande_non(self):
        self.ecrit(ADNENE, "pause café dans dix minutes")
        self.assertEqual(self.ia.recus, ["pause café dans dix minutes"])
        self.assertFalse(base.en_pause())
        self.ecrit(ADNENE, "pause")
        self.assertEqual(len(self.ia.recus), 1)
        self.assertTrue(base.en_pause())

    def test_ordre_en_phrase(self):
        self.ia.reponse = {"nature": "ordre", "action": "pause", "reponse": "x"}
        self.ecrit(YACINE, "arrête d'envoyer des cartes s'il te plaît")
        self.assertTrue(base.en_pause())

    def test_inconnu_et_groupe_ignores(self):
        n = self.carte()
        self.ecrit(INTRUS, "statut")
        self.ecrit(-5, "pause", type_="group", auteur=YACINE)
        self.clique(INTRUS, "v", n)
        # Règle changée par Yacine le 21/12/2026 : il reçoit aussi les cartes d'Adnene AVEC les boutons
        # (COPIE_ADMIN). Sans cette copie, son clic sur une carte d'Adnene reste refusé.
        from pilote import config
        ancien, config.COPIE_ADMIN = config.COPIE_ADMIN, False
        try:
            with base.connexion() as c:
                c.execute("DELETE FROM cartes_copies WHERE carte=?", (n,))
            self.clique(YACINE, "v", n)      # carte d'Adnene, sans copie : refusé
        finally:
            config.COPIE_ADMIN = ancien
        self.assertFalse(base.en_pause())
        self.assertEqual(cartes.lire(n)["statut"], "en_attente")
        self.assertEqual(self.tg.textes(INTRUS), [])

    def test_invitation_usage_unique(self):
        code = base.inviter("adnene", 5)
        self.assertIsNone(base.utiliser_invitation(code, YACINE))   # Yacine ne peut pas devenir Adnene
        self.assertIsNone(base.utiliser_invitation("faux", INTRUS))
        self.ecrit(33, "/start " + code)
        self.assertEqual(base.membre("adnene")["chat_id"], 33)
        self.assertIsNone(base.utiliser_invitation(code, INTRUS))
        self.assertIsNone(base.utiliser_invitation(base.inviter("adnene", -1), INTRUS))  # expirée

    def test_invite_reservee_a_yacine(self):
        base.ecrire("robot", "RobotTest")
        self.ecrit(ADNENE, "invite")
        self.assertIn("réservée", self.tg.textes(ADNENE)[-1])
        self.ecrit(YACINE, "invite")
        self.assertIn("https://t.me/RobotTest?start=", self.tg.textes(YACINE)[-1])

    def test_roles(self):
        self.assertEqual(cartes.lire(self.carte("fiche"))["chat_id"], ADNENE)
        self.assertEqual(cartes.lire(self.carte("finance"))["chat_id"], YACINE)

    def test_double_clic(self):
        n = self.carte()
        self.clique(ADNENE, "v", n)
        self.assertIn("✅ Validé par Adnene", self.tg.envois[-1][1]["text"])
        self.assertEqual(self.tg.envois[-1][1]["reply_markup"], {"inline_keyboard": []})
        avant = len(self.tg.envois)
        self.clique(ADNENE, "r", n)
        self.assertEqual(cartes.lire(n)["statut"], "valide")
        self.assertEqual([m for m, _ in self.tg.envois[avant:]], ["answerCallbackQuery"])

    def test_modifier(self):
        n = self.carte()
        self.clique(ADNENE, "m", n)
        self.ecrit(ADNENE, "ajoute taille M")
        self.p.envoyer_cartes()
        self.assertEqual(cartes.lire(n)["statut"], "corrige")
        self.assertEqual(cartes.lire(n + 1)["texte"], "Pull beige [ajoute taille M]")
        self.assertEqual((cartes.lire(n + 1)["parent"], cartes.lire(n + 1)["statut"]), (n, "en_attente"))
        self.assertEqual(self.ia.recus, [])

    def test_modifier_annule_et_panne(self):
        n = self.carte()
        for mot in ("annule", "panne"):
            self.clique(ADNENE, "m", n)
            self.assertEqual(cartes.lire(n)["statut"], "en_correction")
            self.ecrit(ADNENE, mot)
            self.assertEqual(cartes.lire(n)["statut"], "en_attente")

    def test_pause_retient_les_cartes(self):
        base.ecrire("pause", "oui")
        n = self.carte()
        self.assertEqual(cartes.lire(n)["statut"], "a_envoyer")
        self.ecrit(YACINE, "reprends")
        self.p.envoyer_cartes()
        self.assertEqual(cartes.lire(n)["statut"], "en_attente")

    def test_pannes_envoi(self):
        self.tg.panne = ErreurTelegram(0, "réseau")
        n = self.carte()
        self.assertEqual(cartes.lire(n)["statut"], "a_envoyer")
        self.tg.panne = None
        self.p.envoyer_cartes()
        self.assertEqual(cartes.lire(n)["statut"], "en_attente")

    def test_reparer(self):
        n = self.carte()
        self.clique(ADNENE, "m", n)
        cartes.finir_correction("adnene")
        self.p.reparer()
        self.assertEqual(cartes.lire(n)["statut"], "en_attente")

    def test_toutes_les_commandes(self):
        base.ecrire("robot", "RobotTest")
        for mot in aiguillage.COMMANDES:
            self.ecrit(YACINE, mot)
        self.assertEqual(len(self.tg.textes(YACINE)), len(aiguillage.COMMANDES))


if __name__ == "__main__":
    unittest.main()
