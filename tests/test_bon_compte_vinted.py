"""Règle MC3 (validée par Yacine, 22/12/2026) : avant de remplir une annonce, et encore juste avant l'envoi, le bot vérifie
que le compte Vinted connecté est bien celui du profil. Un autre compte, ou un pseudo illisible : arrêt, Yacine est prévenu."""
import unittest

import test_gardien_vinted
from test_gardien_vinted import C, Page
from pilote import boutique, comptes, gardien


class Connectee(Page):
    def __init__(self, pseudo=C, **plus):
        super().__init__(**plus)
        self.pseudo = pseudo

    def evaluate(self, js, *a):
        return self.pseudo if js == gardien.PSEUDO else super().evaluate(js, *a)


class TestMC3(test_gardien_vinted._Base):
    def refuse(self, mot):
        with self.assertRaises(gardien.CompteArrete):
            self.entrer()
        self.assertFalse(boutique.compte_autorise(C))
        self.assertIn(mot, self.alertes()[-1]["texte"])

    def test_le_bon_compte_passe(self):
        for pseudo in (C, "Vittoria_Nike"):
            self.page = Connectee(pseudo)
            self.assertIs(self.entrer(), self.page)

    def test_un_autre_compte_arrete_et_dit_lequel(self):
        self.page = Connectee("eden_paris")
        self.refuse("eden_paris")

    def test_pseudo_illisible_arrete(self):
        self.page = Connectee(None)
        self.refuse("pseudo")

    def test_change_en_cours_de_route(self):
        with self.assertRaises(gardien.CompteArrete):
            self.page = Connectee()
            garde = gardien.Gardien(C)
            with garde.page_de_vente() as page:
                page.pseudo = "autre"
                garde.controler(page)

    def test_compte_ok_ne_suffit_pas_si_c_est_toujours_le_mauvais(self):
        self.page = Connectee("autre")
        self.refuse("autre")
        self.assertFalse(gardien.Gardien(C).reprendre())
        self.assertFalse(boutique.compte_autorise(C))
        self.page = Connectee()
        self.assertTrue(gardien.Gardien(C).reprendre())

    def test_eden_pas_encore_connecte(self):
        """Son pseudo Vinted n'est pas encore connu : le bot n'accepte aucun compte à sa place."""
        self.assertEqual(comptes.de("eden").pseudo, "")
        self.page = Connectee("eden")
        with self.assertRaises(gardien.CompteArrete):
            with gardien.Gardien("eden").page_de_vente():
                pass


if __name__ == "__main__":
    unittest.main()
