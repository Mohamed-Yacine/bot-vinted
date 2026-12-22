"""Une correction ✏️ en cours : tout le message appartient à la carte, sauf « annule »."""
from . import Commande
from .. import cartes


class Correction(Commande):
    priorite = 30

    def reconnait(self, m):
        return (m.moi["correction"],) if m.moi and m.moi["correction"] else None

    def executer(self, m, numero):
        cartes.finir_correction(m.nom)
        if m.texte.casefold() == "annule":
            m.pilote._remettre(numero)
            return m.dire("Correction annulée, la carte n°%d est de nouveau en attente." % numero)
        m.dire("✏️ Bien noté, je prépare la nouvelle version…")
        return m.pilote._lancer(m.chat_id, m.pilote._corriger, numero, m.texte, m.nom, m.chat_id)
