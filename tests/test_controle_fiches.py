"""Demandes de Yacine (22/12/2026, 21 h 48) :

  F1. Le stock n'est plus demandé (`config.STOCK_EXIGE = False`). Sans pièce en main, une rupture chez Shein bloque l'annonce.
  F2. CHAQUE fiche prête arrive sur Telegram en carte ✅ / ✏️ / ❌ avec tous les champs Vinted, même publication coupée ;
      au plus 3 en attente à la fois. Une carte validée peut être rouverte.
  F3. ✏️ : la nouvelle carte dit ce qui a changé, ce qui n'a pas pu l'être, et que les photos ne se changent pas d'ici.
      Une fois validée, la correction est reportée dans la fiche.
  F4. Chaque message sur une fiche porte son numéro : « 🔖 Fiche 1475 · vittoria_nike ».
"""
import unittest
from unittest import mock

import test_carte_envoi
from test_carte_envoi import COMPTE, ID
from test_pilote import YACINE
from pilote import aiguillage, base, carte_envoi, carte_fiche, cartes, config, controle_prix, publication, vinted

NUMERO = "🔖 Fiche 1475 · " + COMPTE


class _Base(test_carte_envoi._Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(config, "STOCK_EXIGE", False)
        p.start()
        self.addCleanup(p.stop)

    def dernier(self):
        return self.tg.textes(YACINE)[-1]

    def fiche_(self, ident=ID):
        with base.connexion() as c:
            return c.execute("SELECT * FROM fiches WHERE id=? AND compte=?", (ident, COMPTE)).fetchone()


class TestF1Stock(_Base):
    def test_plus_demande_par_defaut(self):
        import importlib
        self.assertIn("STOCK_EXIGE = False", open(importlib.util.find_spec("pilote.config").origin).read())

    def test_une_annonce_validee_part_sans_stock(self):
        base.ecrire("publication", "on")
        carte_envoi.proposer(COMPTE, ID)
        self.assertEqual(publication.a_envoyer(COMPTE), [])            # le ✅ reste obligatoire
        self.valide()
        self.assertEqual(len(publication.a_envoyer(COMPTE)), 1)

    def test_on_n_en_parle_plus(self):
        carte_envoi.proposer(COMPTE, ID)
        self.assertNotIn("stock", self.texte())
        self.ecrit(YACINE, "aide")
        self.assertNotIn("stock", self.dernier())

    def test_rupture_chez_shein_bloque(self):
        self.assertFalse(controle_prix.ControlePrix(lambda url, taille: None).verifier(self.fiche_()).ok)
        with mock.patch.object(config, "STOCK_EXIGE", True):
            self.assertTrue(controle_prix.ControlePrix(lambda url, taille: None).verifier(self.fiche_()).ok)


class TestF2ChaqueFiche(_Base):
    def en_attente(self):
        return [c for c in cartes.par_statut(*carte_envoi.EN_COURS) if c["type"] == "envoi"]

    def test_meme_publication_coupee_au_plus_trois(self):
        for i in range(5):
            self.fiche("90000000%d" % i)
        for _ in range(3):
            publication.proposer_cartes()
        self.assertEqual(len(self.en_attente()), 3)
        self.p.envoyer_cartes()
        self.clique(YACINE, "v", self.en_attente()[0]["id"])
        publication.proposer_cartes()
        self.assertEqual(len(self.en_attente()), 3)                     # la suivante arrive
        self.assertFalse(publication.ouverte())

    def test_une_carte_validee_se_rouvre_avec_mes_modifications(self):
        carte_envoi.proposer(COMPTE, ID)
        self.corrige(Couleur="Beige")
        self.valide()
        avant = carte_envoi.actuelle(COMPTE, ID)["id"]
        self.ecrit(YACINE, "annonce 1475")
        carte = carte_envoi.actuelle(COMPTE, ID)
        self.assertNotEqual(carte["id"], avant)
        self.assertEqual(carte["statut"], "a_envoyer")
        self.assertIn("Couleur : Beige", carte["texte"])
        self.assertIsNone(carte_envoi.validee(COMPTE, ID))               # l'ancien ✅ ne compte plus

    def test_redemander_renvoie_la_carte(self):
        carte_envoi.proposer(COMPTE, ID)
        self.p.envoyer_cartes()
        n = len(self.tg.envois)
        self.ecrit(YACINE, "annonce 1475")
        self.p.envoyer_cartes()
        recus = [p for m, p in self.tg.envois[n:] if p.get("reply_markup") and m.startswith("send")]
        self.assertEqual(len(recus), 1)

    def test_la_liste_des_fiches(self):
        self.assertEqual(aiguillage.commande("fiches"), "fiches")
        self.fiche("900000001", statut="doute")
        carte_envoi.proposer(COMPTE, ID)
        self.ecrit(YACINE, "fiches")
        self.assertIn("1475 · Pantalon cargo ample kaki M", self.dernier())
        self.assertIn("à contrôler", self.dernier())
        self.assertIn("doute", self.dernier())
        self.valide()
        self.ecrit(YACINE, "fiches")
        self.assertIn("validée", self.dernier())


class TestF3Modifier(_Base):
    def setUp(self):
        super().setUp()
        carte_envoi.proposer(COMPTE, ID)

    def test_la_carte_dit_ce_qui_a_change(self):
        t = self.corrige(Couleur="Beige", Prix="35", Matériau="Polyester")
        self.assertIn("✏️ Changé : couleur Kaki → Beige", t)
        self.assertIn("✏️ Changé : prix 28,90 € → 35,00 €", t)
        self.assertIn("✏️ Changé : matériau — → Polyester", t)
        self.assertNotIn("✏️ Changé : titre", t)
        self.assertIn("✏️ Changé : description", self.corrige(Description="Un beau pantalon."))
        self.assertNotIn("couleur Kaki", self.texte())                    # pas d'empilement

    def corrige_avec(self, phrase, fonction=lambda t, p: t):
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])
        self.ia.corriger = fonction
        self.ecrit(YACINE, phrase)
        return self.texte()

    def test_rien_n_a_change_il_le_dit(self):
        self.assertIn("Rien n'a changé", self.corrige_avec("fais mieux"))

    def test_les_photos_ne_se_changent_pas_d_ici(self):
        t = self.corrige_avec("photo de dos trop lisse, couleur beige", lambda t, p: t.replace("Couleur : Kaki", "Couleur : Beige"))
        self.assertIn("📸 Pas changé : les photos", t)
        self.assertIn("Couleur : Beige", t)

    def test_la_ligne_couleur_de_la_description_suit(self):
        with base.connexion() as c:
            c.execute("UPDATE fiches SET description='Texte.\n\n• Couleur : kaki\n• État : très bon état\n• Taille : M'")
        self.clique(YACINE, "r", self.p.envoyer_cartes() or carte_envoi.actuelle(COMPTE, ID)["id"])
        carte_envoi.proposer(COMPTE, ID)
        t = self.corrige(Couleur="Beige")
        self.assertIn("• Couleur : beige", t)
        self.assertIn("⚠️ Le titre dit encore « kaki »", t)

    def test_validee_la_fiche_suit(self):
        self.corrige(Titre="Cargo beige", Couleur="Beige", Description="Nouveau texte.")
        self.assertEqual(self.fiche_()["titre"], "Pantalon cargo ample kaki M")      # pas avant le ✅
        self.valide()
        f = self.fiche_()
        self.assertEqual((f["titre"], f["couleur"], f["description"]), ("Cargo beige", "Beige", "Nouveau texte."))
        self.assertEqual(f["matiere"], "95 % Polyester, 5 % Élasthanne")             # la vraie composition ne bouge jamais

    def test_validee_sans_changement_la_couleur_precise_reste(self):
        self.valide()
        self.assertEqual(self.fiche_()["couleur"], "vert kaki")


class TestF4Numero(_Base):
    def test_sur_la_carte_de_controle(self):
        carte_envoi.proposer(COMPTE, ID)
        self.assertTrue(self.texte().startswith(NUMERO + "\n"))
        self.assertTrue(self.corrige(Prix="35").startswith(NUMERO + "\n"))

    def test_sur_la_carte_de_doute_et_la_correction_marche_encore(self):
        f = dict(self.fiche_(), doute="une raison", remarques=[], statut="doute")
        n = carte_fiche.carte_doute(f, carte_fiche.texte_fiche(f))
        texte = cartes.lire(n)["texte"]
        self.assertIn(NUMERO, texte)
        self.assertEqual(texte.count("🔖"), 1)
        m = carte_fiche.CARTE.match(texte)
        self.assertEqual(m.group("titre"), f["titre"])
        self.assertEqual(carte_fiche.CARTE.match(carte_fiche.texte_fiche(f)).group("titre"), f["titre"])

    def test_sur_la_photo_quand_elle_part_seule(self):
        """Annonce longue : la photo part dans un message à part, elle doit dire de quelle fiche elle parle."""
        with base.connexion() as c:
            c.execute("UPDATE fiches SET description=?", ("mot " * 250,))
        carte_envoi.proposer(COMPTE, ID)
        self.p.envoyer_cartes()
        photo = [p for m, p in self.tg.envois if m == "sendPhoto"][-1]
        self.assertIn(NUMERO, photo["caption"])

    def test_sur_l_essai_vinted(self):
        dit = []
        with mock.patch.object(vinted, "photos_de", return_value=[]):
            vinted.essai(COMPTE, ID, envoyer=lambda t, photo=None: dit.append(t))
        self.assertIn(NUMERO, dit[0])


if __name__ == "__main__":
    unittest.main()
