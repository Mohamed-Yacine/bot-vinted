"""Le compte Eden, étape 1 (règles validées par Yacine le 22/12/2026) : des réglages séparés par compte.

  ED1. Chaque compte a ses mots-clés, son style et sa taille. Rien ne change pour Vittoria.
  ED2. Eden ne prend que de l'homme, en 48 (M). Taille absente = article sauté.
  ED3. Eden accepte coupe-vent, sweats, doudounes, bombers et pantalons larges PAVTROS ; il refuse les coupes slim.
       Tant que le studio ne sait pas faire les hauts, seuls les pantalons sont cherchés.
  ED4. « cherche eden » lance ses mots ; un lien suivi de « eden » va chez lui. Sans « eden » : Vittoria.
  ED5. 20 recherches Shein par jour, partagées entre les comptes.
  ED6. Tant qu'il manque quelque chose à un compte (modèle, rédaction…), ses recherches ne partent pas : le bot dit quoi.
"""
import dataclasses
import time
import unittest
from unittest import mock

import test_pilote  # noqa: F401
from pilote import aiguillage, base, chaine, comptes, config, publication, shein, style, visites_shein
from pilote.__main__ import Pilote

LIEN = "https://fr.shein.com/PAVTROS-Men-s-Loose-Black-Corduroy-Wide-Leg-Pants-p-563084742.html"
VELOURS = ("PAVTROS Style de rue jeune pour hommes, article multifonctionnel INS : pantalon large en velours côtelé noir "
           "de couleur unie, meilleur choix pour les cadeaux de vacances, gothique")
CARGO = "Pantalon cargo parachute large femme"


class TestED1Separes(unittest.TestCase):
    def test_chacun_ses_reglages(self):
        v, e = comptes.de("vittoria_nike"), comptes.de("eden")
        self.assertIsInstance(v.style, style.Style)
        self.assertIsInstance(e.style, style.StyleEden)
        self.assertEqual((v.taille, e.taille), ("M", "M"))
        self.assertFalse(set(v.mots()) & set(e.mots()))

    def test_les_niches_ne_se_melangent_pas(self):
        self.assertTrue(comptes.de("vittoria_nike").style.verdict(CARGO)[0])
        self.assertFalse(comptes.de("eden").style.verdict(CARGO)[0])
        self.assertTrue(comptes.de("eden").style.verdict(VELOURS, LIEN)[0])
        self.assertFalse(comptes.de("vittoria_nike").style.verdict(VELOURS, LIEN)[0])

    def test_chacun_son_tour(self):
        base.ecrire(comptes.CLE_TOUR, "")
        self.assertEqual(chaine.mots_suivants("eden"), comptes.de("eden").mots()[0])
        self.assertEqual(chaine.mots_suivants("eden"), comptes.de("eden").mots()[1])
        self.assertEqual(chaine.mots_suivants("vittoria_nike"), config.MOTS_RECHERCHE[0])

    def test_la_recherche_prend_le_style_du_compte(self):
        liens = [LIEN, "https://fr.shein.com/b-p-90002.html"]
        titres = {liens[0]: VELOURS, liens[1]: CARGO}

        def lu(p, lien, taille):
            return {"produit": shein.LIEN_PRODUIT.search(lien).group(1), "titre_page": titres[lien], "dispo": True,
                    "photos": ["%s.jpg" % lien], "prix": 2599, "url": lien, "bouton_taille": "48 (M)",
                    "en_europe": (True, "")}
        with mock.patch.object(shein, "liens_resultats", side_effect=[(liens, 0), ([], 0)]), \
             mock.patch.object(shein, "controler_connexion"), mock.patch.object(shein, "lire_article", side_effect=lu):
            gardes = shein.chercher("PAVTROS", "eden", page=object())
        self.assertEqual([a["produit"] for a in gardes], ["563084742"])


class TestED2HommeEn48(unittest.TestCase):
    def test_femme_et_enfant_refuses(self):
        v = comptes.de("eden").style.verdict
        for t in ("PAVTROS pantalon large femme", "Bomber oversize femme", "Bomber oversize garçon"):
            self.assertFalse(v(t)[0], t)
        self.assertTrue(v("PAVTROS pantalon large unisexe pour couples")[0])
        self.assertFalse(v("Coupe-vent vintage ample")[0])            # ni homme ni unisexe : pas de doute permis

    def test_bouton_48(self):
        e, v = comptes.de("eden"), comptes.de("vittoria_nike")
        self.assertTrue(e.bonne_taille("48 (M)"))
        self.assertTrue(e.bonne_taille("M"))
        self.assertFalse(e.bonne_taille("38 (M)"))                    # du M femme
        self.assertTrue(v.bonne_taille("38 (M)"))

    def test_m_femme_saute_meme_avec_un_lien(self):
        a = {"produit": "90003", "titre_page": VELOURS, "dispo": True, "photos": ["x"], "prix": 1, "url": LIEN,
             "bouton_taille": "38 (M)"}
        with mock.patch.object(shein, "lire_article", return_value=a):
            self.assertEqual(shein.chercher("https://fr.shein.com/a-p-90003.html", "eden", page=object()), [])


class TestED3Niche(unittest.TestCase):
    def test_hauts_reconnus(self):
        s = style.StyleEden(types=("bas", "haut"))
        for t in ("Coupe-vent vintage homme", "Sweat à capuche heavyweight homme", "Sweatshirt boxy pour hommes",
                  "Doudoune courte homme style coréen", "Bomber oversize homme", "Veste bomber large pour hommes"):
            self.assertEqual(s.verdict(t), (True, ""), t)

    def test_hauts_en_attente_du_studio(self):
        ok, raison = comptes.de("eden").style.verdict("Bomber oversize homme")
        self.assertFalse(ok)
        self.assertIn("studio", raison)
        self.assertTrue(all("pavtros" in m.lower() for m in comptes.de("eden").mots()))

    def test_les_mots_de_yacine_sont_prets(self):
        tous = " ".join(m for m, _ in config.MOTS_EDEN).lower()
        for mot in ("coupe-vent vintage", "heavyweight", "boxy", "bomber oversize", "doudoune", "pavtros"):
            self.assertIn(mot, tous)

    def test_refuses(self):
        s = style.StyleEden(types=("bas", "haut"))
        for t, mot in (("Pantalon PAVTROS slim large homme", "étroite"), ("Bomber slim homme", "étroite"),
                       ("Pantalon large homme", "PAVTROS"), ("Pantalon PAVTROS homme", "large"),
                       ("Short PAVTROS large homme", "niche"), ("Ensemble sweat et pantalon large PAVTROS homme", "ensemble"),
                       ("T-shirt boxy homme", "niche"), ("Chemise oversize homme", "niche")):
            ok, raison = s.verdict(t)
            self.assertFalse(ok, t)
            self.assertIn(mot, raison, t)

    def test_sweat_pants_est_un_pantalon(self):
        lien = "https://fr.shein.com/PAVTROS-Men-s-Loose-Sweat-Pants-p-1.html"
        self.assertEqual(style.StyleEden().verdict("PAVTROS jogging large", lien), (True, ""))


class TestED4Ordres(unittest.TestCase):
    C = {"vittoria_nike": "M", "eden": "M"}

    def test_ordres(self):
        for texte, attendu in (("cherche", ("", "vittoria_nike")), ("cherche eden", ("", "eden")),
                               ("Cherche Eden", ("", "eden")), ("cherche pantalon cargo", ("pantalon cargo", "vittoria_nike")),
                               ("cherche PAVTROS velours eden", ("PAVTROS velours", "eden")),
                               (LIEN, (LIEN, "vittoria_nike")), (LIEN + " eden", (LIEN, "eden")),
                               (LIEN + "?a=1\nEden", (LIEN + "?a=1", "eden")), ("cherche %s eden" % LIEN, (LIEN, "eden")),
                               ("eden", None), (LIEN + " bonjour", None)):
            self.assertEqual(aiguillage.ordre_cherche(texte, self.C), attendu, texte)

    def test_les_vrais_comptes(self):
        self.assertEqual(aiguillage.ordre_cherche("cherche", config.TAILLE_COMPTE), ("", "vittoria_nike"))
        self.assertEqual(aiguillage.ordre_cherche("cherche eden", config.TAILLE_COMPTE), ("", "eden"))


class TestED5Limite(unittest.TestCase):
    def test_vingt_par_jour_pour_tous(self):
        self.assertEqual(config.SHEIN_PAR_JOUR, 20)
        t = time.time() + 40 * 86400
        with mock.patch.object(config, "SHEIN_ECART", 0):
            for _ in range(19):
                visites_shein.noter_recherche(t)
            self.assertTrue(visites_shein.feu_vert(t)[0])
            visites_shein.noter_recherche(t)
            ok, _, raison = visites_shein.feu_vert(t)
        self.assertFalse(ok)
        self.assertIn("20 recherches", raison)


class TestED6PasEncorePret(unittest.TestCase):
    def lancer(self, compte):
        dits = []
        p = Pilote.__new__(Pilote)
        p.tg = None
        with mock.patch("pilote.__main__.envoyer", side_effect=lambda tg, chat, texte, *a, **k: dits.append(texte)), \
             mock.patch.object(chaine, "chercher") as lance:
            p._chercher(1, "PAVTROS", compte)
        return lance.called, " ".join(dits)

    def test_eden_attend(self):
        pas_pret = dataclasses.replace(comptes.de("eden"), manque="sa modèle", recherche_ouverte=False)
        with mock.patch.object(comptes, "de", return_value=pas_pret):
            lance, dit = self.lancer("eden")
        self.assertFalse(lance)
        self.assertIn("sa modèle", dit)

    def test_eden_cherche_avant_de_publier(self):
        """Depuis l'étape 4 : ses fiches se fabriquent ; la publication, elle, attend la connexion à Vinted."""
        self.assertTrue(self.lancer("eden")[0])
        with mock.patch.object(publication, "ouverte", return_value=True):
            d = publication.depart("eden")
        self.assertIsNone(d.fiche)
        self.assertIn("connecter le compte à Vinted", d.raison)

    def test_vittoria_cherche(self):
        self.assertTrue(self.lancer("vittoria_nike")[0])


if __name__ == "__main__":
    unittest.main()
