"""Tout le reste : c'est Claude qui répond. Toujours en dernier."""
from . import Commande


class Discussion(Commande):
    priorite = 99

    def reconnait(self, m):
        return ()

    def executer(self, m):
        return m.pilote._lancer(m.chat_id, m.pilote._claude, m.nom, m.chat_id, m.texte)
