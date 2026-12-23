"""Les règles rangées (DEV2), testées sans base, avec de fausses pièces : rythme, comptes, champs, réécriture."""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import test_pilote  # noqa: F401
from pilote import champs, comptes, config, limites_shein, redaction, rythme
from test_description_liste import FICHE


def h(jour, heure, minute=0):
    return datetime(2027, 3, jour, heure, minute, tzinfo=ZoneInfo(config.FUSEAU)).timestamp()


class Memoire:
    def __init__(self, *publications):
        self.faites, self.retenue = list(publications), 0.0

    def publications(self):
        return self.faites

    def prochaine(self):
        return self.retenue

    def retenir(self, quand):
        self.retenue = quand


class TestRythme(unittest.TestCase):
    def rythme(self, *publications):
        self.memoire = Memoire(*publications)
        return rythme.Rythme("c", self.memoire, lambda mini, maxi: mini)

    def test_la_rampe_compte_les_jours_vraiment_publies(self):
        r = self.rythme(h(10, 11), h(10, 15), h(12, 11))
        self.assertEqual([r.permises(h(j, 12)) for j in (9, 10, 11, 12, 13)], [1, 1, 2, 2, 3])

    def test_quota_du_jour(self):
        ok, quand, raison = self.rythme(h(10, 11)).permis(h(10, 15))
        self.assertFalse(ok)
        self.assertIn("maximum du jour", raison)
        self.assertEqual(datetime.fromtimestamp(quand, ZoneInfo(config.FUSEAU)).day, 11)

    def test_une_heure_pas_encore_passee_ne_compte_pas(self):
        self.assertEqual(self.rythme(h(10, 18)).publiees_aujourdhui(h(10, 15)), 0)

    def test_l_ecart_vient_du_hasard_donne(self):
        r = self.rythme()
        r.noter_passage(h(10, 11))
        self.assertEqual(self.memoire.retenue, h(10, 11) + config.PUBLICATION["ecart"][0])
        self.assertEqual(r.permis(h(10, 11, 30))[:2], (False, self.memoire.retenue))

    def test_attendre_n_avance_jamais_l_heure(self):
        r = self.rythme()
        r.attendre(5000.0), r.attendre(100.0)
        self.assertEqual(self.memoire.retenue, 5000.0)


class TestLimitesShein(unittest.TestCase):
    def test_une_visite_par_heure(self):
        t = h(10, 12)
        self.assertEqual(limites_shein.visite(t, 0, 0, t - config.SHEIN_ECART), limites_shein.OUI)
        self.assertEqual(limites_shein.visite(t, 0, 0, t - 60)[:2], (False, t - 60 + config.SHEIN_ECART))

    def test_trois_verifications_arretent_jusqu_au_matin(self):
        self.assertEqual(limites_shein.visite(h(10, 23), 3, 0, 0)[:2], (False, h(11, 9)))
        self.assertEqual(limites_shein.visite(h(11, 2), 0, 3, 0)[:2], (False, h(11, 9)))       # minuit n'efface rien
        self.assertEqual(limites_shein.visite(h(11, 9), 0, 3, 0), limites_shein.OUI)

    def test_maximum_par_jour_pour_les_recherches_seulement(self):
        t = h(10, 12)
        self.assertEqual(limites_shein.recherche(t, config.SHEIN_PAR_JOUR, 0, 0, 0)[:2], (False, h(11, 9)))
        self.assertEqual(limites_shein.recherche(t, config.SHEIN_PAR_JOUR - 1, 0, 0, 0), limites_shein.OUI)
        self.assertIn("vérifications", limites_shein.recherche(t, 99, 3, 0, 0)[2])


class TestLeReste(unittest.TestCase):
    def test_dernier_filet_de_la_redaction(self):
        """Un mot interdit arrivé après la relecture (par la liste à puces) devient quand même un doute."""
        f = redaction.verifier_tout({"description": "• Type : cargo neuf", "doutes": []})
        self.assertIn("neuf", f["doutes"][0])

    def test_les_mots_a_tour_de_role(self):
        c = comptes.de("eden")
        n = len(c.mots())
        self.assertEqual([c.mots_du_tour(t) for t in range(n + 1)], c.mots() + c.mots()[:1])
        self.assertNotEqual(c.cle_tour, comptes.de("vittoria_nike").cle_tour)

    def test_sans_plancher_connu_aucun_prix_n_est_accepte(self):
        fiche = {"id": "x", "compte": "vittoria_nike", "url": "", "matiere": ""}
        with self.assertRaises(champs.Refus):
            champs.Regles(fiche).verifier("prix", "500")
        self.assertEqual(champs.Regles(fiche, 2000).verifier("prix", "20"), "20,00")
        with self.assertRaises(champs.Refus):
            champs.Regles(fiche, 2000).verifier("prix", "19,99")

    def test_personne_pour_reecrire_devient_un_doute(self):
        """Le doute garde son texte d'avant ; la cause va au journal (DEV7)."""
        def en_panne(*_, **__):
            raise redaction.RedacteurIndisponible("TimeoutExpired")
        for demander, cause in ((None, "personne"), (en_panne, "TimeoutExpired")):
            with self.assertLogs("pilote", "WARNING") as journal:
                f = redaction.mettre_aux_regles({"titre": "Cargo neuf", "description": "x"}, demander)
            self.assertEqual(f["doutes"], ["phrase interdite restée dans le titre"])
            self.assertIn(cause, journal.output[0])

if __name__ == "__main__":
    unittest.main()
