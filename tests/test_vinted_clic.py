"""Clics dans les menus Vinted (22/12/2026 : « Noir » demandé, « Beige » choisi, le menu s'ouvrait sous l'écran).

  - Le champ est remonté en haut de l'écran avant d'ouvrir son menu.
  - On ne clique que si le mot est VRAIMENT sous la souris, et si la page a fini de bouger.
"""
import unittest
from unittest import mock

import test_pilote  # noqa: F401
from pilote import vinted


class Souris:
    def __init__(self):
        self.clics = []

    def click(self, x, y):
        self.clics.append((x, y))


class Page:
    def __init__(self, centres):
        self.centres, self.mouse, self.dernier = list(centres), Souris(), None

    def evaluate(self, js, arg=None):
        if js == vinted.CENTRE_TEXTE:
            self.dernier = self.centres.pop(0) if self.centres else self.dernier
            return self.dernier


def choisir(*centres):
    p = Page(centres)
    return vinted.Formulaire(p, dormir=lambda s: None)._choisir("Noir", 0), p.mouse.clics


class TestClic(unittest.TestCase):
    def test_visible_et_immobile(self):
        c = {"x": 10, "y": 20, "dessous": True}
        self.assertEqual(choisir(c), (True, [(10, 20)]))

    def test_hors_de_l_ecran_ou_cache_jamais_clique(self):
        self.assertEqual(choisir({"x": 10, "y": 900, "dessous": False}), (False, []))

    def test_attend_que_la_page_s_arrete(self):
        a, b = {"x": 10, "y": 500, "dessous": True}, {"x": 10, "y": 300, "dessous": True}
        self.assertEqual(choisir(a, b, b), (True, [(10, 300)]))

    def test_introuvable(self):
        self.assertEqual(choisir(None), (False, []))


class TestCouleurProposeeParVinted(unittest.TestCase):
    """Vinted coche tout seul une couleur d'après la photo (vu le 22/12/2026) : on ne garde que la nôtre."""

    def cocher(self, deja, nom="Noir", introuvable=()):
        coches = list(deja)
        fo = vinted.Formulaire(mock.Mock(), dormir=lambda s: None)
        fo._ouvrir = lambda t: 0
        fo.relire = lambda: {"couleur": ", ".join(coches) or "Sélectionne 2 couleurs maximum"}

        def choisir(texte, apres):
            if texte in introuvable:
                return False
            coches.remove(texte) if texte in coches else coches.append(texte)
            return True
        fo._choisir = choisir
        return fo.cocher("color-select-dropdown-input", "couleur", nom), coches

    def test_cas(self):
        for deja in ([], ["Beige"], ["Noir"], ["Beige", "Noir"], ["Beige", "Vert foncé"]):
            self.assertEqual(self.cocher(deja), ((True, ""), ["Noir"]), deja)

    def test_introuvable(self):
        self.assertFalse(self.cocher([], introuvable=["Noir"])[0][0])
        self.assertFalse(self.cocher(["Beige"], introuvable=["Beige"])[0][0])


if __name__ == "__main__":
    unittest.main()
