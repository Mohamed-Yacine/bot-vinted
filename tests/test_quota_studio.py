"""Règles R2, R3 et M1 (validées par Yacine le 21/12/2026).

  R2. La rampe ne limite plus que la publication sur Vinted : chaque article trouvé reçoit ses photos,
      même le premier jour d'un compte (rampe à 0).
  R3. Garde-fou quota Codex : au plus config.STUDIO_PAR_JOUR (15) séances photo par jour, tous comptes confondus.
  M1. Une fiche qui ne peut pas avoir ses photos (quota atteint) n'est plus envoyée en entier sur Telegram :
      une seule ligne « 🗂️ N article(s) mis de côté pour demain ».
"""
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401  (prépare une base de test)
from pilote import base, boutique, carte_fiche, chaine, config, depot_fiches, seance_photo, visites_shein


def article(n):
    return {"produit": "q%d_%d" % (n, time.time_ns()), "url": "https://fr.shein.com/x-p-%d.html" % n}


class _Chaine(unittest.TestCase):
    def setUp(self):
        base.ecrire("studio_" + boutique.jour(time.time(), "%Y-%m-%d"),
                    '{"articles": 0, "photos": 0, "cout": 0}')                   # aucune séance aujourd'hui
        self.messages, self.seances = [], []

    def repondre(self, texte, photo=None):
        self.messages.append(texte)

    def faux_photos(self, f, compte):
        self.seances.append(f["id"])
        boutique.noter_studio(3, 0)
        return dict(f, statut="prete"), "texte", None

    def lancer(self, n_articles, compte="q_neuf"):
        articles = [article(i) for i in range(n_articles)]
        with mock.patch.dict(config.DEBUT_COMPTES, {compte: time.strftime("%Y-%m-%d")}), \
             mock.patch.dict(config.TAILLE_COMPTE, {compte: "M"}), \
             mock.patch.object(visites_shein, "feu_vert", return_value=(True, None, "")), \
             mock.patch.object(visites_shein, "noter_recherche"), \
             mock.patch.object(chaine, "_lire_shein", return_value=articles), \
             mock.patch.object(chaine, "preparer", side_effect=lambda a, c: {"id": a["produit"], "compte": c,
                                                                              "titre": "Cargo", "url": a["url"]}), \
             mock.patch.object(depot_fiches, "enregistrer"), \
             mock.patch.object(seance_photo, "photos_et_validation", side_effect=self.faux_photos), \
             mock.patch.object(carte_fiche, "texte_fiche", return_value="FICHE ENTIÈRE"):
            chaine.chercher("cargo", compte, self.repondre)


class TestR2RampeNeLimitePlusLesPhotos(_Chaine):
    def test_jour_1_photos_faites(self):
        self.assertEqual(chaine.permises("q_neuf"), 1)          # rampe à 1 le jour 1 (0 avant le 22/12/2026)…
        self.lancer(3)
        self.assertEqual(len(self.seances), 3)                  # … et pourtant les 3 articles ont leurs photos


class TestR3Quota(_Chaine):
    def test_valeur(self):
        self.assertEqual(config.STUDIO_PAR_JOUR, 15)

    def test_restantes(self):
        self.assertEqual(chaine.seances_restantes(), 15)
        boutique.noter_studio(3, 0)
        self.assertEqual(chaine.seances_restantes(), 14)

    def test_quota_atteint_m1(self):
        for _ in range(14):
            boutique.noter_studio(3, 0)                         # 14 séances déjà faites : il en reste 1
        self.lancer(3)
        self.assertEqual(len(self.seances), 1)
        self.assertFalse(any("FICHE ENTIÈRE" in m for m in self.messages))      # M1 : pas la fiche entière
        lignes = [m for m in self.messages if m.startswith("🗂️")]
        self.assertEqual(len(lignes), 1)
        self.assertIn("2 article(s) mis de côté", lignes[0])


if __name__ == "__main__":
    unittest.main()
