"""Le vrai clic « Mettre en ligne » (22/12/2026). Construit publication COUPÉE.

  - Une annonce ne part que si TOUT est vert, vérifié au départ ET une dernière fois juste avant le clic.
  - Le prix Shein est relu avant de remplir (P5).
  - Un seul clic, jamais deux. L'intention est notée AVANT le clic : après une coupure, on ne republie jamais à l'aveugle.
  - Résultat pas sûr : l'annonce est mise de côté, le compte s'arrête, Yacine tranche (« en ligne 1475 » / « pas en ligne 1475 »).
  - Formulaire mal rempli ou refus de Vinted : pas de clic (ou pas d'annonce), mise de côté 24 h, alerte ; 3 de suite = arrêt.
"""
import contextlib
import time
import unittest
from unittest import mock

import test_carte_envoi
import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import base, boutique, carte_envoi, chaine, comptes, config, controle_prix, depot_prix, gardien, memoire_rythme, publication, publieur, rythme, stock, verrou

C, ID = test_carte_envoi.COMPTE, test_carte_envoi.ID
OUI = controle_prix.Verdict(True, "Shein à 10 €")
LIGNE = publieur.Resultat("en_ligne", "777", "https://www.vinted.fr/items/777-cargo", "")


class _Base(test_carte_envoi._Base):
    def setUp(self):
        super().setUp()
        self.journal = []
        midi = mock.patch.object(rythme.Rythme, "permis", return_value=(True, None, ""))
        self.permis = midi.start()
        self.addCleanup(midi.stop)
        for cible, nom, valeur in ((config, "VINTED_RELIE", True), (gardien.Gardien, "page_de_vente", self.page_de_vente),
                                   (publieur, "remplir", self.remplir), (publieur, "BoutonVendre", self.bouton)):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        base.ecrire("publication", "on")
        stock.fixer(C, ID, 1)
        carte_envoi.proposer(C, ID)
        self.valider(ID)
        self.verdict, self.ecarts, self.resultat, self.pendant = OUI, [], LIGNE, lambda: None
        self.p_ = publieur.Publieur(C, controle=mock.Mock(verifier=lambda f: self.noter("prix") or self.verdict))

    def valider(self, ident):
        self.p.envoyer_cartes()
        self.clique(YACINE, "v", carte_envoi.actuelle(C, ident)["id"])

    def noter(self, quoi):
        self.journal.append(quoi)

    # --- fausses pièces ---
    @property
    def page_de_vente(self):
        test = self

        @contextlib.contextmanager
        def ouvrir(garde):
            test.noter("page")
            yield "PAGE"
        return ouvrir

    def remplir(self, page, annonce_, garde):
        self.noter("remplir")
        self.pendant()
        self.annonce = annonce_
        return {"rates": [], "ecarts": self.ecarts, "lu": {}, "journal": []}

    def bouton(self, page):
        def cliquer():
            self.noter("clic")
            self.au_clic = (self.fiche_()["statut"], self.derniere()["etat"])
            if isinstance(self.resultat, Exception):
                raise self.resultat
        return mock.Mock(viser=lambda: self.noter("viser"), cliquer=cliquer, resultat=lambda titre: self.resultat)

    # --- lectures ---
    def fiche_(self, ident=ID):
        with base.connexion() as c:
            return c.execute("SELECT * FROM fiches WHERE id=?", (ident,)).fetchone()

    def derniere(self):
        with base.connexion() as c:
            return c.execute("SELECT * FROM publications ORDER BY id DESC").fetchone()

    def alertes(self, type_):
        with base.connexion() as c:
            return [a["texte"] for a in c.execute("SELECT texte FROM alertes WHERE type=?", (type_,))]


class TestReussi(_Base):
    def test_dans_l_ordre_et_un_seul_clic(self):
        self.assertEqual(self.p_.tour(), "en_ligne")
        self.assertEqual(self.journal, ["prix", "page", "remplir", "viser", "clic"])
        self.assertEqual(self.annonce.prix, "28,90")

    def test_tout_est_note(self):
        self.p_.tour()
        self.assertEqual(self.fiche_()["statut"], "en_ligne")
        self.assertEqual((self.derniere()["etat"], self.derniere()["vinted"]), ("en_ligne", "777"))
        self.assertEqual([(a["id"], a["prix"]) for a in boutique.annonces()], [("777", 2890)])
        self.assertIsNotNone(depot_prix.article(ID)["publie_le"])
        self.assertGreater(float(base.lire(memoire_rythme.CLE % C)), time.time() + 44 * 60)
        self.assertIn("vinted.fr/items/777", self.alertes("en_ligne")[0])

    def test_jamais_deux_fois(self):
        self.p_.tour()
        self.journal.clear()
        self.assertIsNone(self.p_.tour())
        self.assertEqual(self.journal, [])

    def test_l_intention_est_notee_avant_le_clic(self):
        self.p_.tour()
        self.assertEqual(self.au_clic, ("a_verifier", "clic"))

    def test_numero_inconnu_mais_partie(self):
        self.resultat = publieur.Resultat("en_ligne", None, "", "")
        self.assertEqual(self.p_.tour(), "en_ligne")
        self.assertEqual(len(boutique.annonces()), 1)


class TestRienNePart(_Base):
    def rien(self):
        self.assertNotEqual(self.p_.tour(), "en_ligne")
        self.assertNotIn("clic", self.journal)
        self.assertEqual(self.fiche_()["statut"], "prete")

    def test_coupee(self):
        publication.couper()
        self.rien()
        self.assertEqual(self.journal, [])

    def test_prix_trop_monte_article_mis_de_cote(self):
        self.verdict = controle_prix.Verdict(False, "Shein est monté")
        self.rien()
        self.assertEqual(self.journal, ["prix"])
        self.rien()
        self.assertEqual(self.journal, ["prix"])                       # pas réessayé en boucle

    def test_prix_plus_tard_tout_le_compte_attend(self):
        self.verdict = controle_prix.Verdict(False, "une visite par heure", time.time() + 1800)
        self.rien()
        self.assertGreater(float(base.lire(memoire_rythme.CLE % C)), time.time() + 1700)
        self.assertEqual(self.alertes("publication"), [])

    @mock.patch.object(config, "STOCK_EXIGE", True)  # règle P2 en sommeil depuis le 22/12/2026 (Yacine) : testée allumée
    def test_tout_change_pendant_le_remplissage(self):
        """La dernière vérification, juste avant le clic."""
        for nom, change in (("coupée", publication.couper), ("stock", lambda: stock.fixer(C, ID, 0)),
                            ("compte arrêté", lambda: boutique.arreter_compte(C, "x")),
                            ("photo changée", lambda: (config.DATA / "articles" / ID / "photos" / "face.png").write_bytes(b"z")),
                            ("trop tard", lambda: setattr(self.permis, "return_value", (False, 1, "nuit")))):
            with self.subTest(nom):
                self.setUp()
                self.pendant = change
                self.rien()
                self.assertIn("remplir", self.journal)

    def test_formulaire_mal_rempli(self):
        self.ecarts = ["couleur : « Noir » voulu, « Beige » affiché"]
        self.rien()
        self.assertIn("Beige", self.alertes("publication")[0])
        self.journal.clear()
        self.rien()
        self.assertEqual(self.journal, [])                             # mise de côté 24 h

    def test_occupe_on_repasse_sans_rien_compter(self):
        with mock.patch.object(publieur, "remplir", side_effect=verrou.Occupe("x")):
            self.rien()
        self.assertEqual(self.alertes("publication"), [])
        self.assertGreater(float(base.lire(memoire_rythme.CLE % C)), time.time() + 300)

    def test_trois_echecs_de_suite_arretent_le_compte(self):
        for i in range(3):
            self.assertTrue(boutique.compte_autorise(C))
            base.ecrire(publication.MISE_DE_COTE % (C, ID), "")
            self.ecarts = ["titre"]
            self.p_.tour()
        self.assertFalse(boutique.compte_autorise(C))


class TestApresLeClic(_Base):
    def test_refusee_par_vinted(self):
        self.resultat = publieur.Resultat("refusee", None, "", "titre trop long")
        self.assertEqual(self.p_.tour(), "refusee")
        self.assertEqual(self.fiche_()["statut"], "prete")
        self.assertIn("titre trop long", self.alertes("publication")[0])
        self.assertEqual(boutique.annonces(), [])

    def test_pas_sur(self):
        for r in (publieur.Resultat("incertain", None, "", "rien vu"), RuntimeError("page fermée")):
            with self.subTest(str(r)):
                self.setUp()
                self.resultat = r
                self.assertEqual(self.p_.tour(), "incertain")
                self.assertEqual(self.fiche_()["statut"], "a_verifier")
                self.assertFalse(boutique.compte_autorise(C))
                self.assertIn("pas en ligne 1475", self.alertes("compte")[0])
                boutique.compte_reconnecte(C)                            # même débloqué, elle ne repart pas seule
                self.journal.clear()
                self.p_.tour()
                self.assertEqual(self.journal, [])

    def test_yacine_tranche(self):
        self.resultat = publieur.Resultat("incertain", None, "", "")
        self.p_.tour()
        self.ecrit(ADNENE, "en ligne 1475")
        self.assertEqual(self.fiche_()["statut"], "a_verifier")
        self.ecrit(YACINE, "en ligne 1475")
        self.assertEqual(self.fiche_()["statut"], "en_ligne")
        self.assertEqual(len(boutique.annonces()), 1)

    def test_yacine_dit_non(self):
        self.resultat = publieur.Resultat("incertain", None, "", "")
        self.p_.tour()
        self.ecrit(YACINE, "pas en ligne 1475")
        self.assertEqual(self.fiche_()["statut"], "prete")
        self.assertEqual(boutique.annonces(), [])

    def test_trancher_seulement_ce_qui_est_a_verifier(self):
        self.ecrit(YACINE, "en ligne 1475")
        self.assertEqual(self.fiche_()["statut"], "prete")
        self.assertIn("❌", self.tg.textes(YACINE)[-1])

    def test_coupure_juste_apres_le_clic(self):
        with base.connexion() as c:
            c.execute("INSERT INTO publications(compte,article,carte,etat,le) VALUES(?,?,1,'clic',?)", (C, ID, time.time()))
            c.execute("UPDATE fiches SET statut='a_verifier' WHERE id=?", (ID,))
        self.p.reparer()
        self.assertEqual(self.derniere()["etat"], "incertain")
        self.assertFalse(boutique.compte_autorise(C))
        self.assertIn("pas en ligne 1475", self.alertes("compte")[0])


class TestQuotaPendantLeClic(_Base):
    def test_un_clic_sans_reponse_compte_deja(self):
        vu = []
        with mock.patch.object(publieur.Publieur, "_en_ligne", side_effect=lambda *a: vu.extend(
                memoire_rythme.MemoireRythme(C).publications())):
            self.p_.tour()
        self.assertEqual(len(vu), 1)


class TestComptePasPret(_Base):
    def test_eden_ne_publie_pas_tant_qu_il_lui_manque_quelque_chose(self):
        """Ses annonces iraient dans le rayon Femmes : règle ED6, étendue à la publication."""
        from pilote import comptes
        with mock.patch.dict(comptes.COMPTES, {C: mock.Mock(manque="sa catégorie Vinted")}):
            self.assertIn("sa catégorie Vinted", publication.depart(C).raison)
            self.assertIsNone(self.p_.tour())
        self.assertEqual(self.journal, [])


class TestPilote(_Base):
    def test_part_tout_seul_sans_bloquer(self):
        with mock.patch.object(publieur.Publieur, "tour") as tour:
            self.p.publier()
            self.p.publier()                                             # au plus un regard par minute
            self.assertEqual(tour.call_count, 1)

    def test_rien_si_coupee(self):
        publication.couper()
        with mock.patch.object(publieur.Publieur, "tour") as tour:
            self.p.publier()
            tour.assert_not_called()


class Page:
    def __init__(self, centres):
        self.centres, self.clics, self.mouse, self.url = list(centres), [], self, "https://www.vinted.fr/items/new"

    def click(self, x, y):
        self.clics.append((x, y))

    def evaluate(self, js, *a):
        if js == publieur.CENTRE:
            return self.centres.pop(0) if len(self.centres) > 1 else self.centres[0]

    def on(self, *a):
        pass

    def wait_for_timeout(self, ms):
        pass


class TestBouton(unittest.TestCase):
    BON = {"x": 5, "y": 6, "dessous": True, "texte": "Mettre en ligne"}

    def test_vise_puis_un_seul_clic(self):
        p = Page([self.BON])
        b = publieur.BoutonVendre(p)
        b.viser()
        self.assertEqual(p.clics, [])
        b.cliquer()
        with self.assertRaises(publieur.Ratee):
            b.cliquer()
        self.assertEqual(p.clics, [(5, 6)])

    def test_pas_de_clic_sans_viser(self):
        p = Page([self.BON])
        with self.assertRaises(publieur.Ratee):
            publieur.BoutonVendre(p).cliquer()
        self.assertEqual(p.clics, [])

    def test_mauvais_bouton_ou_cache(self):
        for faux in (None, dict(self.BON, texte="Sauvegarder le brouillon"), dict(self.BON, dessous=False)):
            with self.assertRaises(publieur.Ratee):
                publieur.BoutonVendre(Page([faux])).viser()

    def test_lire_le_resultat(self):
        lire = lambda reponses, url, liens=(): publieur.lire_resultat(reponses, url, list(liens), "Cargo")
        neuf = "https://www.vinted.fr/items/new"
        self.assertEqual(lire([(200, {"item": {"id": 42}})], neuf)[:2], ("en_ligne", "42"))
        self.assertEqual(lire([], "https://www.vinted.fr/items/42-cargo")[:2], ("en_ligne", "42"))
        self.assertEqual(lire([(201, None)], "https://www.vinted.fr/member/1")[0], "en_ligne")
        self.assertEqual(lire([(400, {"errors": [{"field": "title", "value": "trop long"}]})], neuf)[0], "refusee")
        self.assertIn("trop long", lire([(400, {"errors": [{"field": "title", "value": "trop long"}]})], neuf).detail)
        self.assertEqual(lire([(400, None), (200, {"item": {"id": 42}})], neuf)[0], "en_ligne")
        for douteux in ([], [(403, None)], [(500, None)], [(429, None)]):
            self.assertIsNone(lire(douteux, neuf))


class TestMessages(unittest.TestCase):
    def test_en_ligne(self):
        from pilote import aiguillage
        self.assertEqual(aiguillage.ordre_en_ligne("en ligne 1475"), (True, "1475"))
        self.assertEqual(aiguillage.ordre_en_ligne("Pas en ligne 1475"), (False, "1475"))
        for t in ("en ligne", "elle est en ligne 1475", "en ligne 1475 ?", "pas en ligne"):
            self.assertIsNone(aiguillage.ordre_en_ligne(t), t)


if __name__ == "__main__":
    unittest.main()
