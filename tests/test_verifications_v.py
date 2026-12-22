"""Priorité 1 de l'audit — règles V1 à V6 validées par Yacine le 21/12/2026 (écrites AVANT le code).

V1. Chaque NOUVELLE vérification déclenche une alerte, même 5 min après la précédente.
V2. Après « ok », le bot relit la page : encore visible = « je la vois encore », il continue d'attendre, sans recompter.
V3. Une vérification n'est comptée qu'UNE fois par épisode.
V4. Seul Yacine peut débloquer avec « ok ».
V5. Après un redémarrage, l'état « vérification en attente » est remis à zéro.
V6. Le bot ne ferme que les fenêtres qu'il reconnaît (cookies, coupon, newsletter) ; une fenêtre inconnue = pause + alerte.
"""
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401  (base de test)
from pilote import alertes, base, config


def nettoyer_alertes():
    with base.connexion() as c:
        for t in ("alertes_envois", "alertes", "problemes"):
            c.execute("DELETE FROM %s" % t)


class TestV1UneAlerteParVerification(unittest.TestCase):
    def setUp(self):
        nettoyer_alertes()

    def test_deux_verifications_a_5_minutes_sonnent_toutes_les_deux(self):
        texte = "Shein demande une vérification « êtes-vous humain »."
        self.assertTrue(alertes.signaler("verification", texte, cle="shein-verification"))
        alertes.regler("shein-verification")
        self.assertTrue(alertes.signaler("verification", texte, cle="shein-verification"))

    def test_meme_episode_ne_sonne_qu_une_fois(self):
        texte = "Shein demande une vérification."
        self.assertTrue(alertes.signaler("verification", texte, cle="shein-verification"))
        self.assertFalse(alertes.signaler("verification", texte, cle="shein-verification"))

    def test_les_autres_alertes_gardent_l_anti_spam(self):
        texte = "Le serveur ne répond plus."
        self.assertTrue(alertes.signaler("envoi", texte, cle="a"))
        alertes.regler("a")
        self.assertFalse(alertes.signaler("envoi", texte, cle="a"))      # règle des 30 min inchangée


# --- briques de test --------------------------------------------------------------------------------
class FausseHorloge:
    """Le temps avance seulement quand le bot dort. `pendant_le_sommeil` simule ce qui se passe pendant ce temps."""
    def __init__(self, debut=1_800_000_000.0):
        self.t, self.sommes, self.pendant_le_sommeil = debut, [], None

    def maintenant(self):
        return self.t

    def dormir(self, s):
        self.t += s
        self.sommes.append(s)
        if self.pendant_le_sommeil:
            self.pendant_le_sommeil(len(self.sommes))


class FauxEcran:
    """La page Shein vue par le bot : `verif` = la vérification est visible."""
    def __init__(self, verif=True, url="https://fr.shein.com/x-p-1.html"):
        self.verif, self.url, self.frames = verif, url, []
        self.mouse, self.keyboard = mock.Mock(), mock.Mock()

    def evaluate(self, js):
        if "querySelectorAll('one-pass-custom" in js or "one-pass-custom" in js and "shadowRoot" in js and "filter" in js:
            return ""
        return "êtes-vous humain ? faites glisser" if self.verif else "Pantalon cargo Ajouter au panier " * 20


def attente(ecran, horloge):
    from pilote import verifications
    return verifications.Attente(ecran, horloge=horloge, pause=lambda: None)


class TestV2OkRelitLaPage(unittest.TestCase):
    def setUp(self):
        nettoyer_alertes()
        from pilote import verifications
        verifications.Etat().reinitialiser()

    def test_ok_alors_qu_elle_est_encore_la_on_continue_d_attendre(self):
        from pilote import verifications
        ecran, horloge = FauxEcran(verif=True), FausseHorloge()
        etat = verifications.Etat()

        def pendant(n):
            if n == 2:
                etat.demander_reprise(horloge.maintenant())          # « ok » alors qu'elle est toujours là
            if n == 3:
                self.assertEqual(etat.reponse(0), "toujours_la")     # le bot répond « je la vois encore »
            if n == 5:
                ecran.verif = False                                   # Yacine la passe pour de vrai
        horloge.pendant_le_sommeil = pendant
        attente(ecran, horloge).attendre(pages_avant=2)
        self.assertEqual(len(horloge.sommes), 5)                     # il a attendu jusqu'à ce qu'elle disparaisse

    def test_ok_et_page_libre_on_reprend(self):
        from pilote import verifications
        ecran, horloge = FauxEcran(verif=True), FausseHorloge()
        etat = verifications.Etat()

        def pendant(n):
            if n == 1:
                ecran.verif = False
                etat.demander_reprise(horloge.maintenant())
        horloge.pendant_le_sommeil = pendant
        attente(ecran, horloge).attendre()
        self.assertEqual(etat.reponse(0), "reprise")
        self.assertFalse(etat.en_attente())

    def test_trente_minutes_sans_changement(self):
        from pilote import verifications
        with self.assertRaises(verifications.VerificationExpiree):
            attente(FauxEcran(verif=True), FausseHorloge()).attendre()
        self.assertFalse(verifications.Etat().en_attente())


class TestV3UneFoisParEpisode(unittest.TestCase):
    def setUp(self):
        nettoyer_alertes()
        from pilote import verifications
        verifications.Etat().reinitialiser()

    def journal(self, horloge):
        from pilote import verifications
        return verifications.Journal(horloge=horloge)

    def test_ok_trop_tot_ne_recompte_pas(self):
        from pilote import verifications
        ecran, horloge = FauxEcran(verif=True), FausseHorloge()
        avant = self.journal(horloge).nombre()
        etat = verifications.Etat()

        def pendant(n):
            if n in (1, 2, 3):
                etat.demander_reprise(horloge.maintenant())            # trois « ok » trop tôt
            if n == 4:
                ecran.verif = False
        horloge.pendant_le_sommeil = pendant
        attente(ecran, horloge).attendre()
        self.assertEqual(self.journal(horloge).nombre(), avant + 1)

    def test_deux_episodes_comptent_deux_fois(self):
        horloge = FausseHorloge()
        avant = self.journal(horloge).nombre()
        for _ in range(2):
            ecran = FauxEcran(verif=True)
            horloge.pendant_le_sommeil = lambda n, e=ecran: setattr(e, "verif", False)
            attente(ecran, horloge).attendre()
        self.assertEqual(self.journal(horloge).nombre(), avant + 2)

    def test_un_episode_deja_ouvert_n_est_pas_rouvert(self):
        from pilote import verifications
        horloge = FausseHorloge()
        avant = self.journal(horloge).nombre()
        etat = verifications.Etat()
        etat.ouvrir(verifications.Episode("verification", "u", 0, horloge.maintenant()))
        self.journal(horloge).noter(etat.episode())
        ecran = FauxEcran(verif=True)
        horloge.pendant_le_sommeil = lambda n: setattr(ecran, "verif", False)
        attente(ecran, horloge).attendre()                              # reprend l'épisode en cours
        self.assertEqual(self.journal(horloge).nombre(), avant + 1)


class _AvecPilote(unittest.TestCase):
    def setUp(self):
        from test_pilote import ADNENE, YACINE, FauxClaude, FauxTelegram
        from pilote import verifications
        from pilote.__main__ import Pilote
        self.YACINE, self.ADNENE = YACINE, ADNENE
        for nom, chat in (("yacine", YACINE), ("adnene", ADNENE)):
            with base.connexion() as c:
                c.execute("INSERT OR REPLACE INTO membres(nom,chat_id,branche_le) VALUES(?,?,?)", (nom, chat, time.time()))
        self.tg, self.claude = FauxTelegram(), FauxClaude()
        self.p = Pilote(self.tg, cerveau=self.claude, en_fond=False)
        self.etat = verifications.Etat()
        self.etat.reinitialiser()
        self.etat.ouvrir(verifications.Episode("verification", "https://fr.shein.com/x", 1, time.time()))

    def tearDown(self):
        self.etat.reinitialiser()

    def ecrit(self, chat, texte):
        self.p.traiter({"message": {"chat": {"id": chat, "type": "private"}, "from": {"id": chat}, "text": texte}})


class TestV4SeulYacine(_AvecPilote):
    def test_ok_d_adnene_ne_debloque_pas(self):
        self.ecrit(self.ADNENE, "ok")
        self.assertFalse(self.etat.reprise_demandee())
        self.assertIn("Seul Yacine", self.tg.textes(self.ADNENE)[-1])

    def test_ok_de_yacine_demande_la_relecture(self):
        with mock.patch.object(config, "VERIF_REPONSE_ATTENTE", 0):
            self.ecrit(self.YACINE, "ok")
        self.assertTrue(self.etat.reprise_demandee())
        self.assertIn("relis la page", self.tg.textes(self.YACINE)[-1])

    def test_reponse_toujours_la_transmise(self):
        from pilote import verifications
        vraie = verifications.Etat.reponse
        with mock.patch.object(config, "VERIF_REPONSE_ATTENTE", 1), \
             mock.patch.object(verifications.Etat, "reponse", lambda self, depuis: "toujours_la"):
            self.ecrit(self.YACINE, "ok")
        self.assertIn("encore", self.tg.textes(self.YACINE)[-1])
        self.assertTrue(callable(vraie))

    def test_ok_sans_verification_va_a_claude(self):
        self.etat.reinitialiser()
        self.ecrit(self.YACINE, "ok")
        self.assertFalse(self.etat.reprise_demandee())


class TestV5Redemarrage(_AvecPilote):
    def test_reparer_remet_a_zero(self):
        alertes.signaler("verification", "Shein demande une vérification.", cle="shein-verification")
        self.etat.demander_reprise(time.time())
        self.p.reparer()
        self.assertFalse(self.etat.en_attente())
        self.assertFalse(self.etat.reprise_demandee())
        self.assertFalse([p for p in alertes.problemes_ouverts() if p["cle"] == "shein-verification"])


class PageAvecFenetres:
    """Page normale (pas de vérification) avec des fenêtres posées dessus."""
    def __init__(self, fenetres, url="https://fr.shein.com/x-p-1.html"):
        from pilote import verifications
        self.v = verifications
        self.fenetres, self.url, self.frames = list(fenetres), url, []
        self.mouse, self.keyboard, self.fermetures = mock.Mock(), mock.Mock(), 0
        self.keyboard.press.side_effect = lambda touche: self.fenetres.clear() if touche == "Escape" else None

    def evaluate(self, js):
        if js == self.v.LIRE_FENETRES:
            return list(self.fenetres)
        if js == self.v.FERMER_FENETRE:
            self.fermetures += 1
            return True
        if js == self.v.TEXTE_ONE_PASS:
            return ""
        return "Pantalon cargo Ajouter au panier " * 20


COOKIES = {"nom": "div", "texte": "Nous utilisons des cookies. Tout accepter"}
COUPON = {"nom": "one-pass-custom", "texte": "Coupon nouvel utilisateur -68% Acheter maintenant"}
INCONNUE = {"nom": "div", "texte": "Confirmez votre identité pour continuer"}


class TestV6FenetresInconnues(unittest.TestCase):
    def setUp(self):
        nettoyer_alertes()
        from pilote import verifications
        verifications.Etat().reinitialiser()

    def test_classement(self):
        from pilote import verifications
        self.assertTrue(verifications.Fenetres.est_connue(COOKIES))
        self.assertTrue(verifications.Fenetres.est_connue(COUPON))
        self.assertFalse(verifications.Fenetres.est_connue(INCONNUE))
        self.assertFalse(verifications.Fenetres.est_connue({"texte": "Coupon : faites glisser le curseur"}))

    def test_fenetre_connue_fermee(self):
        from pilote import shein
        page = PageAvecFenetres([COOKIES])
        with mock.patch.object(shein, "pause"):
            self.assertTrue(shein.degager(page))
        page.keyboard.press.assert_called_with("Escape")

    def test_fenetre_inconnue_jamais_touchee(self):
        from pilote import shein
        page = PageAvecFenetres([INCONNUE])
        horloge = FausseHorloge()
        horloge.pendant_le_sommeil = lambda n: page.fenetres.clear() if n == 3 else None   # Yacine la ferme
        with mock.patch.object(shein, "pause"):
            shein.attendre_verification(page, dormir=horloge.dormir, maintenant=horloge.maintenant,
                                        genre="fenetre", texte=INCONNUE["texte"])
        page.keyboard.press.assert_not_called()
        page.mouse.click.assert_not_called()
        self.assertEqual(page.fermetures, 0)
        self.assertEqual(len(horloge.sommes), 3)

    def test_degager_une_inconnue_attend_au_lieu_de_fermer(self):
        from pilote import shein
        page = PageAvecFenetres([COUPON, INCONNUE])
        with mock.patch.object(shein, "attendre_verification") as att:
            self.assertTrue(shein.degager(page))
        att.assert_called_once()
        self.assertEqual(att.call_args.kwargs.get("genre"), "fenetre")
        page.keyboard.press.assert_not_called()
        self.assertEqual(page.fermetures, 0)

    def test_alerte_fenetre_et_pas_comptee(self):
        from pilote import verifications
        horloge = FausseHorloge()
        avant = verifications.Journal(horloge).nombre()
        page = PageAvecFenetres([INCONNUE])
        horloge.pendant_le_sommeil = lambda n: page.fenetres.clear()
        with mock.patch.object(alertes, "signaler", wraps=alertes.signaler) as signaler:
            verifications.Attente(page, horloge=horloge).attendre(genre="fenetre", texte=INCONNUE["texte"])
        self.assertEqual(signaler.call_args.args[0], "fenetre_shein")
        self.assertIn("Confirmez votre identité", signaler.call_args.args[1])
        self.assertEqual(verifications.Journal(horloge).nombre(), avant)          # ne compte pas dans les 3/jour
        self.assertIn("fenetre_shein", config.ALERTES)


if __name__ == "__main__":
    unittest.main()
