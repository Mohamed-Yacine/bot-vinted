"""Audit du 21/12/2026, lot 1 : plus aucune fiche perdue, plus de blocage.

  L1. Un doute très long ne fait jamais perdre la fiche.
  L2. La fiche est enregistrée (« redigee ») AVANT que l'article soit noté « vu » ; une panne sur un article
      n'arrête pas les autres, l'article est repris à la recherche suivante, et écarté après 3 échecs.
  L3. Codex a un délai maximum ; figé ou en panne, la séance s'arrête, la fiche attend, le bot continue.
"""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import test_pilote  # noqa: F401
from pilote import base, boutique, cartes, chaine, claude, config, depot_fiches, depot_prix, redaction, seance_photo, shein, visites_shein
from test_chaine import FICHE, FauxStudio

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import studio  # noqa: E402

COMPTE = "vittoria_nike"


def ident():
    return str(time.time_ns())


def article(i):
    return {"produit": i, "url": "https://fr.shein.com/x-p-%s.html" % i, "photos": ["p%s.jpg" % i], "prix": 1100,
            "taille": "M", "bouton_taille": "M", "titre_page": "Cargo", "texte": "..."}


def statut(i):
    with base.connexion() as c:
        f = c.execute("SELECT statut FROM fiches WHERE id=?", (i,)).fetchone()
    return f["statut"] if f else None


class TestL1DouteTresLong(unittest.TestCase):
    def test_fiche_gardee_et_carte_envoyee(self):
        i = ident()
        depot_prix.creer(i, "Cargo vert", COMPTE)
        depot_prix.releve(i, 1056, "M")
        f = dict(FICHE, id=i, compte=COMPTE, url="u", photos_page=["u1"], doutes=[], remarques=["r" * 900])
        with mock.patch.object(seance_photo, "lire_photos", return_value=[{"url": "u1", "angle": "face", "coloris_vendu": True}]), \
             mock.patch.object(claude, "regarder", return_value={"conforme": False, "couleur_ok": True, "raison": "écart. " * 900}):
            f, _, _ = seance_photo.photos_et_validation(f, COMPTE, studio_mod=FauxStudio())
        texte = cartes.lire(f["carte"])["texte"]
        self.assertEqual(statut(i), "doute")
        self.assertLessEqual(len(texte), cartes.TEXTE_MAX)
        self.assertIn("Prix affiché", texte)                 # le doute est raccourci, pas l'annonce


class TestL2Pannes(unittest.TestCase):
    def setUp(self):
        self.messages = []

    def traiter(self, ids, photos, a_faire=10):
        with mock.patch.object(redaction, "rediger", side_effect=lambda a, **k: dict(FICHE, doutes=[], remarques=[])), \
             mock.patch.object(seance_photo, "photos_et_validation", side_effect=photos):
            return chaine.traiter([article(i) for i in ids], COMPTE, lambda t, photo=None: self.messages.append(t), a_faire)

    def test_une_panne_garde_la_fiche_et_continue(self):
        a, b = ident(), ident() + "1"

        def photos(f, compte):
            if f["id"] == a:
                raise OSError("réseau coupé")
            f = dict(f, statut="prete")
            depot_fiches.enregistrer(f)
            return f, "texte", None
        self.traiter([a, b], photos)
        self.assertEqual(statut(a), "redigee")               # reprise à la prochaine recherche
        self.assertEqual(statut(b), "prete")
        self.assertTrue(any("réessaie" in m for m in self.messages))

    def test_enregistree_avant_d_etre_vue(self):
        i = ident()
        ordre = []
        vrai = depot_fiches.enregistrer
        with mock.patch.object(redaction, "rediger", side_effect=lambda a, **k: dict(FICHE, doutes=[], remarques=[])), \
             mock.patch.object(depot_fiches, "enregistrer", side_effect=lambda f: (ordre.append("fiche"), vrai(f))), \
             mock.patch.object(shein, "marquer_vu", side_effect=lambda *a: ordre.append("vu")):
            chaine.preparer(article(i), COMPTE)
        self.assertEqual(ordre, ["fiche", "vu"])
        self.assertEqual(statut(i), "redigee")

    def test_trois_echecs_ecartee(self):
        i = ident()
        for _ in range(3):
            self.traiter([i], OSError("toujours cassé"))
        self.assertEqual(statut(i), "ecartee")

    def test_une_fiche_en_attente_illisible_ne_bloque_pas_la_recherche(self):
        i, lus = ident(), []
        depot_fiches.enregistrer({"id": i, "compte": "lot1", "statut": "redigee", "url": "https://fr.shein.com/x-p-1.html", "titre": "Cargo"})

        def chercher(mots, compte, page=None):
            lus.append(mots)
            if mots.startswith("http"):
                raise ValueError("page illisible")
            return []
        with mock.patch.dict(config.TAILLE_COMPTE, {"lot1": "M"}), mock.patch.object(visites_shein, "feu_vert", return_value=(True, None, "")), \
             mock.patch.object(visites_shein, "noter_recherche"), mock.patch.object(shein, "chercher", side_effect=chercher):
            chaine.chercher("cargo", "lot1", lambda t, photo=None: None)
        self.assertEqual(lus[-1], "cargo")
        self.assertEqual(statut(i), "redigee")


class TestL2UnArticleIllisible(unittest.TestCase):
    """shein.chercher : une page qui casse est sautée ; trois de suite arrêtent (Shein ou le réseau est en panne)."""
    def chercher(self, lire):
        liens = ["https://fr.shein.com/a-p-%s%d.html" % (ident(), n) for n in range(5)]
        self.ouverts = []

        def un(p, lien, taille):
            self.ouverts.append(lien)
            return lire(len(self.ouverts), lien)
        with mock.patch.dict(config.TAILLE_COMPTE, {"lot1b": "M"}), \
             mock.patch.object(shein, "liens_resultats", side_effect=[(liens, 0), ([], 0), ([], 0)]), \
             mock.patch.object(shein, "controler_connexion"), mock.patch.object(shein, "lire_article", side_effect=un):
            return shein.chercher("cargo", "lot1b", garder=3, page=object())

    def bon(self, lien):
        p = shein.LIEN_PRODUIT.search(lien).group(1)
        return {"produit": p, "titre_page": "Cargo large", "dispo": True, "photos": ["f" + p], "prix": 1000, "url": lien}

    def test_clic_impossible_article_saute(self):
        def lire(n, lien):
            if n == 1:
                raise shein.ClicImpossible("fenêtre par-dessus")
            return self.bon(lien)
        self.assertEqual(len(self.chercher(lire)), 3)

    def test_trois_pannes_de_suite_arretent(self):
        with self.assertRaises(ValueError):
            self.chercher(lambda n, lien: (_ for _ in ()).throw(ValueError("cassé")))
        self.assertEqual(len(self.ouverts), 3)

    def test_une_verification_arrete_toujours(self):
        with self.assertRaises(shein.Verification):
            self.chercher(lambda n, lien: (_ for _ in ()).throw(shein.Verification("v")))
        self.assertEqual(len(self.ouverts), 1)


class TestL3CodexFige(unittest.TestCase):
    def codex(self, script, delai):
        with tempfile.TemporaryDirectory() as d:
            faux = Path(d) / "codex"
            faux.write_text("#!/bin/sh\n" + script)
            faux.chmod(0o755)
            with mock.patch.dict("os.environ", {"PATH": d + ":/usr/bin:/bin"}), mock.patch.object(studio, "DOSSIER", Path(d)), \
                 mock.patch.object(studio, "CODEX_DELAI", delai):
                return studio.codex_image("x", Path(d) / "a.png", [])

    def test_fige(self):
        debut = time.time()
        with self.assertRaises(studio.Panne):
            self.codex("sleep 30 & sleep 30\n", 1)            # un enfant aussi : tout le groupe est arrêté
        self.assertLess(time.time() - debut, 10)

    def test_en_panne(self):
        with self.assertRaises(studio.Panne):
            self.codex("exit 1\n", 10)

    def test_refus_du_generateur_n_est_pas_une_panne(self):
        self.assertFalse(self.codex("exit 0\n", 10))

    def test_reussi(self):
        self.assertTrue(self.codex("touch a.png\n", 10))

    def test_la_chaine_continue(self):
        a, b, messages = ident(), ident() + "1", []
        with mock.patch.object(redaction, "rediger", side_effect=lambda x, **k: dict(FICHE, doutes=[], remarques=[])), \
             mock.patch.object(seance_photo, "photos_et_validation", side_effect=studio.Panne("Codex ne répond plus")) as photos:
            reste = chaine.traiter([article(a), article(b)], COMPTE, lambda t, photo=None: messages.append(t), 5)
        self.assertEqual(photos.call_count, 1)                # Codex en panne : inutile d'insister sur le suivant
        self.assertEqual((statut(a), statut(b)), ("redigee", "redigee"))
        self.assertEqual(reste, 0)
        self.assertTrue(any("Codex ne répond plus" in m for m in messages))
        self.assertFalse(any("quota de" in m for m in messages))   # la vraie raison, pas « quota atteint »


class TestMinuit(unittest.TestCase):
    def test_trois_verifications_a_23h50_pause_jusqu_a_9h(self):
        import datetime
        from zoneinfo import ZoneInfo
        def h(j, heure, m=0):
            return datetime.datetime(2027, 3, j, heure, m, tzinfo=ZoneInfo(config.FUSEAU)).timestamp()
        base.ecrire("shein_verifs_2027-03-10", "3")
        self.addCleanup(base.ecrire, "shein_verifs_2027-03-10", "0")
        with mock.patch.object(base, "lire", side_effect=lambda c, d=None, vrai=base.lire: "0" if c == "shein_derniere" else vrai(c, d)):
            ok, quand, _ = visites_shein.feu_vert(h(11, 0, 55))
            self.assertFalse(ok)
            self.assertEqual(boutique.jour(quand, "%d %H:%M"), "11 09:00")
            self.assertTrue(visites_shein.feu_vert(h(11, 9, 5))[0])


if __name__ == "__main__":
    unittest.main()
