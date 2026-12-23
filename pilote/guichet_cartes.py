"""Les cartes sur Telegram : leur texte, leurs boutons, leur envoi et leur mise à jour. Ce qu'une carte décide est dans cartes.py."""
import logging
from datetime import datetime

from . import alertes, base, cartes, config, envoi
from .telegram import ErreurTelegram

journal = logging.getLogger("pilote")


class GuichetCartes:
    def __init__(self, tg):
        self.tg = tg

    @staticmethod
    def _texte(carte):
        haut = "%s n°%d" % (config.TYPES[carte["type"]][0], carte["id"])
        if carte["parent"]:
            haut += " (corrige la n°%d)" % carte["parent"]
        bas = {"valide": "✅ Validé", "refuse": "❌ Refusé", "corrige": "✏️ Corrigé, voir la nouvelle carte",
               "en_correction": "✏️ Écris ta correction en une phrase (ou « annule »)"}.get(carte["statut"], "")
        if carte["decide_par"]:
            bas += " par %s à %s" % (config.MEMBRES[carte["decide_par"]]["prenom"],
                                     datetime.fromtimestamp(carte["decide_le"]).strftime("%H:%M"))
        return haut + "\n\n" + carte["texte"] + ("\n\n" + bas if bas else "")

    @staticmethod
    def _boutons(carte):
        if carte["statut"] not in ("a_envoyer", "en_attente"):
            return {"inline_keyboard": []}
        n = carte["id"]
        return {"inline_keyboard": [[{"text": "✅ Valider", "callback_data": "v:%d" % n},
                                     {"text": "✏️ Modifier", "callback_data": "m:%d" % n},
                                     {"text": "❌ Refuser", "callback_data": "r:%d" % n}]]}

    def rafraichir(self, numero):
        v = cartes.lire(numero)
        if not v["message_id"]:
            return
        with base.connexion() as c:
            copies = c.execute("SELECT * FROM cartes_copies WHERE carte=? AND message_id IS NOT NULL", (numero,)).fetchall()
        envois = [(v["chat_id"], v["message_id"], v["legende"], self._texte(v))]
        envois += [(k["chat_id"], k["message_id"], k["legende"], self._texte_double(v, v["pour"])) for k in copies]
        for chat_id, message_id, legende, texte in envois:
            methode, champ = ("editMessageCaption", "caption") if legende else ("editMessageText", "text")
            try:
                self.tg.appel(methode, chat_id=chat_id, message_id=message_id,
                              reply_markup=self._boutons(v), **{champ: texte})
            except ErreurTelegram as e:
                if "not modified" not in e.message:
                    journal.warning("carte %d non rafraîchie : %s", numero, e)

    def remettre(self, numero):
        cartes.changer(numero, "en_correction", "en_attente")
        self.rafraichir(numero)

    def envoyer(self):
        if base.en_pause():
            return
        for v in cartes.par_statut("a_envoyer"):
            qui = base.membre(v["pour"]) or base.membre(config.ADMIN)
            if not qui:
                return
            # Réservée avant l'envoi, pour qu'un clic très rapide soit bien pris en compte
            if not cartes.changer(v["id"], "a_envoyer", "en_attente", chat_id=qui["chat_id"]):
                continue
            try:
                m = envoi.envoyer(self.tg, qui["chat_id"], self._texte(v), "carte", photo=v["photo"], reply_markup=self._boutons(v))
            except ErreurTelegram as e:
                cartes.changer(v["id"], "en_attente", "erreur" if envoi.definitif(e) else "a_envoyer")
                journal.error("carte %d non envoyée : %s", v["id"], e)
                if envoi.definitif(e):
                    alertes.signaler("panne", "La carte n°%d n'a pas pu être envoyée : %s" % (v["id"], e.message),
                                     cle="carte:%d" % v["id"], immediat=True)
                    continue
                return
            with base.connexion() as c:
                c.execute("UPDATE cartes SET message_id=?,legende=? WHERE id=?", (m["message_id"], int(m["legende"]), v["id"]))
            if cartes.lire(v["id"])["statut"] != "en_attente":
                self.rafraichir(v["id"])
            self._copie_admin(v, qui)

    def _texte_double(self, v, qui):
        return "👥 Carte aussi envoyée à %s : le premier qui répond décide.\n\n%s" % (
            config.MEMBRES[qui]["prenom"], self._texte(v))

    def _copie_admin(self, v, qui):
        """Yacine reçoit AUSSI, avec les boutons, les cartes adressées à quelqu'un d'autre : le premier clic décide,
        puis la carte se met à jour chez les deux."""
        chef = base.membre(config.ADMIN)
        if not chef or qui["nom"] == config.ADMIN or not config.COPIE_ADMIN:
            return
        try:
            m = envoi.envoyer(self.tg, chef["chat_id"], self._texte_double(v, qui["nom"]), "carte", photo=v["photo"],
                        reply_markup=self._boutons(v))
        except ErreurTelegram as e:
            journal.warning("copie de la carte %d non envoyée : %s", v["id"], e)
            return
        with base.connexion() as c:
            c.execute("INSERT OR REPLACE INTO cartes_copies VALUES(?,?,?,?)",
                      (v["id"], chef["chat_id"], m["message_id"], int(m["legende"])))
