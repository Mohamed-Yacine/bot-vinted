"""Défauts trouvés par la relecture indépendante du code de publication (22/12/2026), un test par défaut.

  C1. Panne juste après le clic : jamais « pas partie », toujours « à vérifier », et le compte s'arrête.
  C2. Un doute compte comme une annonce (rampe et écart). « compte ok » attend que Yacine ait tranché. Date = celle du clic.
  C3. Un article déjà en ligne ne peut plus repartir, même si sa fiche redevient « prête ».
  I1. Coupure à n'importe quel moment : un doute = un compte arrêté, vérifié chaque minute.
  I2. Un article mis de côté ne prive pas les autres de leur carte.      I3. Contrôle P6 après chaque champ.
  I4. Page figée : alerte et redémarrage.      I5. « publication off. » coupe aussi, et « pause » arrête la publication.
  I6. Matériau vide sur la carte = vide sur la page.      I7. On ne tranche que ce qui est vraiment en doute.
  I8. « prix … 35 » après le ✅ : la carte n'est plus bonne, il en faut une autre.      I9. Une coupure puis un refus = doute.
"""
import time
import unittest
from unittest import mock

import test_pilote
import test_publieur
from test_publieur import C, ID, YACINE
from pilote import aiguillage, annonce, base, boutique, carte_envoi, cartes, chaine, config, controle_prix, depot_prix, gardien, memoire_rythme, publication, publieur, seance_photo, stock, vinted

DOUTE = publieur.Resultat("incertain", None, "", "rien vu")


class TestC1(test_publieur._Base):
    def test_panne_de_la_memoire_juste_apres_le_clic(self):
        for ou in ("_en_ligne", "_ecrire"):
            with self.subTest(ou):
                self.setUp()
                if ou == "_ecrire":
                    self.resultat = DOUTE
                with mock.patch.object(publieur.Publieur, ou, side_effect=RuntimeError("database is locked")):
                    self.p_.tour()
                self.assertEqual(self.alertes("publication"), [])           # jamais « n'est pas partie »
                publieur.reparer()                                            # au plus une minute plus tard
                self.assertEqual((self.fiche_()["statut"], self.derniere()["etat"]), ("a_verifier", "incertain"))
                self.assertFalse(boutique.compte_autorise(C))
                self.assertIn("pas en ligne 1475", self.alertes("compte")[-1])

    def test_tout_ou_rien(self):
        with mock.patch.object(publieur.time, "time", return_value=time.time()), \
             mock.patch.object(publieur.alertes, "signaler", side_effect=RuntimeError("telegram")):
            self.p_.tour()                                                    # le message échoue, l'annonce est bien notée
        self.assertEqual((self.fiche_()["statut"], len(boutique.annonces())), ("en_ligne", 1))


class TestC2(test_publieur._Base):
    def setUp(self):
        super().setUp()
        self.resultat = DOUTE
        self.p_.tour()

    def test_le_doute_compte_dans_la_rampe_et_l_ecart(self):
        self.assertEqual(memoire_rythme.rythme_de(C).publiees_aujourdhui(time.time() + 1), 1)
        self.assertGreater(float(base.lire(memoire_rythme.CLE % C)), time.time() + 44 * 60)
        self.assertEqual(chaine.permises(C, time.time() + 86400), 2)

    def test_compte_ok_attend_la_reponse(self):
        with mock.patch.object(gardien.Gardien, "reprendre", return_value=True) as reprendre:
            self.ecrit(YACINE, "compte ok")
            reprendre.assert_not_called()
            self.assertIn("en ligne 1475", self.tg.textes(YACINE)[-1])
            self.ecrit(YACINE, "en ligne 1475")
            self.ecrit(YACINE, "compte ok")
            reprendre.assert_called_once()

    def test_meme_debloque_autrement_rien_ne_part_et_le_compte_se_rarrete(self):
        boutique.compte_reconnecte(C)
        self.assertIn("vérifier", publication.depart(C).raison)
        publieur.reparer()
        self.assertFalse(boutique.compte_autorise(C))

    def test_date_du_clic(self):
        hier = time.time() - 86400
        with base.connexion() as c:
            c.execute("UPDATE publications SET le=?", (hier,))
        publieur.trancher("1475", True)
        self.assertEqual(boutique.annonces()[0]["publiee_le"], hier)


class TestC3(test_publieur._Base):
    def test_une_fiche_redevenue_prete_ne_repart_pas(self):
        self.p_.tour()
        with base.connexion() as c:
            c.execute("UPDATE fiches SET statut='prete' WHERE id=?", (ID,))
        self.journal.clear()
        self.assertIsNone(self.p_.tour())
        self.assertEqual(self.journal, [])
        with self.assertRaises(carte_envoi.PasPrete):
            carte_envoi.proposer(C, ID)

    def test_refaire_la_photo_refuse_un_article_en_ligne(self):
        self.p_.tour()
        studio_ = mock.Mock()
        seance_photo.refaire_photo(C, ID, lambda *a, **k: None, studio_mod=studio_)
        studio_.fabriquer.assert_not_called()
        self.assertEqual(self.fiche_()["statut"], "en_ligne")


class TestImportants(test_publieur._Base):
    def test_i1_le_compte_est_arrete_avant_la_capture(self):
        vu = []
        page = mock.Mock()
        page.screenshot.side_effect = lambda **k: vu.append(boutique.compte_autorise(C)) or (_ for _ in ()).throw(RuntimeError)
        with self.assertRaises(gardien.CompteArrete):
            gardien.Gardien(C).arreter(page, "x")
        self.assertEqual(vu, [False])
        self.assertLessEqual(page.screenshot.call_args[1]["timeout"], 10000)

    def test_i2_un_article_de_cote_laisse_la_place(self):
        self.fiche("900000002")
        stock.fixer(C, "900000002", 1)
        publication.mettre_de_cote(C, ID)                                # règle F2 (22/12/2026) : plus de rampe sur les cartes
        with mock.patch.object(config, "CARTES_A_LA_FOIS", 1):
            publication.proposer_cartes()
        self.assertIsNotNone(carte_envoi.actuelle(C, "900000002"))
        self.assertIn("mise de côté", publication.resume())

    def test_i4_page_figee(self):
        quitter = mock.Mock()
        self.p.quitter = quitter
        self.p._publie = True
        publieur.EN_PAGE[C] = time.time() - 5 * 60
        self.addCleanup(publieur.EN_PAGE.clear)
        self.p.publier()
        quitter.assert_not_called()
        publieur.EN_PAGE[C] = time.time() - publieur.TOUR_MAX - 1
        self.p.publier()
        quitter.assert_called_once()
        self.assertIn("figée", self.alertes("panne")[0])

    def test_i4_le_chrono_est_remis_a_zero(self):
        self.pendant = lambda: self.assertIn(C, publieur.EN_PAGE)
        self.p_.tour()
        self.assertNotIn(C, publieur.EN_PAGE)

    def test_i5_couper_sans_chipoter(self):
        for t in ("publication off.", "publication off !", "Publication stop", "stop publication", "coupe la publication",
                  "Publication OFF stp", "mets la publication off", "/publication off"):
            self.assertEqual(aiguillage.ordre_publication(t), "off", t)
        for t in ("publication on.", "publication on !", "la publication est off ?", "ne coupe pas la publication"):
            self.assertIsNone(aiguillage.ordre_publication(t), t)

    def test_i5_pause_arrete_la_publication(self):
        self.ecrit(YACINE, "pause")
        self.assertIsNone(publication.depart(C).fiche)
        self.assertIn("publi", self.tg.textes(YACINE)[-1])
        self.assertIsNone(self.p_.tour())
        self.ecrit(YACINE, "reprends")
        self.assertTrue(publication.depart(C).fiche)

    def test_i5_pause_pendant_le_remplissage(self):
        self.pendant = lambda: base.ecrire("pause", "oui")
        self.p_.tour()
        self.assertNotIn("clic", self.journal)

    def test_i7_pas_pendant_le_clic(self):
        with base.connexion() as c:
            n = c.execute("INSERT INTO publications(compte,article,etat,le) VALUES(?,?,'clic',?)", (C, ID, time.time())).lastrowid
            c.execute("UPDATE fiches SET statut='a_verifier' WHERE id=?", (ID,))
        with self.assertRaises(ValueError):
            publieur.trancher("1475", False)
        with base.connexion() as c:
            self.assertEqual(c.execute("SELECT etat FROM publications WHERE id=?", (n,)).fetchone()[0], "clic")

    def test_i8_prix_change_apres_l_accord(self):
        self.assertTrue(publication.a_envoyer(C))
        self.ecrit(YACINE, "prix %s 35" % ID)
        self.assertEqual(publication.a_envoyer(C), [])
        self.assertEqual(depot_prix.article(ID)["prix"], 3500)
        n = carte_envoi.proposer(C, ID)
        self.assertIn("Prix : 35,00 €", cartes.lire(n)["texte"])

    def test_i9_coupure_puis_refus(self):
        neuf = "https://www.vinted.fr/items/new"
        self.assertIsNone(publieur.lire_resultat([(504, None), (422, None)], neuf, [], "x"))
        self.assertEqual(publieur.lire_resultat([(422, None), (422, None)], neuf, [], "x").etat, "refusee")


class TestMineurs(test_publieur._Base):
    def test_une_carte_impossible_n_arrete_pas_les_autres(self):
        self.fiche("900000003", description="x" * 3400)
        self.fiche("900000004")
        for i in ("900000003", "900000004"):
            stock.fixer(C, i, 1)
        with mock.patch.object(chaine, "permises", return_value=9):
            publication.proposer_cartes()
        self.assertIsNone(carte_envoi.actuelle(C, "900000003"))
        self.assertIsNotNone(carte_envoi.actuelle(C, "900000004"))

    def test_apres_compte_ok_on_repart_de_zero_echec(self):
        def rater():
            base.ecrire(publication.MISE_DE_COTE % (C, ID), "")
            self.ecarts = ["titre"]
            self.p_.tour()
        for _ in range(3):
            rater()
        self.assertFalse(boutique.compte_autorise(C))
        boutique.compte_reconnecte(C)
        rater()
        self.assertTrue(boutique.compte_autorise(C))

    def test_reference_sans_ambiguite(self):
        self.fiche("999991475")
        f = stock.trouver(ID)
        self.assertEqual(stock.trouver(stock.reference(f))["id"], ID)
        self.assertGreater(len(stock.reference(f)), 4)

    def test_numero_deja_connu_compte_quand_meme(self):
        boutique.annonce_publiee("777", C, "vieille", 100, publiee_le=time.time() - 9 * 86400)
        self.p_.tour()
        self.assertEqual(memoire_rythme.rythme_de(C).publiees_aujourdhui(time.time() + 1), 1)

    def test_deux_arrets_differents_previennent_deux_fois(self):
        for _ in range(2):
            boutique.arreter_compte(C, "Vinted demande une vérification")
            boutique.compte_reconnecte(C)
        self.assertEqual(len(self.alertes("compte")), 2)


class TestGardeFous(test_publieur._Base):
    """Des protections que personne ne testait : les enlever laissait tout vert."""

    def test_plus_bon_exige_la_meme_fiche_et_la_meme_annonce(self):
        f, a = publication.a_envoyer(C)[0]
        self.assertEqual(publication.plus_bon(C, f, a), "")
        self.assertTrue(publication.plus_bon(C, dict(f, id="autre"), a))
        from dataclasses import replace
        self.assertTrue(publication.plus_bon(C, f, replace(a, prix="1,00")))

    def test_un_champ_rate_suffit_a_ne_pas_cliquer(self):
        with mock.patch.object(publieur, "remplir", return_value={"rates": ["photos"], "ecarts": []}):
            self.p_.tour()
        self.assertNotIn("clic", self.journal)

    def test_echec_suivi_d_un_ecart(self):
        self.ecarts = ["x"]
        self.p_.tour()
        self.assertGreater(float(base.lire(memoire_rythme.CLE % C)), time.time() + 44 * 60)

    def test_pas_en_ligne_mise_de_cote(self):
        self.resultat = DOUTE
        self.p_.tour()
        publieur.trancher("1475", False)
        self.assertTrue(publication.de_cote(C, ID))

    def test_attendre_ne_raccourcit_jamais(self):
        r = memoire_rythme.rythme_de(C)
        r.attendre(5000.0), r.attendre(100.0)
        self.assertEqual(float(base.lire(memoire_rythme.CLE % C)), 5000.0)

    def test_un_seul_tour_a_la_fois(self):
        self.p._publie = True
        with mock.patch.object(publieur.Publieur, "tour") as tour:
            self.p.publier()
            tour.assert_not_called()

    def test_libere_apres_une_panne_et_empeche_le_redemarrage(self):
        vu = []
        with mock.patch.object(publieur.Publieur, "tour", side_effect=lambda: vu.append(self.p.corrections) or 1 / 0):
            self.p.publier()
        self.assertEqual((vu, self.p._publie, self.p.corrections), ([1], False, 0))

    def test_occupe_reprendre(self):
        from pilote import verrou
        with verrou.un_seul("vinted_" + C), self.assertRaises(verrou.Occupe):
            gardien.Gardien(C).reprendre()


    def test_plancher_relu_meme_si_le_prix_n_a_pas_bouge(self):
        with base.connexion() as c:
            c.execute("UPDATE prix_articles SET plancher=9900 WHERE id=?", (ID,))
        self.assertEqual(publication.a_envoyer(C), [])

    def test_publication_en_cours_signalee_pendant_le_tour(self):
        vu = []
        with mock.patch.object(publieur.Publieur, "tour", side_effect=lambda: vu.append(self.p._publie)):
            self.p.publier()
        self.assertEqual(vu, [True])


class TestOnglet(unittest.TestCase):
    """La page à débloquer reste ouverte pour Yacine ; toutes les autres sont refermées."""

    def ouvrir(self, erreur):
        page = mock.Mock()
        contexte = mock.Mock(new_page=lambda: page)
        pw = mock.Mock()
        pw.chromium.connect_over_cdp.return_value = mock.Mock(contexts=[contexte])
        faux = mock.Mock(sync_playwright=lambda: mock.Mock(start=lambda: pw))
        with mock.patch.dict("sys.modules", {"playwright": mock.Mock(), "playwright.sync_api": faux}), \
             mock.patch.object(vinted, "profil_du_compte"), mock.patch.object(vinted.adspower, "ouvrir"):
            try:
                with vinted.onglet(C):
                    if erreur:
                        raise erreur
            except type(erreur) if erreur else ():
                pass
        pw.stop.assert_called_once()
        return page.close.called

    def test_cas(self):
        self.assertTrue(self.ouvrir(None))
        self.assertTrue(self.ouvrir(RuntimeError("x")))
        self.assertFalse(self.ouvrir(gardien.CompteArrete("vérification")))


class TestRemplir(unittest.TestCase):
    def setUp(self):
        self.a = annonce.Annonce("t", "d", ["Autres pantalons"], "Beige", None, "35,00", photos=["face.png"])
        self.faits, self.controles = [], 0
        self.garde = mock.Mock(controler=self.controler)
        for nom in ("verrouiller", "photos", "texte", "categorie", "marque", "menu", "cocher", "prix", "colis"):
            p = mock.patch.object(vinted.Formulaire, nom, self.champ(nom))
            p.start(), self.addCleanup(p.stop)
        p = mock.patch.object(vinted.Formulaire, "relire", lambda f: {})
        p.start(), self.addCleanup(p.stop)
        p = mock.patch.object(vinted.time, "sleep")
        p.start(), self.addCleanup(p.stop)
        self.casse, self.arret_apres = None, None

    def champ(self, nom):
        def faire(fo, *a, **k):
            self.faits.append((nom, a))
            return nom != self.casse, ""
        return faire

    def controler(self, page):
        self.controles += 1
        if self.arret_apres and len(self.faits) >= self.arret_apres:
            raise gardien.CompteArrete("vérification")

    def test_i3_arret_des_le_champ_suivant(self):
        self.arret_apres = 4
        with self.assertRaises(gardien.CompteArrete):
            vinted.remplir("page", self.a, self.garde)
        self.assertEqual(len(self.faits), 4)

    def test_sans_verrou_rien_n_est_rempli(self):
        self.casse = "verrouiller"
        r = vinted.remplir("page", self.a, self.garde)
        self.assertEqual(len(self.faits), 1)
        self.assertTrue(r["rates"])

    def test_i6_materiau_vide_est_decoche(self):
        vinted.remplir("page", self.a, self.garde)
        self.assertIn(("cocher", ("category-material-multi-list-input", "materiau", None)), self.faits)

    def test_i6_relecture(self):
        lu = dict(titre="t", description="d", categorie="Autres pantalons", marque="Sans marque", taille="M", etat="Très bon état",
                  couleur="Beige", prix="35,00 €", photos=1, colis_petit=True, materiau="Sélectionne un matériau")
        self.assertEqual(vinted.ecarts(self.a, lu), [])
        self.assertTrue(vinted.ecarts(self.a, dict(lu, materiau="Laine")))
        self.assertTrue(vinted.ecarts(self.a, dict(lu, description="autre")))

    def test_verrou_exactement_deux_boutons(self):
        mock.patch.stopall()
        for n, bon in ((0, False), (1, False), (2, True), (3, False)):
            self.assertEqual(vinted.Formulaire(mock.Mock(evaluate=lambda *a: n)).verrouiller()[0], bon)


if __name__ == "__main__":
    unittest.main()
