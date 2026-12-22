"""« compte ok » : Yacine a débloqué un compte Vinted (règle P6). Le bot relit la page avant de reprendre."""
from . import Commande
from .. import boutique, gardien, publication, publieur


def est_compte_ok(texte):
    return texte.casefold().split() == ["compte", "ok"]


def reprendre(pilote, chat_id, noms):
    for nom in noms:
        try:
            reprise = gardien.Gardien(nom).reprendre()
        except Exception as e:
            from ..__main__ import journal
            journal.warning("compte %s non relu : %s %s", nom, type(e).__name__, e)
            pilote.dire(chat_id, "⚠️ %s : je n'ai pas réussi à ouvrir la page (%s). Il reste arrêté, réessaie « compte ok »." % (
                nom, type(e).__name__))
            continue
        pilote.dire(chat_id, "✅ %s est débloqué, le bot reprend." % nom if reprise else
                    "❌ %s : je le vois encore bloqué. Il reste arrêté. Regarde l'écran, puis réécris « compte ok »." % nom)


class CompteOk(Commande):
    priorite = 21
    admin = True
    refus = "Seul Yacine peut débloquer un compte Vinted."

    def reconnait(self, m):
        return () if est_compte_ok(m.texte) else None

    def executer(self, m):
        arretes = [c["nom"] for c in boutique.comptes() if c["arrete"]]
        if not arretes:
            return m.dire("👍 Aucun compte Vinted n'est arrêté.")
        for compte in arretes:
            if publication.a_trancher(compte):
                return m.dire("✋ Avant ça : " + publieur._doute(publication.a_trancher(compte)[0]) + ".")
        m.dire("👀 Je relis la page Vinted…")
        m.pilote._lancer(m.chat_id, reprendre, m.pilote, m.chat_id, arretes)
