"""Blocs A et B (22/12/2026) : une commande = un fichier, un réglage = un domaine.

Ce que ces tests protègent :
  A1. Le pilote ne connaît aucune commande par son nom : tout passe par le registre.
  A2. L'ordre de passage est une règle : mot-clé, puis réponses attendues, « publication off », correction ✏️, ordres, Claude.
  A3. Une commande ajoutée dans le dossier est trouvée toute seule, sans toucher au pilote ni à « aide ».
  A4. Une commande réservée répond son propre refus.
  B1. Tout réglage se lit dans config, et les fichiers de reglages/ ne lisent jamais config (pas de tour en rond).
"""
import ast
import unittest
from pathlib import Path
from unittest import mock

import test_pilote  # noqa: F401
from pilote import commandes, comptes, config
from pilote.commandes import Commande, Message, Registre, registre

DOSSIER = Path(commandes.__file__).parent


def message(texte, nom="yacine", moi=None):
    return Message(texte, nom, 1, moi, mock.Mock())


class TestA1Registre(unittest.TestCase):
    def test_le_pilote_ne_nomme_aucune_commande(self):
        """Dans __main__.py, aucun mot de commande n'est écrit en toutes lettres...

        ...sauf « pause » et « reprends » : ce sont les deux mots que Claude renvoie quand il classe un message,
        et le pilote les repasse au registre pour avoir le texte (voir _claude). Les docstrings ne comptent pas.
        """
        fichier = Path(commandes.__file__).parent.parent / "__main__.py"
        arbre = ast.parse(fichier.read_text())
        # « carte["statut"] » est une colonne de la base, pas la commande : les clés entre crochets ne comptent pas.
        clefs = {id(n.slice) for n in ast.walk(arbre) if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant)}
        docs = {id(n.body[0].value) for n in ast.walk(arbre)
                if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        mots = set(registre().liste_aide(False)) | set(registre().liste_aide(True))
        ecrits = {n.value for n in ast.walk(arbre)
                  if isinstance(n, ast.Constant) and n.value in mots and id(n) not in docs | clefs}
        self.assertEqual(ecrits, {"pause", "reprends"})

    def test_chaque_fichier_apporte_sa_commande(self):
        fichiers = {f.stem for f in DOSSIER.glob("*.py") if f.stem != "__init__"}
        trouves = {type(c).__module__.rsplit(".", 1)[1] for c in registre().commandes}
        self.assertEqual(fichiers, trouves)

    def test_pas_deux_mots_identiques(self):
        mots = [c.nom for c in registre().commandes if c.nom]
        self.assertEqual(len(mots), len(set(mots)))

    def test_aide_liste_tout_le_monde(self):
        pour_adnene = registre().par_mot("aide").texte(message("aide", "adnene"))
        for mot, explication in registre().liste_aide(False).items():
            self.assertIn("• %s : %s" % (mot, explication), pour_adnene)
        self.assertNotIn("invite", pour_adnene)                           # réservée : pas pour Adnene
        self.assertIn("invite", registre().par_mot("aide").texte(message("aide", "yacine")))


class TestA2Ordre(unittest.TestCase):
    def reconnue(self, texte, moi=None):
        m = message(texte, moi=moi)
        return next((type(c).__name__ for c in registre().commandes if c.reconnait(m) is not None), None)

    def test_ordre_des_messages(self):
        for texte, attendu in (("stock", "StockListe"), ("stock 1475 3", "StockFixer"), ("prix", "PrixGrille"),
                               ("prix cargo 29,90", "PrixOrdre"), ("publication", "PublicationEtat"),
                               ("publication off", "PublicationInterrupteur"), ("annonce 1475", "AnnonceCarte"),
                               ("en ligne 1475", "EnLigne"), ("compte ok", "CompteOk"), ("cherche cargo", "Cherche"),
                               ("bonjour, ça va ?", "Discussion")):
            self.assertEqual(self.reconnue(texte), attendu, texte)

    def test_couper_la_publication_passe_avant_une_correction(self):
        en_cours = {"correction": 7}
        self.assertEqual(self.reconnue("publication off", en_cours), "PublicationInterrupteur")
        self.assertEqual(self.reconnue("mets le prix à 35", en_cours), "Correction")
        self.assertEqual(self.reconnue("stock 1475 3", en_cours), "Correction")

    def test_claude_est_toujours_le_dernier(self):
        self.assertEqual(type(registre().commandes[-1]).__name__, "Discussion")


class TestA3Ajout(unittest.TestCase):
    """Une commande nouvelle n'oblige à toucher ni le pilote, ni « aide », ni aiguillage."""

    def test_une_commande_inventee_est_prise_en_compte(self):
        class Meteo(Commande):
            nom, aide, priorite = "meteo", "le temps qu'il fait", 10

            def texte(self, m):
                return "☀️"
        r = Registre(list(registre().commandes) + [Meteo()])
        self.assertIn("meteo", r.liste_aide(False))
        m = message("meteo")
        r.traiter(m)
        m.pilote.dire.assert_called_once_with(m.chat_id, "☀️")


class TestA4Reserve(unittest.TestCase):
    def test_chaque_commande_reservee_a_son_refus(self):
        dits = []
        for c in [c for c in registre().commandes if c.admin]:
            m = message("x", nom="adnene")
            m.pilote.dire = lambda chat_id, texte, **k: dits.append(texte)
            with mock.patch.object(type(c), "reconnait", lambda s, m: ()):
                Registre([c]).traiter(m)
            self.assertIn("Yacine", dits[-1])
        self.assertGreaterEqual(len(dits), 3)
        self.assertEqual(len(set(dits)), len(dits), "deux commandes réservées disent exactement la même chose")


class TestB1Reglages(unittest.TestCase):
    DOSSIER = Path(config.__file__).parent / "reglages"

    def test_tous_les_reglages_arrivent_dans_config(self):
        for f in self.DOSSIER.glob("*.py"):
            for n in ast.parse(f.read_text()).body:
                for cible in getattr(n, "targets", []):
                    if isinstance(cible, ast.Name) and cible.id.isupper():
                        self.assertTrue(hasattr(config, cible.id), "%s manque dans config" % cible.id)

    def test_un_reglage_ne_lit_jamais_config(self):
        for f in self.DOSSIER.glob("*.py"):
            for ligne in f.read_text().splitlines():
                self.assertNotIn("import config", ligne, "%s lit config : c'est l'inverse" % f.name)

    def test_remplacer_une_valeur_dans_un_test_marche_toujours(self):
        with mock.patch.object(config, "STUDIO_PAR_JOUR", 3):
            from pilote import chaine
            self.assertEqual(chaine.config.STUDIO_PAR_JOUR, 3)



class TestC1Comptes(unittest.TestCase):
    """Bloc C : un compte Vinted = un fichier dans pilote/comptes/."""

    def test_chaque_fichier_porte_le_nom_de_son_compte(self):
        fichiers = {f.stem for f in Path(comptes.__file__).parent.glob("*.py") if f.stem != "__init__"}
        self.assertEqual(fichiers, set(comptes.COMPTES))
        self.assertEqual(fichiers, set(config.TAILLE_COMPTE))


class TestUneSeuleSortie(unittest.TestCase):
    """La règle « un seul endroit envoie sur Telegram » vaut aussi dans les sous-dossiers."""

    def test_aucun_envoi_direct(self):
        for f in Path(config.__file__).parent.glob("*/*.py"):
            self.assertNotRegex(f.read_text(), "sendMessage|sendPhoto", f.name)


if __name__ == "__main__":
    unittest.main()
