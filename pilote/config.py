"""Tous les réglages du bot, rassemblés ici depuis pilote/reglages/ (un fichier par domaine, bloc B du 22/12/2026).

ON LIT TOUJOURS `config.X`, dans le code comme dans les tests : c'est le seul endroit regardé, et un test peut y
remplacer une valeur à la volée. Les fichiers de `reglages/` servent à RANGER les valeurs, jamais à les lire.
Ajouter ou changer un réglage = une ligne dans le fichier de son domaine ; ce fichier-ci ne bouge plus.
"""
from .reglages.serveur import *        # noqa: F401,F403  dossiers, secrets, fuseau, écran du serveur
from .reglages.equipe import *         # noqa: F401,F403  qui fait quoi, qui décide de quelle carte
from .reglages.alertes import *        # noqa: F401,F403  les alertes qui sonnent
from .reglages.prix import *           # noqa: F401,F403  grille, plancher, baisses, offres
from .reglages.annonce import *        # noqa: F401,F403  état et marque écrits dans l'annonce
from .reglages.shein import *          # noqa: F401,F403  profil, rythme, garde-fous
from .reglages.studio import *         # noqa: F401,F403  séances photo
from .reglages.comptes import *        # noqa: F401,F403  comptes Vinted et mots de recherche
from .reglages.publication import *    # noqa: F401,F403  rampe et horaires
