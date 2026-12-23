"""Règles MC2 et MC4 (validées par Yacine, 22/12/2026).

  MC2. Un nom de compte inconnu ou mal écrit : le bot refuse et le dit. Il ne prend JAMAIS Vittoria à la place.
  MC4. Chaque compte utilise SES photos modèles et SON profil AdsPower.
"""
import contextlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("PILOTE_DATA", tempfile.mkdtemp())
import test_pilote  # noqa: E402
from test_pilote import YACINE  # noqa: E402
from pilote import adspower, aiguillage, chaine, comptes, config, depot_fiches, publication, seance_photo, vinted, visites_shein  # noqa: E402

LIEN = "https://fr.shein.com/x-p-563084742.html"


class TestMC2NomMalEcrit(unittest.TestCase):
    setUp = test_pilote.Test.setUp
    ecrit = test_pilote.Test.ecrit

    def test_reconnu(self):
        for texte, voulu in (("cherche pantalon large edden", "eden"), ("cherche edne", "eden"), ("cherche cargo Edem", "eden"),
                             ("cherche cargo eden.", "eden"), ("cherche cargo vittoria", "vittoria_nike"),
                             ("cherche cargo vitoria_nike", "vittoria_nike"), (LIEN + " edden", "eden")):
            self.assertEqual(aiguillage.compte_mal_ecrit(texte, config.TAILLE_COMPTE), voulu, texte)

    def test_les_bons_noms_et_les_vrais_mots_passent(self):
        mots = config.MOTS_RECHERCHE + [m[0] for m in config.MOTS_EDEN]
        phrases = ["cherche", "cherche eden", "cherche EDEN", LIEN, LIEN + " eden", "cherche pantalon denim", "cherche cargo green",
                   "cherche cargo wide", "cherche " + LIEN, "tu peux voir pour edden ?"] + ["cherche " + m for m in mots]
        for texte in phrases:
            self.assertIsNone(aiguillage.compte_mal_ecrit(texte, config.TAILLE_COMPTE), texte)

    def test_aucune_recherche_ne_part_et_yacine_sait_pourquoi(self):
        with mock.patch.object(chaine, "chercher") as c:
            self.ecrit(YACINE, "cherche pantalon large edden")
            self.ecrit(YACINE, LIEN + " edden")
            c.assert_not_called()
        self.assertIn("eden", self.tg.textes(YACINE)[-1])
        self.assertIn("❌", self.tg.textes(YACINE)[-1])

    def test_un_compte_inconnu_n_a_le_droit_de_rien(self):
        self.assertTrue(comptes.de("inconnu").manque)
        self.assertFalse(comptes.de("vittoria_nike").manque)
        dit = []
        with mock.patch.object(visites_shein, "noter_recherche") as n:
            chaine.chercher("pantalon", "inconnu", lambda t, photo=None: dit.append(t))
            n.assert_not_called()
        self.assertIn("inconnu", dit[0])
        with mock.patch.object(publication, "ouverte", return_value=True):
            self.assertIsNone(publication.depart("inconnu").fiche)
            self.assertIn("inconnu", publication.depart("inconnu").raison)


class TestMC4PhotosModeles(unittest.TestCase):
    """Le studio reçoit le dossier de références du compte de la fiche, et celui-là seulement."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.object(config, "DATA", Path(d.name))
        p.start()
        self.addCleanup(p.stop)
        self.studio = mock.Mock(Ecarte=type("Ecarte", (Exception,), {}))
        self.studio.fabriquer.side_effect = self.studio.Ecarte("stop")

    def references(self, i):
        return self.studio.fabriquer.call_args_list[i][0]

    def test_seance_complete(self):
        for compte in config.TAILLE_COMPTE:
            f = dict(id="1", compte=compte, url="u", titre="t", type="bas", taille="M", couleur="noir", matiere="", description="d",
                     mesures="", doutes=[])
            with mock.patch.object(seance_photo, "lire_photos", return_value=[{"angle": "face", "fichier": "x", "coloris_vendu": True}]):
                seance_photo.photos_et_validation(f, compte, self.studio)
            nom, dossier, refs = self.studio.fabriquer.call_args[0][:3]
            self.assertEqual(nom, compte)
            self.assertEqual(refs, config.DATA / "comptes" / compte / "references")
            self.assertEqual(dossier, config.DATA / "comptes" / compte / "articles" / "1")

    def test_photo_refaite(self):
        for compte in config.TAILLE_COMPTE:
            depot_fiches.enregistrer(dict(id="1", compte=compte, titre="t", description="d", taille="M", couleur="noir", matiere="",
                                    statut="prete"))
            (depot_fiches.dossier_article(compte, "1") / "article.json").write_text(json.dumps({}))
            seance_photo.refaire_photo(compte, "1", lambda *a, **k: None, self.studio)
            self.assertEqual(self.studio.fabriquer.call_args[0][2], config.DATA / "comptes" / compte / "references")


class TestMC4ProfilAdsPower(unittest.TestCase):
    PROFILS = [{"name": "Eden", "user_id": "u-eden"}, {"name": "Vittoria_nike", "user_id": "u-vittoria"},
               {"name": "Shein", "user_id": config.PROFIL_SHEIN}]

    def ouvert(self, compte):
        faux = types.ModuleType("playwright.sync_api")
        faux.sync_playwright = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"playwright": types.ModuleType("playwright"), "playwright.sync_api": faux}), \
                mock.patch.object(adspower, "profils", return_value=self.PROFILS), \
                mock.patch.object(adspower, "ouvrir", return_value="ws") as o, contextlib.suppress(vinted.Abandon):
            with vinted.onglet(compte):
                pass
        return [c[0][0] for c in o.call_args_list]

    def test_chacun_son_profil(self):
        self.assertEqual(self.ouvert("eden"), ["u-eden"])
        self.assertEqual(self.ouvert("vittoria_nike"), ["u-vittoria"])

    def test_jamais_un_autre(self):
        self.assertEqual(self.ouvert("inconnu"), [])
        self.assertEqual(self.ouvert("shein"), [])


if __name__ == "__main__":
    unittest.main()
