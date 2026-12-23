"""Le pilote Telegram, lancé en permanence sur le serveur : python -m pilote"""
import logging
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from logging.handlers import RotatingFileHandler

from . import aiguillage, alertes, base, boutique, carte_envoi, cartes, chaine, claude, comptes, config, correcteur, courrier, decor, detourage, \
    gardien, guichet_cartes, ordres, photo_produit, publication, publieur, recalage, surveillance, verifications
from .envoi import envoyer
from .telegram import ErreurTelegram, Telegram

journal = logging.getLogger("pilote")


class Pilote:
    def __init__(self, tg, cerveau=claude, en_fond=True, reparateur=correcteur.corriger):
        self.tg, self.cerveau, self.en_fond, self.reparateur = tg, cerveau, en_fond, reparateur
        self._files = {}
        self._publie, self._publier_apres = False, 0
        self.guichet = guichet_cartes.GuichetCartes(tg)
        self.corrections = 0   # pas de redémarrage pendant que Claude corrige

    # --- outils -----------------------------------------------------------
    def dire(self, chat_id, texte, **plus):
        """Réponse à quelque chose que la personne vient de faire : passe toujours."""
        return envoyer(self.tg, chat_id, texte, "reponse", **plus)

    def _lancer(self, chat_id, fonction, *args):
        """Les demandes à Claude passent en fond, une à la fois par personne."""
        def protege():
            try:
                fonction(*args)
            except Exception:
                journal.exception("erreur dans une tâche de fond")
        if not self.en_fond:
            return protege()
        self._files.setdefault(chat_id, ThreadPoolExecutor(1)).submit(protege)

    def _en_parallele(self, fonction, *args):
        """Une recherche Shein dure longtemps : elle tourne à part, sans bloquer les autres messages,
        et empêche le redémarrage du pilote tant qu'elle n'est pas finie."""
        def protege():
            self.corrections += 1
            try:
                fonction(*args)
            except Exception:
                journal.exception("erreur dans une tâche longue")
            finally:
                self.corrections -= 1
        if not self.en_fond:
            return protege()
        threading.Thread(target=protege, daemon=True).start()

    def fermer(self):
        for f in self._files.values():
            f.shutdown(wait=True)

    # --- réception --------------------------------------------------------
    def traiter(self, maj):
        if "callback_query" in maj:
            self._clic(maj["callback_query"])
        elif "message" in maj:
            self._message(maj["message"])

    def _message(self, m):
        chat, auteur = m["chat"], m.get("from", {})
        texte = (m.get("text") or "").strip()
        prive = chat.get("type") == "private" and chat["id"] == auteur.get("id")
        mots = texte.split()
        if prive and len(mots) == 2 and mots[0].casefold() in ("/start", "bonjour"):
            nom = base.utiliser_invitation(mots[1], chat["id"])
            if nom:
                return self._bienvenue(nom, chat["id"], auteur)
        moi = base.membre_par_chat(chat["id"]) if prive else None
        if not moi:
            journal.warning("IGNORÉ : message d'un inconnu (chat %s, auteur %s)", chat["id"], auteur.get("id"))
            return
        photo = aiguillage.photo_recue(m)
        if photo:
            return self._lancer("photos", self._photo, chat["id"], photo, aiguillage.est_parquet(m.get("caption")))
        if not texte:
            self.dire(chat["id"], "Je ne sais lire que le texte et les photos pour l'instant (pas les vocaux ni les vidéos).")
            return
        commande = aiguillage.commande(texte)
        if mots[0] == "/start":
            commande = "aide"
        if commande:
            return self.dire(chat["id"], ordres.commande(commande, moi["nom"]))
        if aiguillage.est_ok(texte) and verifications.Etat().en_attente():
            return self._ok_verification(moi["nom"], chat["id"])
        if aiguillage.est_compte_ok(texte):
            return self._compte_ok(moi["nom"], chat["id"])
        vu = aiguillage.ordre_en_ligne(texte)
        if vu:
            return self.dire(chat["id"], ordres.ordre_en_ligne(vu[0], vu[1], moi["nom"]))
        interrupteur = aiguillage.ordre_publication(texte)
        if interrupteur:
            return self.dire(chat["id"], ordres.ordre_publication(interrupteur, moi["nom"]))
        if moi["correction"]:
            numero = moi["correction"]
            cartes.finir_correction(moi["nom"])
            if texte.casefold() == "annule":
                self.guichet.remettre(numero)
                return self.dire(chat["id"], "Correction annulée, la carte n°%d est de nouveau en attente." % numero)
            self.dire(chat["id"], "✏️ Bien noté, je prépare la nouvelle version…")
            return self._lancer(chat["id"], self._corriger, numero, texte, moi["nom"], chat["id"])
        pieces = aiguillage.ordre_stock(texte)
        if pieces:
            return self.dire(chat["id"], ordres.ordre_stock(*pieces))
        voulue = aiguillage.ordre_annonce(texte)
        if voulue:
            return self.dire(chat["id"], ordres.ordre_annonce(voulue))
        ordre = aiguillage.ordre_prix(texte)
        if ordre:
            return self.dire(chat["id"], ordres.ordre_prix(*ordre))
        voulu = aiguillage.compte_mal_ecrit(texte, config.TAILLE_COMPTE)
        if voulu:                                                # règle MC2 : jamais Vittoria à la place d'un autre
            return self.dire(chat["id"], "❌ Rien lancé : je ne connais pas le compte « %s ». Tu voulais dire « %s » ? "
                             "Renvoie le message avec ce nom." % (mots[-1], voulu))
        recherche = aiguillage.ordre_cherche(texte, config.TAILLE_COMPTE)
        if recherche:
            return self._en_parallele(self._chercher, chat["id"], *recherche)
        self._lancer(chat["id"], self._claude, moi["nom"], chat["id"], texte)

    def _bienvenue(self, nom, chat_id, auteur):
        p = config.MEMBRES[nom]["prenom"]
        journal.info("%s est branché", nom)
        self.dire(chat_id, "Bonjour %s ! Tu es branché. 🎉\nÉcris-moi normalement, ou tape « aide » pour voir les commandes." % p)
        chef = base.membre(config.ADMIN)
        if nom != config.ADMIN and chef:
            compte = "@" + auteur["username"] if auteur.get("username") else auteur.get("first_name", "sans nom")
            self.dire(chef["chat_id"], "👤 %s vient de se brancher avec le compte Telegram : %s" % (p, compte))

    def publier(self):
        """Une fois par minute : si une annonce peut partir, elle part à côté, sans bloquer les messages.
        Tant qu'elle est en cours, le pilote ne redémarre pas (voir _en_parallele)."""
        if self._publie:
            figees = [c for c, debut in publieur.EN_PAGE.items() if time.time() - debut > publieur.TOUR_MAX]
            if figees:                                        # une page figée ne rend jamais la main : seul un redémarrage aide
                alertes.signaler("panne", "La page Vinted de %s est restée figée plus de %d min. Je redémarre tout seul."
                                 % (figees[0], publieur.TOUR_MAX // 60), cle="page_figee:" + figees[0], immediat=True)
                self.quitter()
            return
        if time.time() < self._publier_apres:
            return
        self._publier_apres = time.time() + 60
        for compte in config.TAILLE_COMPTE:
            alertes.regler("page_figee:" + compte)
        publieur.reparer()
        for compte in config.TAILLE_COMPTE:
            if publication.depart(compte).fiche:
                self._publie = True
                return self._en_parallele(self._tour, compte)

    @staticmethod
    def quitter():
        """Arrêt net : systemd relance le pilote, et publieur.reparer() dit la vérité sur ce qui était en cours."""
        journal.error("page Vinted figée : redémarrage")
        os._exit(1)

    def _tour(self, compte):
        try:
            journal.info("publication %s : %s", compte, publieur.Publieur(compte).tour() or "rien n'est parti")
        finally:
            self._publie = False

    def _compte_ok(self, nom, chat_id):
        """Règle P6 : seul Yacine débloque, et le bot relit la page de vente avant de reprendre."""
        if nom != config.ADMIN:
            return self.dire(chat_id, "Seul Yacine peut débloquer un compte Vinted.")
        arretes = [c["nom"] for c in boutique.comptes() if c["arrete"]]
        if not arretes:
            return self.dire(chat_id, "👍 Aucun compte Vinted n'est arrêté.")
        for compte in arretes:
            if publication.a_trancher(compte):
                return self.dire(chat_id, "✋ Avant ça : " + publieur._doute(publication.a_trancher(compte)[0]) + ".")
        self.dire(chat_id, "👀 Je relis la page Vinted…")
        self._lancer(chat_id, self._reprendre_comptes, chat_id, arretes)

    def _reprendre_comptes(self, chat_id, noms):
        for nom in noms:
            try:
                reprise = gardien.Gardien(nom).reprendre()
            except Exception as e:
                journal.warning("compte %s non relu : %s %s", nom, type(e).__name__, e)
                self.dire(chat_id, "⚠️ %s : je n'ai pas réussi à ouvrir la page (%s). Il reste arrêté, réessaie « compte ok »." % (
                    nom, type(e).__name__))
                continue
            self.dire(chat_id, "✅ %s est débloqué, le bot reprend." % nom if reprise else
                      "❌ %s : je le vois encore bloqué. Il reste arrêté. Regarde l'écran, puis réécris « compte ok »." % nom)

    def _chercher(self, chat_id, mots, compte):
        """Recherche Shein et chaîne des fiches, en fond. Rien n'est publié sur Vinted."""
        def repondre(texte, photo=None):
            envoyer(self.tg, chat_id, texte, "reponse", photo=photo)
        reglages = comptes.de(compte)
        if reglages.manque and not reglages.recherche_ouverte:    # règle ED6
            return repondre("⏳ Le compte %s n'est pas encore prêt, je ne cherche rien. Il manque : %s."
                            % (compte, reglages.manque))
        if not mots:
            mots = chaine.mots_suivants(compte)
            repondre("🔎 Je cherche « %s »." % mots)
        try:
            chaine.chercher(mots, compte, repondre)
        except Exception as e:
            journal.exception("recherche Shein")
            repondre("❌ La recherche s'est arrêtée : %s" % type(e).__name__)

    def reprendre_shein(self):
        r = chaine.a_reprendre()
        chef = base.membre(config.ADMIN)
        if r and chef:
            self._en_parallele(self._chercher, chef["chat_id"], r["mots"], r["compte"])

    def _ok_verification(self, nom, chat_id):
        """« ok » pendant une vérification Shein : seul Yacine débloque (V4), et le bot relit la page avant (V2)."""
        if nom != config.ADMIN:
            return self.dire(chat_id, "Seul Yacine peut débloquer une vérification Shein.")
        depuis = time.time()
        if not verifications.Etat().demander_reprise(depuis):
            return self.dire(chat_id, "Il n'y a plus de vérification en attente.")
        self._lancer(chat_id, self._suivre_reprise, chat_id, depuis)

    def _suivre_reprise(self, chat_id, depuis):
        """Attend que la recherche ait relu la page, puis répond à Yacine ce qu'elle a vu."""
        etat, fin = verifications.Etat(), time.time() + config.VERIF_REPONSE_ATTENTE
        reponse = etat.reponse(depuis)
        while reponse is None and time.time() < fin:
            time.sleep(0.5)
            reponse = etat.reponse(depuis)
        self.dire(chat_id, {
            "reprise": "👍 Merci ! C'est passé, je reprends la recherche Shein.",
            "toujours_la": "👀 Je la vois encore à l'écran. Repasse-la, puis réécris « ok ».",
        }.get(reponse, "⏳ Noté, je relis la page dans quelques secondes."))

    # --- Claude -----------------------------------------------------------
    def _photo(self, chat_id, fichier_id, est_le_sol):
        """Règles DC1 à DC5 : une photo reçue revient sur le parquet. Rien n'est publié."""
        try:
            with tempfile.TemporaryDirectory() as d:
                recue = os.path.join(d, "recue")
                self.tg.telecharger(fichier_id, recue)
                if est_le_sol:
                    photo_produit.changer_sol(recue)
                    return self.dire(chat_id, "✅ Nouveau parquet enregistré. Les prochaines photos seront dessus.")
                self.dire(chat_id, "👍 Reçue, je la prépare…")
                fichier, texte = photo_produit.mettre_en_scene(recue)
            self.dire(chat_id, texte, photo=str(fichier))
        except decor.PhotoARefaire as e:
            self.dire(chat_id, "📷 Photo à refaire : %s." % e)
        except (detourage.ErreurDetourage, ErreurTelegram) as e:
            journal.error("photo reçue : %s", e)
            self.dire(chat_id, "❌ Je n'ai pas pu préparer cette photo. Renvoie-la dans une minute.")

    def _claude(self, nom, chat_id, texte):
        try:
            self.tg.appel("sendChatAction", chat_id=chat_id, action="typing")
        except ErreurTelegram as e:
            journal.info("« en train d'écrire » pas affiché : %s", e)
        try:
            r = self.cerveau.comprendre(nom, chat_id, texte, surveillance.etat())
        except claude.ErreurClaude as e:
            journal.error("Claude : %s", e)
            return self.dire(chat_id, "Claude ne répond pas pour l'instant, je n'ai rien lancé. Réessaie dans un moment.")
        journal.info("Claude a classé un message de %s : %s / %s", nom, r["nature"], r["action"])
        reponse = r["reponse"]
        if r["action"] in ("pause", "reprends"):
            reponse = ordres.commande(r["action"], nom)
        self.dire(chat_id, reponse)
        base.noter(chat_id, config.MEMBRES[nom]["prenom"], texte)
        base.noter(chat_id, "Assistant", reponse)

    def _corriger(self, numero, phrase, nom, chat_id):
        carte = cartes.lire(numero)
        try:
            corrige = carte_envoi.corriger(carte, phrase, self.cerveau.corriger) if carte["type"] == "envoi" \
                else self.cerveau.corriger(carte["texte"], phrase)
            nouveau = cartes.remplacer(numero, phrase, corrige, nom)
        except (claude.ErreurClaude, ValueError) as e:
            journal.error("correction de la carte %d : %s", numero, e)
            self.guichet.remettre(numero)
            return self.dire(chat_id, "Je n'ai pas réussi à corriger la carte n°%d. Elle est de nouveau en attente." % numero)
        if nouveau:
            self.guichet.rafraichir(numero)

    # --- clics ------------------------------------------------------------
    def _reparer_probleme(self, p, chat_id):
        journal.info("correction demandée pour le problème %d", p["id"])
        self.corrections += 1
        try:
            rapport = self.reparateur(p)
        finally:
            self.corrections -= 1
        rate = rapport.startswith(correcteur.RIEN_CHANGE)   # on rend le bouton pour pouvoir réessayer
        journal.info("correction du problème %d : %s", p["id"], rapport.split("\n")[0])
        with base.connexion() as c:
            c.execute("UPDATE problemes SET correction=? WHERE id=?", (None if rate else "faite", p["id"]))
        self.dire(chat_id, rapport, **({"reply_markup": courrier.bouton_corriger(p["id"])} if rate else {}))

    def _clic_corriger(self, q, numero):
        moi, p = base.membre_par_chat(q["from"]["id"]), alertes.probleme(numero)
        if not moi or moi["nom"] != config.ADMIN or not p:
            journal.warning("IGNORÉ : clic non autorisé (auteur %s)", q["from"]["id"])
            return
        if p["regle_le"]:
            reponse = "Ce problème est déjà réglé."
        else:
            with base.connexion() as c:
                libre = c.execute("UPDATE problemes SET correction='en cours' WHERE id=? AND correction IS NULL", (numero,)).rowcount == 1
            reponse = "Claude cherche la cause." if libre else "Déjà demandé."
        try:
            self.tg.appel("answerCallbackQuery", callback_query_id=q["id"], text=reponse)
            if "message" in q:
                self.tg.appel("editMessageReplyMarkup", chat_id=q["from"]["id"], message_id=q["message"]["message_id"],
                              reply_markup={"inline_keyboard": []})
        except ErreurTelegram as e:       # la demande, elle, est déjà enregistrée
            journal.info("bouton « Corriger » pas mis à jour : %s", e)
        if reponse == "Claude cherche la cause.":
            self.dire(q["from"]["id"], "🔧 Claude cherche la vraie cause. Ça peut prendre quelques minutes.")
            self._lancer("corrections", self._reparer_probleme, p, q["from"]["id"])

    def _clic(self, q):
        moi = base.membre_par_chat(q["from"]["id"])
        action, _, numero = (q.get("data") or "").partition(":")
        if action == "c" and numero.isdigit():
            return self._clic_corriger(q, int(numero))
        carte = cartes.lire(int(numero)) if numero.isdigit() else None
        copie = False
        if carte:
            with base.connexion() as c:
                copie = c.execute("SELECT 1 FROM cartes_copies WHERE carte=? AND chat_id=?",
                                  (carte["id"], q["from"]["id"])).fetchone() is not None
        if not moi or not carte or (carte["chat_id"] != q["from"]["id"] and not copie):
            journal.warning("IGNORÉ : clic non autorisé (auteur %s)", q["from"]["id"])
            return
        reponse = "Déjà traité."
        if action in ("v", "r"):
            if cartes.changer(carte["id"], "en_attente", "valide" if action == "v" else "refuse",
                              decide_par=moi["nom"], decide_le=time.time()):
                reponse = "✅ Validé" if action == "v" else "❌ Refusé"
                if action == "v" and carte["type"] == "envoi":
                    carte_envoi.appliquer(cartes.lire(carte["id"]))
                journal.info("carte %d : %s par %s", carte["id"], "validée" if action == "v" else "refusée", moi["nom"])
        elif action == "m":
            if moi["correction"]:
                reponse = "Termine d'abord la correction de la carte n°%d, ou écris « annule »." % moi["correction"]
            elif cartes.commencer_correction(carte["id"], moi["nom"]):
                reponse = "Écris ta correction en une phrase."
        try:
            self.tg.appel("answerCallbackQuery", callback_query_id=q["id"], text=reponse)
        except ErreurTelegram as e:       # clic trop ancien : la décision, elle, est bien enregistrée
            journal.info("réponse au clic pas affichée : %s", e)
        if reponse != "Déjà traité.":
            self.guichet.rafraichir(carte["id"])

    # --- envois spontanés -------------------------------------------------
    def envoyer_cartes(self):
        self.guichet.envoyer()

    def envoyer_alertes(self):
        courrier.envoyer_alertes(self.tg)

    def envoyer_recap(self, maintenant=None):
        courrier.envoyer_recap(self.tg, maintenant)

    def reparer(self):
        """Au démarrage : remet d'aplomb ce qu'un arrêt brutal aurait laissé en plan."""
        # Règle V5 : aucune recherche ne tourne au démarrage, donc aucune vérification n'est « en attente ».
        verifications.Etat().reinitialiser()
        publieur.reparer()
        for cle in verifications.Annonceur.cles():
            alertes.regler(cle)
        with base.connexion() as c:
            c.execute("UPDATE cartes SET statut='a_envoyer' WHERE statut='en_attente' AND message_id IS NULL")
            # Corriger interrompu par un arrêt : on pourra recliquer sur la prochaine alerte
            c.execute("UPDATE problemes SET correction=NULL WHERE correction='en cours'")
            orphelines = [l["id"] for l in c.execute(
                "SELECT id FROM cartes WHERE statut='en_correction' AND id NOT IN "
                "(SELECT correction FROM membres WHERE correction IS NOT NULL)")]
        for n in orphelines:
            self.guichet.remettre(n)


# --- boucle principale ------------------------------------------------------
def lire_jeton():
    try:
        return config.JETON_TELEGRAM.read_text().strip()
    except OSError:
        return ""


def main():
    config.DATA.mkdir(parents=True, exist_ok=True)
    fichier = RotatingFileHandler(str(config.DATA / "pilote.log"), maxBytes=1000000, backupCount=2)
    fichier.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", handlers=[logging.StreamHandler(), fichier])
    depart = surveillance.version_code()
    jeton = lire_jeton()
    if not jeton:
        journal.info("en attente du jeton Telegram")
    while not jeton:
        time.sleep(2)
        jeton = lire_jeton()
        if surveillance.version_code() != depart:
            return
    tg = Telegram(jeton)
    robot = tg.appel("getMe")
    base.ecrire("robot", robot["username"])
    tg.appel("deleteWebhook")
    tg.appel("setMyCommands", commands=[{"command": k, "description": v} for k, v in aiguillage.COMMANDES.items()])
    pilote = Pilote(tg)
    pilote.reparer()
    journal.info("pilote prêt : @%s", robot["username"])
    fini = threading.Event()

    def facteur():
        prochain = time.time() + 60   # après une mise à jour, les services redémarrent : on leur laisse une minute
        while not fini.wait(2):
            taches = [pilote.envoyer_cartes, pilote.envoyer_alertes, pilote.envoyer_recap, recalage.verifier_recalage,
                      publication.proposer_cartes, pilote.publier,
                      pilote.reprendre_shein]
            if time.time() >= prochain:
                prochain = time.time() + 300
                taches.insert(0, surveillance.surveiller)
            for tache in taches:
                try:
                    tache()
                except Exception as e:
                    journal.error("%s : %s", tache.__name__, e)

    envoi = threading.Thread(target=facteur, daemon=True)
    envoi.start()
    suivant = 0
    while True:
        if lire_jeton() not in ("", jeton):
            journal.info("nouveau jeton : redémarrage")
            break
        version = surveillance.version_code()
        if not pilote.corrections and version != depart and time.time() - version > 4 and surveillance.code_valide():
            journal.info("nouveau code : redémarrage")
            break
        try:
            majs = tg.appel("getUpdates", delai=35, offset=suivant, timeout=20, allowed_updates=["message", "callback_query"])
        except ErreurTelegram as e:
            journal.warning("%s", e)
            time.sleep(30 if e.code == 401 else 5)
            continue
        for maj in majs:
            suivant = maj["update_id"] + 1
            try:
                pilote.traiter(maj)
            except Exception:
                journal.exception("message mal traité")
    fini.set()
    pilote.fermer()
    envoi.join(timeout=100)
    if suivant:
        tg.appel("getUpdates", offset=suivant, timeout=0)   # confirme ce qui est déjà traité


if __name__ == "__main__":
    try:
        main()
    except ErreurTelegram as e:
        sys.exit(str(e))
