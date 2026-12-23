"""Tests de la chaîne des fiches : recherche Shein (fausse page), vérification humaine, rédaction, rampe, validation."""
import time
import unittest
from pathlib import Path
from unittest import mock

import test_pilote  # noqa: F401  (base de test)
from pilote import aiguillage, base, boutique, cartes, chaine, claude, config, depot_fiches, depot_prix, redaction, seance_photo, shein


class FaussePage:
    """Une page qui affiche une vérification pendant `verif` lectures, puis la page normale."""
    def __init__(self, verif=0, url="https://fr.shein.com/x-p-1.html"):
        self.verif, self.url, self.frames = verif, url, []

    def evaluate(self, js):
        if self.verif > 0:
            self.verif -= 1
            return "êtes-vous humain ? faites glisser le curseur"
        return "pantalon cargo"


class TestShein(unittest.TestCase):
    def test_galerie_900(self):
        src = ["https://img.ltwebstatic.com/v4/j/dps/PS1/abc_thumbnail_220x293.webp",
               "//img.ltwebstatic.com/v4/j/dps/PS1/abc_thumbnail_405x552.jpg",
               "https://img.ltwebstatic.com/v4/j/dps/PS1/def_thumbnail_220x293.webp", "https://autre.com/x.jpg"]
        self.assertEqual(shein.galerie(src), ["https://img.ltwebstatic.com/v4/j/dps/PS1/abc_thumbnail_900x.jpg",
                                              "https://img.ltwebstatic.com/v4/j/dps/PS1/def_thumbnail_900x.jpg"])

    def test_galerie_complete_du_coloris(self):
        html = ('x "allColorDetailImages":{"111":[{"origin_image":"//img.ltwebstatic.com/images3_pi/a/b_thumbnail_900x.webp"},'
                '{"origin_image":"//img.ltwebstatic.com/v4/j/pi/c_thumbnail_900x.webp"}],"222":[{"origin_image":'
                '"//img.ltwebstatic.com/v4/j/pi/autre_thumbnail_900x.webp"}]} y')
        self.assertEqual(shein.galerie_complete(html, "111"), [
            "https://img.ltwebstatic.com/images3_pi/a/b_thumbnail_900x.jpg",
            "https://img.ltwebstatic.com/v4/j/pi/c_thumbnail_900x.jpg"])     # pas les photos de l'autre coloris
        self.assertEqual(shein.galerie_complete("rien", "111"), [])

    def test_donnees_structurees(self):
        html = ('"sizeInfo":{"dimensionAttrInfo":[{"attr_name":"Tour de hanches ","attr_name_en":"Hip Size"}],'
                '"sizeInfo":[{"attr_id":"87","attr_value_name":"S","Tour de hanches ":" 110 cm"},'
                '{"attr_id":"87","attr_value_name":"M","Tour de hanches ":" 114 cm","Longueur ":" 101.9 cm"}]} '
                '"materialInfoList":[{"attrName":"Composition","attrValue":"100% Polyester"}] '
                '"productDetails":[{"attr_name":"Type","attr_value":"Pantalons cargo"}]')
        s = shein.donnees_structurees(html, "M")
        self.assertIn("taille M : Tour de hanches : 114 cm, Longueur : 101.9 cm", s)
        self.assertNotIn("110", s)
        self.assertIn("Composition : 100% Polyester", s)
        self.assertIn("Type : Pantalons cargo", s)

    def test_galerie_anciens_chemins(self):
        src = ["https://img.ltwebstatic.com/images3_pi/2023/05/26/1685abc_thumbnail_220x293.webp"]
        self.assertEqual(shein.galerie(src), ["https://img.ltwebstatic.com/images3_pi/2023/05/26/1685abc_thumbnail_900x.jpg"])

    def test_taille_repetee_rupture(self):
        t = [{"t": "38 (M)", "off": False}, {"t": "M", "off": True}, {"t": "38 (M)", "off": False}]
        self.assertEqual(shein.taille_dispo(t, "M"), ("38 (M)", False))
        t = [{"t": "38 (M)", "off": False}, {"t": "M", "off": False}]
        self.assertEqual(shein.taille_dispo(t, "M"), ("38 (M)", True))

    def test_taille_du_compte(self):
        t = [{"t": "36 (S)", "off": False}, {"t": "38 (M)", "off": True}]
        self.assertEqual(shein.taille_dispo(t, "M"), ("38 (M)", False))   # en rupture : sauté
        self.assertEqual(shein.taille_dispo(t, "S"), ("36 (S)", True))
        self.assertEqual(shein.taille_dispo(t, "L"), (None, False))

    def test_prix(self):
        self.assertEqual(shein.lire_prix("Dès 10,56€ 21,17€ -50%"), 1056)

    def test_verification_passee_par_yacine(self):
        page = FaussePage(verif=3)
        with mock.patch.object(shein, "pause"):
            shein.attendre_verification(page, dormir=lambda s: None)
        self.assertFalse(shein.est_verification(page))

    def test_verification_abandon_apres_30_min(self):
        page = FaussePage(verif=10 ** 6)
        horloge = [time.time()]

        def dormir(s):
            horloge[0] += s
        with self.assertRaises(shein.Verification):
            shein.attendre_verification(page, dormir=dormir, maintenant=lambda: horloge[0])
        self.assertTrue(base.lire("shein_a_reprendre"))

    def test_jamais_resolue_par_le_bot(self):
        page = FaussePage(verif=2)
        page.mouse = mock.Mock()
        page.get_by_text = mock.Mock()
        with mock.patch.object(shein, "pause"):
            shein.attendre_verification(page, dormir=lambda s: None)
        page.mouse.assert_not_called()          # aucun clic, aucun glisser
        page.get_by_text.assert_not_called()

    def test_article_sans_photo_ne_bloque_pas_les_autres(self):
        # Bug du 21/12 : un article noté sans photo (« pas un cargo ») rendait TOUS les autres « déjà vus ».
        shein.marquer_vu("cpt-bug", "900", None)
        self.assertTrue(shein.deja_vu("cpt-bug", "900", None))
        self.assertFalse(shein.deja_vu("cpt-bug", "901", None))
        self.assertFalse(shein.deja_vu("cpt-bug", "902", "photo-z"))

    def test_doublons(self):
        shein.marquer_vu("cpt", "111", "photo-a")
        self.assertTrue(shein.deja_vu("cpt", "111", None))
        self.assertTrue(shein.deja_vu("cpt", "222", "photo-a"))   # même photo
        self.assertFalse(shein.deja_vu("autre", "111", None))      # autre compte


class TestOrdres(unittest.TestCase):
    def test_cherche(self):
        comptes = {"vittoria_nike": "M"}
        self.assertEqual(aiguillage.ordre_cherche("cherche pantalon cargo", comptes), ("pantalon cargo", "vittoria_nike"))
        self.assertEqual(aiguillage.ordre_cherche("cherche cargo vittoria_nike", comptes), ("cargo", "vittoria_nike"))
        lien = "https://fr.shein.com/Coolane-Cargo-p-62079436.html?mallCode=1"
        self.assertEqual(aiguillage.ordre_cherche(lien, comptes), (lien, "vittoria_nike"))
        self.assertIsNone(aiguillage.ordre_cherche("tu peux chercher un cargo ?", comptes))


FICHE = {"est_cargo": True, "titre": "Pantalon cargo parachute vert kaki taille M", "type": "bas", "taille": "M / 38",
         "couleur": "vert kaki", "matiere": "100 % polyester", "mesures": "Tour de taille 70 cm, longueur 102 cm",
         "description": "Pantalon cargo parachute, en très bon état. Tissu fluide et léger.", "doutes": []}
# Règles E1 et E2 de Yacine (21/12/2026) : l'annonce est en « Très bon état » et « Sans marque ».
# Cette fiche disait avant « neuf, jamais porté » et « Marque : Shein » : les deux sont maintenant interdits.


class TestRedaction(unittest.TestCase):
    def test_phrases_interdites(self):
        for t in ("Selon le vendeur c'est du coton", "Le tableau indique 70 cm", "Demandez-moi avant d'acheter",
                  "La fiche dit M"):
            self.assertTrue(redaction.phrases_interdites(t), t)
        self.assertFalse(redaction.phrases_interdites(FICHE["description"]))

    def test_vraie_matiere_et_marque(self):
        f = redaction.rediger({"taille": "M", "texte": "..."}, demander=lambda *a, **k: dict(FICHE))
        self.assertEqual(f["matiere"], "100 % polyester")
        self.assertEqual(f["marque"], "Sans marque")           # règle E2
        self.assertNotIn("Marque", f["description"])

    def test_phrase_interdite_reecrite(self):
        appels = []

        def demander(systeme, message, schema, delai=0):
            appels.append(message)
            if len(appels) == 1:
                return dict(FICHE, titre="Cargo neuf vert M")      # AC2 (22/12/2026) : seul le titre est encore une phrase
            return {"texte": "Cargo vert M"}
        f = redaction.rediger({"taille": "M", "texte": "..."}, demander=demander)
        self.assertEqual(len(appels), 2)
        self.assertEqual(f["titre"], "Cargo vert M")
        self.assertFalse(redaction.phrases_interdites(f["description"]))

    def test_matiere_absente_doute(self):
        f = redaction.rediger({"taille": "M", "texte": "..."}, demander=lambda *a, **k: dict(FICHE, matiere=""))
        self.assertIn("composition absente de la page", f["doutes"])


class TestRampe(unittest.TestCase):
    def test_rampe(self):
        """Changé le 22/12/2026 (Yacine) : la rampe commence à 1 annonce, plus de jour à 0. Un compte sans date de début
        compte à partir de sa première annonce (test_rythme.py)."""
        debut = time.mktime(time.strptime("2026-12-19 12", "%Y-%m-%d %H"))
        with mock.patch.dict(config.DEBUT_COMPTES, {"neuf": "2026-12-19"}):
            self.assertEqual([chaine.permises("neuf", debut + j * 86400) for j in range(6)], [1, 2, 3, 5, 5, 5])

    def test_besoin_tient_compte_des_fiches_pretes(self):
        with mock.patch.dict(config.DEBUT_COMPTES, {"r2": "2020-01-01"}):
            self.assertEqual(chaine.besoin("r2"), 5)
            depot_fiches.enregistrer({"id": "p%d" % time.time_ns(), "compte": "r2", "statut": "prete"})
            self.assertEqual(chaine.besoin("r2"), 4)


class TestCartesDoute(unittest.TestCase):
    def test_carte_refusee_libere_la_place(self):
        with mock.patch.dict(config.DEBUT_COMPTES, {"r3": "2020-01-01"}):
            n = cartes.creer("fiche", "doute test")
            depot_fiches.enregistrer({"id": "d%d" % time.time_ns(), "compte": "r3", "statut": "doute", "carte": n})
            self.assertEqual(chaine.besoin("r3"), 4)
            cartes.changer(n, "a_envoyer", "refuse")
            self.assertEqual(chaine.besoin("r3"), 5)


class FauxStudio:
    class Ecarte(Exception):
        pass

    def __init__(self, livrees_vues=("face", "profil", "plat")):
        self.vues = livrees_vues

    def fabriquer(self, nom, dossier, refs, art):
        (dossier / "fournisseur").mkdir(exist_ok=True)
        (dossier / "fournisseur" / "1_face.jpg").write_bytes(b"x")
        (dossier / "photos").mkdir(exist_ok=True)
        livrees = []
        for v in self.vues:
            p = dossier / "photos" / ("%s.png" % v)
            p.write_bytes(b"x")
            livrees.append(p)
        return {"livrees": livrees, "journal": [{"vue": v, "controle": "conforme"} for v in self.vues],
                "non_faites": [], "generees": 3, "cout": 0, "minutes": 1, "texte": ""}

    def planche(self, photos, sortie):
        Path(sortie).write_bytes(b"x")


class TestValidation(unittest.TestCase):
    def fiche(self):
        i = "v%d" % time.time_ns()
        depot_prix.creer(i, "Cargo vert", "vittoria_nike")
        depot_prix.releve(i, 1056, "M")
        return dict(FICHE, id=i, compte="vittoria_nike", url="u", photos_page=["u1"], doutes=[])

    def lancer(self, f, final, studio=None):
        with mock.patch.object(seance_photo, "lire_photos", return_value=[{"url": "u1", "angle": "face", "coloris_vendu": True}]), \
             mock.patch.object(claude, "regarder", return_value=final):
            return seance_photo.photos_et_validation(f, "vittoria_nike", studio_mod=studio or FauxStudio())

    def test_sans_doute_acceptee_seule(self):
        f, texte, planche = self.lancer(self.fiche(), {"conforme": True, "couleur_ok": True, "raison": ""})
        self.assertEqual(f["statut"], "prete")
        self.assertIsNone(f["carte"])
        self.assertIn("Prix affiché 29,90", texte)
        self.assertIn("100 % polyester", texte)

    def test_couleur_qui_ne_colle_pas_carte(self):
        f, texte, planche = self.lancer(self.fiche(), {"conforme": True, "couleur_ok": False, "raison": "noir sur la photo"})
        self.assertEqual(f["statut"], "doute")
        self.assertIn("couleur", cartes.lire(f["carte"])["texte"])

    def test_pas_de_photo_a_plat_doute(self):
        f, _, _ = self.lancer(self.fiche(), {"conforme": True, "couleur_ok": True, "raison": ""},
                              studio=FauxStudio(("plat_dos",)))
        self.assertEqual(f["statut"], "doute")

    def test_claude_ne_repond_pas_doute(self):
        f = self.fiche()
        with mock.patch.object(seance_photo, "lire_photos", return_value=[{"url": "u1", "angle": "face", "coloris_vendu": True}]), \
             mock.patch.object(claude, "regarder", side_effect=claude.ErreurClaude("x")):
            f, _, _ = seance_photo.photos_et_validation(f, "vittoria_nike", studio_mod=FauxStudio())
        self.assertEqual(f["statut"], "doute")

    def test_pas_de_face_article_saute_sans_studio(self):
        studio = FauxStudio()
        studio.fabriquer = mock.Mock(side_effect=AssertionError("le studio ne doit pas tourner"))
        with mock.patch.object(seance_photo, "lire_photos", return_value=[{"url": "u1", "angle": "detail", "coloris_vendu": True}]):
            f, _, planche = seance_photo.photos_et_validation(self.fiche(), "vittoria_nike", studio_mod=studio)
        self.assertEqual(f["statut"], "ecartee")
        self.assertIsNone(planche)

    def test_rien_n_est_publie(self):
        """Changé le 22/12/2026 (Yacine) : le bot sait maintenant publier (VINTED_RELIE), mais tout reste coupé tant qu'il
        n'a pas écrit « publication on »."""
        from pilote import publication
        self.assertTrue(config.VINTED_RELIE)
        with mock.patch.object(publication.base, "lire", return_value=None):
            self.assertFalse(publication.ouverte())




class TestFichesEnAttente(unittest.TestCase):
    def test_finit_d_abord_les_fiches_redigees(self):
        appels, messages = [], []
        with mock.patch.dict(config.DEBUT_COMPTES, {"r4": "2020-01-01"}), \
             mock.patch.dict(config.TAILLE_COMPTE, {"r4": "M"}), \
             mock.patch.object(shein, "chercher", side_effect=lambda mots, compte, page=None: appels.append(mots) or []):
            depot_fiches.enregistrer({"id": "w%d" % time.time_ns(), "compte": "r4", "statut": "redigee",
                                "url": "https://fr.shein.com/x-p-555.html", "titre": "Cargo en attente"})
            chaine.chercher("cargo", "r4", lambda t, photo=None: messages.append(t))
        self.assertEqual(appels[0], "https://fr.shein.com/x-p-555.html")   # la fiche en attente passe d'abord
        self.assertEqual(appels[1], "cargo")
        self.assertTrue(any("finis la fiche" in m for m in messages))
        self.assertEqual(depot_fiches.fiches("r4", "redigee"), [])              # plus dispo : abandonnée proprement


class TestDoubleDecision(unittest.TestCase):
    def test_yacine_decide_aussi_les_cartes_d_adnene(self):
        from test_pilote import ADNENE, YACINE, FauxTelegram
        from pilote.__main__ import Pilote
        base.ecrire("pause", "non")
        for nom, chat in (("yacine", YACINE), ("adnene", ADNENE)):
            with base.connexion() as c:
                c.execute("INSERT OR REPLACE INTO membres(nom,chat_id,branche_le) VALUES(?,?,?)", (nom, chat, time.time()))
        tg = FauxTelegram()
        p = Pilote(tg, en_fond=False)
        n = cartes.creer("fiche", "Cargo test double")
        p.envoyer_cartes()
        with base.connexion() as c:
            self.assertTrue(c.execute("SELECT 1 FROM cartes_copies WHERE carte=? AND chat_id=?", (n, YACINE)).fetchone())
        p.traiter({"callback_query": {"id": "1", "from": {"id": YACINE}, "data": "v:%d" % n}})
        self.assertEqual(cartes.lire(n)["statut"], "valide")
        p.traiter({"callback_query": {"id": "2", "from": {"id": ADNENE}, "data": "r:%d" % n}})
        self.assertEqual(cartes.lire(n)["statut"], "valide")      # le 1er clic a décidé


if __name__ == "__main__":
    unittest.main()
