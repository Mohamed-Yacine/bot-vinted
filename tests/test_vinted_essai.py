"""L'essai sans publier (règle 7) : ce qu'on peut vérifier sans ouvrir Vinted."""
import inspect
import time
import unittest

import test_pilote  # noqa: F401
from pilote import annonce, base, vinted

FICHE = {"id": "x1", "titre": "Pantalon cargo parachute vert kaki M / 38", "taille": "M / 38", "couleur": "vert kaki",
         "matiere": "100 % polyester", "description": "Pantalon cargo parachute, en très bon état.", "dossier": "/tmp/x"}


class TestJamaisDEnvoi(unittest.TestCase):
    def test_les_boutons_d_envoi_ne_sont_cites_que_dans_le_verrou(self):
        source = inspect.getsource(vinted)
        for bouton in ("upload-form-save-button", "upload-form-save-draft-button"):
            self.assertEqual(source.count(bouton), 1, bouton)           # une seule fois : dans BOUTONS_INTERDITS
        self.assertIn(bouton, vinted.BOUTONS_INTERDITS)
        self.assertNotIn("Mettre en ligne\"", source.replace("« Mettre en ligne »", ""))

    def test_pas_de_profil_shein(self):
        with self.assertRaises(vinted.Abandon):
            vinted.profil_du_compte("shein")


class TestEcarts(unittest.TestCase):
    def setUp(self):
        self.a = annonce.depuis_fiche(FICHE, 3090, ["/p/face.png"])
        self.lu = {"titre": self.a.titre, "description": self.a.description, "prix": "30.90",
                   "categorie": "Pantalons à jambes larges", "marque": "Sans marque", "taille": "M",
                   "etat": "Très bon état", "couleur": "Kaki", "materiau": None, "colis_petit": True,      # AC1 : case vide pour le polyester
                   # Modifié le 21/12/2026 (audit) : le nombre de photos est maintenant comparé aussi.
                   "photos": 1}

    def test_tout_a_pris(self):
        self.assertEqual(vinted.ecarts(self.a, self.lu), [])

    def test_un_champ_qui_ne_prend_pas(self):
        for champ, mauvais in (("marque", "Sélectionne une marque"), ("prix", "0,00 €"), ("etat", "Sélectionne un état"),
                               ("titre", ""), ("colis_petit", False)):
            lu = dict(self.lu, **{champ: mauvais})
            self.assertTrue(vinted.ecarts(self.a, lu), champ)


class TestFiche(unittest.TestCase):
    def test_trouver_par_mots(self):
        ident = "vf%d" % time.time_ns()
        with base.connexion() as c:
            c.execute("INSERT INTO fiches(id,compte,titre,statut,cree_le) VALUES(?,?,?,?,?)",
                      (ident, "essai_c", "Pantalon cargo jogger jean noir taille haute M / 38", "prete", time.time()))
        self.assertEqual(vinted.trouver_fiche("essai_c", "jogger jean noir")["id"], ident)
        with self.assertRaises(vinted.Abandon):
            vinted.trouver_fiche("essai_c", "robe velours")

    def test_essai_arrete_avant_le_formulaire_si_probleme(self):
        ident = "vg%d" % time.time_ns()
        with base.connexion() as c:
            c.execute("INSERT INTO fiches(id,compte,titre,description,couleur,statut,dossier,cree_le) "
                      "VALUES(?,?,?,?,?,?,?,?)", (ident, "essai_d", "Cargo arc-en-ciel large", "Cargo large.",
                                                  "arc-en-ciel", "prete", "/nulle/part", time.time()))
        messages = []
        r = vinted.essai("essai_d", ident, envoyer=lambda t, photo=None: messages.append(t))
        self.assertFalse(r["ok"])
        self.assertIn("ARRÊTÉ", messages[0])
        self.assertIn("aucune photo", messages[0])


if __name__ == "__main__":
    unittest.main()
