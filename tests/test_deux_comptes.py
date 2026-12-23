"""Règle MC1 (validée par Yacine, 22/12/2026) : le même article Shein peut être sur deux comptes, chacun avec SA fiche,
SON prix, SON plancher et SON stock. Rien de l'un ne change l'autre. Un article ambigu n'est jamais deviné."""
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("PILOTE_DATA", tempfile.mkdtemp())
from pilote import aiguillage, base, boutique, carte_fiche, champs, config, depot_fiches, depot_prix, prix, publication, publieur, stock  # noqa: E402

V, E, ART = "vittoria_nike", "eden", "563084742"

ANCIEN = """
CREATE TABLE fiches(
  id TEXT PRIMARY KEY, compte TEXT NOT NULL, url TEXT, titre TEXT, type TEXT, taille TEXT, couleur TEXT, matiere TEXT,
  description TEXT, mesures TEXT, dossier TEXT, statut TEXT NOT NULL, doute TEXT, carte INTEGER, cree_le REAL NOT NULL);
CREATE TABLE prix_articles(
  id TEXT PRIMARY KEY, titre TEXT NOT NULL, compte TEXT, achat INTEGER, taille TEXT, coupon INTEGER NOT NULL DEFAULT 0,
  releve_le REAL, source TEXT, prix INTEGER, premier_prix INTEGER, plancher INTEGER, manuel INTEGER NOT NULL DEFAULT 0,
  marche INTEGER, marche_n INTEGER, publie_le REAL, vendu_le REAL, masque INTEGER NOT NULL DEFAULT 0,
  baisses INTEGER NOT NULL DEFAULT 0, favoris INTEGER NOT NULL DEFAULT 0, cree_le REAL NOT NULL);
"""


class _BaseNeuve(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.data = Path(d.name)
        p = mock.patch.object(config, "DATA", self.data)
        p.start()
        self.addCleanup(p.stop)


def fiche(compte, titre, achat, ident=ART, statut="prete"):
    f = dict(id=ident, compte=compte, url="https://fr.shein.com/x-p-%s.html" % ident, titre=titre, type="bas", taille="M",
             couleur="noir", matiere="100% Polyester", description="d", mesures="", dossier="/x/" + compte, statut=statut)
    depot_prix.creer(ident, titre, compte)
    depot_prix.releve(ident, achat, "M", compte=compte)
    depot_fiches.enregistrer(f)
    return f


class TestChacunSaFiche(_BaseNeuve):
    def setUp(self):
        super().setUp()
        self.v, self.e = fiche(V, "Pantalon de Vittoria", 1100), fiche(E, "Pantalon d'Eden", 2000)

    def test_les_deux_fiches_existent(self):
        self.assertEqual([f["titre"] for f in depot_fiches.fiches(V, "prete")], ["Pantalon de Vittoria"])
        self.assertEqual([f["titre"] for f in depot_fiches.fiches(E, "prete")], ["Pantalon d'Eden"])

    def test_chacun_son_prix_et_son_plancher(self):
        self.assertEqual((depot_prix.article(ART, V)["achat"], depot_prix.article(ART, E)["achat"]), (1100, 2000))
        self.assertEqual((depot_prix.plancher_de(ART, V), depot_prix.plancher_de(ART, E)), (2100, 3000))

    def test_prix_a_la_main_seulement_chez_lui(self):
        avant = dict(depot_prix.article(ART, V))
        depot_prix.fixer_a_la_main(ART, 3590, E)
        self.assertEqual(depot_prix.article(ART, E)["prix"], 3590)
        self.assertEqual(dict(depot_prix.article(ART, V)), avant)

    def test_releve_achat_marche_et_baisse_seulement_chez_lui(self):
        avant = dict(depot_prix.article(ART, V))
        depot_prix.releve(ART, 2500, "M", compte=E)
        depot_prix.achat_reel(ART, 2400, E)
        depot_prix.marche(ART, [5000], E)
        attendu = depot_prix.article(ART, E)["plancher"] + 100
        self.assertTrue(depot_prix.baisse_verifiee(ART, attendu, attendu, E))
        self.assertEqual(dict(depot_prix.article(ART, V)), avant)

    def test_achat_reel_ne_corrige_que_les_ventes_du_compte(self):
        for c in (V, E):
            boutique.enregistrer_vente("v-" + c, c, "t", 3000, annonce=ART, cout=1)
        _, n = depot_prix.achat_reel(ART, 900, E)
        self.assertEqual(n, 1)
        self.assertEqual(boutique.vente("v-" + V)["cout"], 1)

    def test_la_carte_montre_le_prix_du_bon_compte(self):
        self.assertIn("Achat 11,00", carte_fiche.texte_fiche(self.v))
        self.assertIn("Achat 20,00", carte_fiche.texte_fiche(self.e))

    def test_baisses_disent_le_compte(self):
        with base.connexion() as c:
            c.execute("UPDATE prix_articles SET publie_le=?", (time.time() - 4 * 86400,))
        self.assertEqual({b["compte"] for b in depot_prix.baisses_a_faire()}, {V, E})

    def test_en_ligne_seulement_chez_lui(self):
        p = publieur.Publieur(E)
        with base.connexion() as c:
            pub = c.execute("INSERT INTO publications(compte,article,etat,le) VALUES(?,?,'clic',?)", (E, ART, time.time())).lastrowid
        a = mock.Mock(prix="35,90", titre="t", categorie=["x"])
        with mock.patch.object(publieur.alertes, "signaler"):
            p._en_ligne(pub, self.e, a, publieur.Resultat("en_ligne", "1", "", ""))
        self.assertIsNone(depot_prix.article(ART, V)["publie_le"])
        self.assertIsNotNone(depot_prix.article(ART, E)["publie_le"])
        self.assertEqual(depot_fiches.fiches(V, "prete")[0]["id"], ART)


    def test_chacun_ses_alertes(self):
        from pilote import controle_prix
        c = controle_prix.ControlePrix(lambda url, taille: 9900)            # Shein trop cher pour les deux
        c.verifier(self.v), c.verifier(self.e)
        controle_prix.ControlePrix(lambda url, taille: 500).verifier(self.e)     # réglé chez Eden seulement
        with base.connexion() as b:
            ouverts = [r["cle"] for r in b.execute("SELECT cle FROM problemes WHERE regle_le IS NULL")]
        self.assertEqual(len(ouverts), 1)
        self.assertNotIn("eden", ouverts[0])


class TestJamaisDeviner(_BaseNeuve):
    def setUp(self):
        super().setUp()
        fiche(V, "Pantalon de Vittoria", 1100)
        fiche(E, "Pantalon d'Eden", 2000)

    def test_sans_compte_l_article_est_ambigu(self):
        self.assertIsNone(depot_prix.article(ART))
        with self.assertRaises(prix.PrixInterdit):
            depot_prix.fixer_a_la_main(ART, 5000)
        with self.assertRaises(stock.ArticleIntrouvable):
            stock.trouver("4742")

    def test_le_nom_du_compte_tranche(self):
        self.assertEqual(stock.trouver("4742 eden")["compte"], E)
        self.assertEqual(stock.trouver("4742 Vittoria_nike")["compte"], V)

    def test_le_nom_du_compte_seul_ne_designe_rien(self):
        with base.connexion() as c:
            c.execute("DELETE FROM fiches WHERE compte=?", (V,))
        with self.assertRaises(stock.ArticleIntrouvable):
            stock.trouver("eden")

    def test_la_reference_affichee_marche_telle_quelle(self):
        for f in stock.suivies():
            r = stock.reference(f)
            self.assertEqual(stock.trouver(r)["compte"], f["compte"], r)

    def test_la_reference_reste_courte_sans_ambiguite(self):
        fiche(V, "Autre", 1100, ident="469411475")
        self.assertEqual(stock.reference(stock.trouver("1475")), "1475")

    def test_les_commandes_acceptent_le_compte(self):
        self.assertEqual(aiguillage.ordre_annonce("annonce 4742 eden"), "4742 eden")
        self.assertEqual(aiguillage.ordre_en_ligne("pas en ligne 4742 eden"), (False, "4742 eden"))
        self.assertEqual(aiguillage.ordre_stock("stock 4742 eden 2"), ("4742 eden", 2))
        self.assertIsNone(aiguillage.ordre_annonce("annonce 4742 est elle bien partie"))

    def test_prix_et_achat_par_telegram(self):
        from pilote import ordres
        self.assertIn("✅", ordres.ordre_prix("prix", ART + " eden", "35,90"))
        self.assertEqual(depot_prix.article(ART, E)["prix"], 3590)
        self.assertNotEqual(depot_prix.article(ART, V)["prix"], 3590)
        self.assertIn("❌", ordres.ordre_prix("prix", "eden", "35,90"))


class TestMigration(_BaseNeuve):
    """La base du serveur garde tout quand elle passe au nouveau rangement."""

    def setUp(self):
        super().setUp()
        self.c = sqlite3.connect(str(self.data / "pilote.db"))
        self.c.executescript(ANCIEN)
        self.c.execute("INSERT INTO fiches(id,compte,titre,statut,doute,carte,cree_le) VALUES('1',?,'A','doute','raison',25,5.5)", (V,))
        self.c.execute("INSERT INTO prix_articles(id,titre,compte,achat,prix,plancher,manuel,cree_le) VALUES('1','A',?,1100,3500,2100,1,5.5)", (V,))
        self.c.execute("INSERT INTO prix_articles(id,titre,compte,cree_le) VALUES('2','sans compte',NULL,1)")
        self.c.commit()
        self.c.close()

    def test_rien_ne_se_perd(self):
        f, p = depot_fiches.fiches(V, "doute")[0], depot_prix.article("1", V)
        self.assertEqual((f["titre"], f["doute"], f["carte"], f["cree_le"]), ("A", "raison", 25, 5.5))
        self.assertEqual((p["achat"], p["prix"], p["plancher"], p["manuel"], p["cree_le"]), (1100, 3500, 2100, 1, 5.5))
        self.assertEqual(depot_prix.article("2")["titre"], "sans compte")

    def test_le_meme_article_peut_ensuite_aller_sur_l_autre_compte(self):
        fiche(E, "B", 2000, ident="1")
        self.assertEqual(len(depot_fiches.fiches(V, "doute") + depot_fiches.fiches(E, "prete")), 2)
        self.assertEqual(depot_prix.article("1", V)["prix"], 3500)

    def test_deux_programmes_en_meme_temps(self):
        import threading
        erreurs = []

        def ouvre():
            try:
                depot_fiches.fiches(V, "doute")
            except Exception as e:
                erreurs.append(e)
        fils = [threading.Thread(target=ouvre) for _ in range(8)]
        [t.start() for t in fils]
        [t.join() for t in fils]
        self.assertEqual(erreurs, [])
        self.assertEqual(len(depot_fiches.fiches(V, "doute")), 1)


if __name__ == "__main__":
    unittest.main()
