"""Règles P8 et P9 (validées par Yacine le 22/12/2026).

  P8. Rien ne part sur Vinted sans un ✅ sur la carte de CETTE annonce, même si la fiche n'a aucun doute.
  P9. La carte montre les 10 champs tels qu'ils seront remplis : titre, description, catégorie, marque, taille, état,
      couleur, matériau, prix, colis. ✏️ peut changer n'importe lequel ; la carte corrigée revient avant l'envoi.
      Un changement impossible (prix sous le plancher, marque qui n'a pas fait le vêtement, fibre absente, mot
      interdit, valeur inconnue de Vinted) n'est pas appliqué, et la nouvelle carte dit pourquoi.
"""
import time
import unittest
from pathlib import Path
from unittest import mock

import test_pilote
from test_pilote import ADNENE, YACINE
from pilote import aiguillage, annonce, base, carte_envoi, cartes, config, depot_prix, publication, stock, vinted

COMPTE = "vittoria_nike"
ID = "469411475"
DESCRIPTION = "Un cargo ample.\nSuper confortable.\n\n• Type : Pantalon cargo\n• État : très bon état\n• Taille : M / 38\n\n✨ Facile à porter"


class _Base(unittest.TestCase):
    ecrit = test_pilote.Test.ecrit
    clique = test_pilote.Test.clique

    def setUp(self):
        test_pilote.Test.setUp(self)
        self.fiche(ID)

    def fiche(self, ident, statut="prete", achat=1000, url="https://fr.shein.com/FINJANI-Cargo-Pants-p-1.html", **plus):
        dossier = config.DATA / "articles" / ident
        (dossier / "photos").mkdir(parents=True)
        for n in ("plat.png", "plat_dos.png"):
            (dossier / "photos" / n).write_bytes(b"x")
        f = dict(id=ident, compte=COMPTE, url=url, titre="Pantalon cargo ample kaki M", description=DESCRIPTION,
                 taille="M / 38", couleur="vert kaki", matiere="95 % Polyester, 5 % Élasthanne", dossier=str(dossier),
                 statut=statut, cree_le=time.time())
        f.update(plus)
        with base.connexion() as c:
            c.execute("INSERT INTO fiches(%s) VALUES(%s)" % (",".join(f), ",".join("?" * len(f))), list(f.values()))
        depot_prix.creer(ident, f["titre"], COMPTE)
        depot_prix.releve(ident, achat, "M")                          # achat 10 € : affiché 28,90 €, plancher 20 €

    def texte(self):
        return carte_envoi.actuelle(COMPTE, ID)["texte"]

    def corrige(self, **remplace):
        """✏️ : Claude renvoie le texte de la carte avec ces champs changés."""
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])

        def claude_(texte, phrase):
            for champ, valeur in remplace.items():
                if champ == "Description":
                    debut = texte.index("Description :\n") + len("Description :\n")
                    texte = texte[:debut] + valeur + texte[texte.index("\n" + carte_envoi.FIN):]
                else:
                    ligne = next(l for l in texte.split("\n") if l.startswith(champ + " : "))
                    texte = texte.replace(ligne, "%s : %s" % (champ, valeur), 1)
            return texte
        self.ia.corriger = claude_
        self.ecrit(YACINE, "ma correction")
        return self.texte()

    def valide(self):
        self.p.envoyer_cartes()
        self.clique(YACINE, "v", carte_envoi.actuelle(COMPTE, ID)["id"])


class TestP9Carte(_Base):
    @mock.patch.object(config, "STOCK_EXIGE", True)  # règle P2 en sommeil depuis le 22/12/2026 (Yacine) : testée allumée
    def test_les_dix_champs(self):
        carte_envoi.proposer(COMPTE, ID)
        t = self.texte()
        for ligne in ("Titre : Pantalon cargo ample kaki M", "Marque : Sans marque", "Taille : M", "État : Très bon état",
                      "Catégorie : Pantalons à jambes larges", "Couleur : Kaki", "Matériau : —",         # AC1 (22/12/2026)
                      "Prix : 28,90 €", "Colis : Petit", "Description :\n" + DESCRIPTION):
            self.assertIn(ligne, t)
        self.assertIn("lancher 20,00 €", t)
        self.assertIn("0 en stock", t)

    def test_elle_va_a_yacine_avec_les_boutons(self):
        carte_envoi.proposer(COMPTE, ID)
        self.p.envoyer_cartes()
        recus = [p for m, p in self.tg.envois if m in ("sendMessage", "sendPhoto")]
        self.assertEqual([p["chat_id"] for p in recus], [YACINE])
        self.assertIn("Titre : Pantalon", recus[0].get("caption") or recus[0]["text"])
        self.assertEqual(len(recus[0]["reply_markup"]["inline_keyboard"][0]), 3)

    def test_la_photo_de_la_carte_montre_toute_l_annonce(self):
        planche = config.DATA / "articles" / ID / "planche.jpg"
        planche.write_bytes(b"x")
        carte_envoi.proposer(COMPTE, ID)
        self.assertEqual(Path(carte_envoi.actuelle(COMPTE, ID)["photo"]), planche.resolve())

    def test_commande_annonce(self):
        self.assertEqual(aiguillage.ordre_annonce("annonce 1475"), "1475")
        self.assertEqual(aiguillage.ordre_annonce("Annonce 19"), "19")
        for t in ("annonce", "annonce du jour", "une annonce 1475", "annonce 1475 stp"):
            self.assertIsNone(aiguillage.ordre_annonce(t), t)
        self.ecrit(YACINE, "annonce 1475")
        self.assertEqual(carte_envoi.actuelle(COMPTE, ID)["statut"], "a_envoyer")
        self.ecrit(YACINE, "annonce 9999")
        self.assertIn("❌", self.tg.textes(YACINE)[-1])

    def test_pas_deux_cartes_pour_la_meme_annonce(self):
        self.assertEqual(carte_envoi.proposer(COMPTE, ID), carte_envoi.proposer(COMPTE, ID))

    def test_fiche_incomplete_pas_de_carte(self):
        with base.connexion() as c:
            c.execute("UPDATE fiches SET couleur='arc-en-ciel'")
        with self.assertRaises(carte_envoi.PasPrete):
            carte_envoi.proposer(COMPTE, ID)


class TestP9Modifier(_Base):
    def setUp(self):
        super().setUp()
        carte_envoi.proposer(COMPTE, ID)

    def test_chaque_champ_se_modifie(self):
        t = self.corrige(Titre="Cargo ample", Catégorie="autres pantalons", Marque="Finjani", Taille="l", État="bon état",
                         Couleur="noir", Matériau="Élasthanne", Prix="35", Colis="moyen", Description="Texte court.")
        for ligne in ("Titre : Cargo ample", "Catégorie : Autres pantalons", "Marque : FINJANI", "Taille : L", "État : Bon état",
                      "Couleur : Noir", "Matériau : Élasthanne", "Prix : 35,00 €", "Colis : Moyen", "Description :\nTexte court."):
            self.assertIn(ligne, t)
        self.assertNotIn("Pas changé", t)
        self.assertEqual(carte_envoi.actuelle(COMPTE, ID)["statut"], "a_envoyer")      # elle revient avant l'envoi

    def test_refus_expliques_et_ancienne_valeur_gardee(self):
        for champ, faux, garde in (("Prix", "15 €", "28,90 €"), ("Marque", "Stone Island", "Sans marque"),
                                   ("Marque", "Shein", "Sans marque"), ("Marque", "Cargo", "Sans marque"),
                                   ("Matériau", "Coton", "—"),
                                   ("Couleur", "arc-en-ciel", "Kaki"), ("Taille", "grande", "M"),
                                   ("Catégorie", "Robes", "Pantalons à jambes larges"), ("État", "comme neuf", "Très bon état"),
                                   ("Colis", "énorme", "Petit"), ("Titre", "Cargo neuf", "Pantalon cargo ample kaki M"),
                                   ("Prix", "abc", "28,90 €")):
            t = self.corrige(**{champ: faux})
            self.assertIn("Pas changé", t, (champ, faux))
            self.assertIn("%s : %s" % (champ, garde), t)

    def test_marque_absente_de_vinted(self):
        """Pavtros a bien fait le pantalon, mais Vinted ne connaît pas ce nom : le formulaire resterait vide."""
        with base.connexion() as c:
            c.execute("UPDATE fiches SET url='https://fr.shein.com/PAVTROS-Men-s-Pants-p-1.html'")
        t = self.corrige(Marque="PAVTROS", Titre="Jogging large Pavtros M")
        self.assertIn("mets-la plutôt dans le titre", t)
        self.assertIn("Marque : Sans marque", t)
        self.assertIn("Titre : Jogging large Pavtros M", t)

    def ligne_effacee(self, champ):
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])
        self.ia.corriger = lambda t, p: "\n".join(l for l in t.split("\n") if not l.startswith(champ + " : "))
        self.ecrit(YACINE, "enlève ça")
        return self.texte()

    def test_ligne_effacee_par_la_correction(self):
        """Vu en vrai le 22/12/2026 à 12h15 : la ligne « Matériau » effacée faisait échouer toute la correction."""
        self.assertIn("Matériau : —", self.ligne_effacee("Matériau"))          # facultatif chez Vinted : on le vide
        t = self.ligne_effacee("Couleur")                                        # obligatoire : on garde, et on le dit
        self.assertIn("Couleur : Kaki", t)
        self.assertIn("Pas changé : couleur, ce champ est obligatoire", t)

    def test_un_refus_n_empeche_pas_le_reste(self):
        t = self.corrige(Prix="1", Couleur="Noir")
        self.assertIn("Prix : 28,90 €", t)
        self.assertIn("Couleur : Noir", t)

    def test_les_avertissements_ne_s_empilent_pas(self):
        self.corrige(Prix="1")
        self.assertNotIn("Pas changé", self.corrige(Prix="33"))

    def test_l_etat_et_la_taille_suivent_dans_la_description(self):
        t = self.corrige(État="Neuf sans étiquette", Taille="L")
        self.assertIn("• État : neuf sans étiquette", t)
        self.assertIn("• Taille : L\n", t)

    def test_carte_illisible_rien_ne_change(self):
        avant = self.texte()
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])
        self.ia.corriger = lambda t, p: "n'importe quoi"
        self.ecrit(YACINE, "x")
        self.assertEqual(self.texte(), avant)
        self.assertEqual(carte_envoi.actuelle(COMPTE, ID)["statut"], "en_attente")

    def test_le_plancher_est_celui_de_son_compte(self):
        """Règle MC1 : le même article chez Eden a un autre plancher, qui ne change rien ici."""
        depot_prix.creer(ID, "Pantalon cargo ample kaki M", "eden")
        depot_prix.releve(ID, 4000, "M", compte="eden")
        self.assertIn("Prix : 25,90 €", self.corrige(Prix="25,90 €"))
        self.assertIn("Prix : 25,90 €", self.corrige(Prix="15,00 €"))        # sous son plancher à elle : refusé

    def test_une_phrase_de_prix_va_bien_a_la_correction(self):
        """« prix à 35 » pendant une ✏️ est la correction, pas l'ordre « prix <article> <montant> »."""
        self.p.envoyer_cartes()
        self.clique(YACINE, "m", carte_envoi.actuelle(COMPTE, ID)["id"])
        recu = []
        self.ia.corriger = lambda t, p: recu.append(p) or t
        self.ecrit(YACINE, "prix à 35")
        self.assertEqual(recu, ["prix à 35"])

    def test_description_avec_des_lignes_qui_ressemblent_a_des_champs(self):
        self.assertIn("Prix : 28,90 €", self.corrige(Description="Prix : ferme\nTaille : petite"))
        self.assertIn("Description :\nPrix : ferme\nTaille : petite", self.texte())


class TestP8RienSansAccord(_Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(config, "VINTED_RELIE", True)
        p.start()
        self.addCleanup(p.stop)
        base.ecrire("publication", "on")
        stock.fixer(COMPTE, ID, 2)

    def partants(self):
        return [a for _, a in publication.a_envoyer(COMPTE)]

    def test_sans_carte_en_attente_refusee(self):
        self.assertEqual(self.partants(), [])
        carte_envoi.proposer(COMPTE, ID)
        self.assertEqual(self.partants(), [])
        self.p.envoyer_cartes()
        self.assertEqual(self.partants(), [])
        self.clique(YACINE, "r", carte_envoi.actuelle(COMPTE, ID)["id"])
        self.assertEqual(self.partants(), [])

    def test_validee_part_exactement_comme_sur_la_carte(self):
        carte_envoi.proposer(COMPTE, ID)
        self.corrige(Prix="35", Marque="FINJANI", Colis="Moyen")
        self.valide()
        a, = self.partants()
        self.assertEqual((a.prix, a.marque, a.colis, a.titre, a.description),
                         ("35,00", "FINJANI", "Moyen", "Pantalon cargo ample kaki M", DESCRIPTION))
        self.assertEqual(a.categorie, annonce.PANTALONS + ["Pantalons à jambes larges"])
        self.assertEqual(len(a.photos), 2)
        self.assertEqual(depot_prix.article(ID)["prix"], 3500)             # le reste du bot connaît le vrai prix

    @mock.patch.object(config, "STOCK_EXIGE", True)  # règle P2 en sommeil depuis le 22/12/2026 (Yacine) : testée allumée
    def test_valider_ne_contourne_ni_l_interrupteur_ni_le_stock(self):
        carte_envoi.proposer(COMPTE, ID)
        self.valide()
        self.assertEqual(len(self.partants()), 1)
        stock.fixer(COMPTE, ID, 0)
        self.assertEqual(self.partants(), [])
        stock.fixer(COMPTE, ID, 1)
        publication.couper()
        self.assertEqual(self.partants(), [])

    def test_plancher_monte_apres_l_accord(self):
        carte_envoi.proposer(COMPTE, ID)
        self.valide()
        self.assertEqual(len(self.partants()), 1)
        depot_prix.achat_reel(ID, 4000)
        self.assertEqual(self.partants(), [])

    def test_photos_changees_apres_l_accord(self):
        carte_envoi.proposer(COMPTE, ID)
        self.valide()
        (config.DATA / "articles" / ID / "photos" / "plat.png").write_bytes(b"autre photo")
        self.assertEqual(self.partants(), [])

    def test_refusee_puis_redemandee(self):
        n = carte_envoi.proposer(COMPTE, ID)
        self.p.envoyer_cartes()
        self.clique(YACINE, "r", n)
        self.assertNotEqual(carte_envoi.proposer(COMPTE, ID), n)

    def test_cartes_proposees_toutes_seules_mais_pas_en_rafale(self):
        for i in range(4):
            self.fiche("90000000%d" % i)
            stock.fixer(COMPTE, "90000000%d" % i, 1)
        # Règle F2 (Yacine, 22/12/2026) : plus de lien avec la rampe, au plus CARTES_A_LA_FOIS en attente.
        with mock.patch.object(config, "CARTES_A_LA_FOIS", 2):
            publication.proposer_cartes()
            publication.proposer_cartes()
        self.assertEqual(len([c for c in cartes.par_statut("a_envoyer") if c["type"] == "envoi"]), 2)

    def test_une_refusee_n_est_pas_reproposee_toute_seule(self):
        n = carte_envoi.proposer(COMPTE, ID)
        self.p.envoyer_cartes()
        self.clique(YACINE, "r", n)
        with mock.patch("pilote.chaine.permises", return_value=5):
            publication.proposer_cartes()
        self.assertEqual(carte_envoi.actuelle(COMPTE, ID)["id"], n)

    def test_publication_coupee_la_carte_arrive_mais_rien_ne_part(self):
        """Règle F2 (Yacine, 22/12/2026) : il contrôle chaque fiche avant d'ouvrir la publication (avant : aucune carte)."""
        publication.couper()
        publication.proposer_cartes()
        self.assertIsNotNone(carte_envoi.actuelle(COMPTE, ID))
        self.valide()
        self.assertEqual(self.partants(), [])


class TestColis(unittest.TestCase):
    def test_la_relecture_exige_le_colis_choisi(self):
        a = annonce.Annonce("t", "d", ["Pantalons à jambes larges"], "Kaki", "", "35,00", photos=["face.png"], colis="Moyen")
        lu = dict(titre="t", description="d", categorie="Pantalons à jambes larges", marque="Sans marque", taille="M",
                  etat="Très bon état", couleur="Kaki", prix="35,00 €", photos=1, colis_petit=False, colis="Moyen")
        self.assertEqual(vinted.ecarts(a, lu), [])
        self.assertTrue(vinted.ecarts(a, dict(lu, colis="Petit", colis_petit=True)))


if __name__ == "__main__":
    unittest.main()
