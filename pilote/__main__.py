"""Le pilote Telegram, lancé en permanence sur le serveur : python -m pilote"""
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from logging.handlers import RotatingFileHandler
from zoneinfo import ZoneInfo

from . import aiguillage, alertes, base, boutique, carte_envoi, cartes, chaine, claude, comptes, config, correcteur, gardien, prix, \
    publication, publieur, stock, verifications
from .envoi import definitif, envoyer
from .telegram import ErreurTelegram, Telegram

journal = logging.getLogger("pilote")
DEMARRAGE = time.time()


def etat():
    """Photo de la situation, utilisée par « statut » et donnée à Claude."""
    def service(nom):
        try:
            r = subprocess.run(["systemctl", "is-active", nom], capture_output=True, text=True, timeout=5)
            return "en marche" if r.stdout.strip() == "active" else "ARRÊTÉ"
        except (OSError, subprocess.TimeoutExpired):
            return "inconnu"
    lignes = ["Bot : " + ("⏸️ en pause" if base.en_pause() else "▶️ actif"),
              "Cartes en attente de réponse : %d" % len(cartes.par_statut("en_attente", "en_correction")),
              "Cartes à envoyer : %d" % len(cartes.par_statut("a_envoyer")),
              "AdsPower : " + service("adspower")]
    try:
        with open("/proc/meminfo") as f:
            mem = {l.split(":")[0]: int(l.split()[1]) for l in f}
        lignes.append("Mémoire libre : %.1f Go sur %.1f" % (mem["MemAvailable"] / 1048576, mem["MemTotal"] / 1048576))
    except OSError:
        pass
    lignes.append("Disque libre : %d Go" % (shutil.disk_usage("/").free // 10**9))
    ouverts = alertes.problemes_ouverts()
    lignes.append("Problèmes en cours : %s" % (len(ouverts) or "aucun"))
    lignes += ["• " + p["texte"].split("\n")[0] for p in ouverts[:5]]
    minutes = int((time.time() - DEMARRAGE) // 60)
    lignes.append("Pilote lancé depuis : %d h %02d" % (minutes // 60, minutes % 60))
    lignes.append("Branchés : " + (", ".join(m["prenom"] for n, m in config.MEMBRES.items() if base.membre(n)) or "personne"))
    return "\n".join(lignes)


class Pilote:
    def __init__(self, tg, cerveau=claude, en_fond=True, reparateur=correcteur.corriger):
        self.tg, self.cerveau, self.en_fond, self.reparateur = tg, cerveau, en_fond, reparateur
        self._files = {}
        self._publie, self._publier_apres = False, 0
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
        if not texte:
            self.dire(chat["id"], "Je ne sais lire que le texte pour l'instant (pas les photos ni les vocaux).")
            return
        commande = aiguillage.commande(texte)
        if mots[0] == "/start":
            commande = "aide"
        if commande:
            return self._commande(commande, moi["nom"], chat["id"])
        if aiguillage.est_ok(texte) and verifications.Etat().en_attente():
            return self._ok_verification(moi["nom"], chat["id"])
        if aiguillage.est_compte_ok(texte):
            return self._compte_ok(moi["nom"], chat["id"])
        vu = aiguillage.ordre_en_ligne(texte)
        if vu:
            return self.dire(chat["id"], self._ordre_en_ligne(vu[0], vu[1], moi["nom"]))
        interrupteur = aiguillage.ordre_publication(texte)
        if interrupteur:
            return self.dire(chat["id"], self._ordre_publication(interrupteur, moi["nom"]))
        if moi["correction"]:
            numero = moi["correction"]
            cartes.finir_correction(moi["nom"])
            if texte.casefold() == "annule":
                self._remettre(numero)
                return self.dire(chat["id"], "Correction annulée, la carte n°%d est de nouveau en attente." % numero)
            self.dire(chat["id"], "✏️ Bien noté, je prépare la nouvelle version…")
            return self._lancer(chat["id"], self._corriger, numero, texte, moi["nom"], chat["id"])
        pieces = aiguillage.ordre_stock(texte)
        if pieces:
            return self.dire(chat["id"], self._ordre_stock(*pieces))
        voulue = aiguillage.ordre_annonce(texte)
        if voulue:
            return self.dire(chat["id"], self._ordre_annonce(voulue))
        ordre = aiguillage.ordre_prix(texte)
        if ordre:
            return self.dire(chat["id"], self._ordre_prix(*ordre))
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

    # --- commandes --------------------------------------------------------
    def _commande(self, commande, nom, chat_id):
        if commande in aiguillage.COMMANDES_ADMIN and nom != config.ADMIN:
            return self.dire(chat_id, "Cette commande est réservée à Yacine.")
        self.dire(chat_id, getattr(self, "_cmd_" + commande)(nom))

    def _cmd_aide(self, nom):
        liste = {k: v for k, v in aiguillage.COMMANDES.items() if k != "stock" or config.STOCK_EXIGE}
        if nom == config.ADMIN:
            liste.update(aiguillage.COMMANDES_ADMIN)
        return ("Tape un de ces mots, tout seul :\n" + "\n".join("• %s : %s" % x for x in liste.items())
                + "\n\nPour tout le reste, écris-moi une phrase : c'est Claude qui te répond.")

    def _cmd_statut(self, nom):
        return "📊 Statut\n" + etat()

    def _cmd_ventes(self, nom):
        return boutique.resume_ventes()

    def _cmd_tus(self, nom):
        lignes = alertes.tus()
        if not lignes:
            return "🔇 Rien n'a été tu ces dernières 24 h."
        return "🔇 Gardé pour moi (24 h) :\n" + "\n".join("• %s : %s (%s)" % (
            boutique.jour(l["le"], "%H:%M"), l["texte"].replace("\n", " ")[:120], l["raison"]) for l in lignes)

    def _cmd_prix(self, nom):
        return prix.texte_grille()

    def _cmd_fiches(self, nom):
        """Toutes les fiches, avec leur numéro et où en est leur contrôle."""
        dit = {"valide": "✅ validée", "refuse": "❌ refusée"}
        lignes = []
        for f in stock.suivies():
            carte = carte_envoi.actuelle(f["compte"], f["id"])
            etat_ = {"doute": "⚠️ doute, réponds à sa carte", "en_ligne": "🟢 en ligne", "a_verifier": "❓ à vérifier sur Vinted"}.get(
                f["statut"]) or (dit.get(carte["statut"], "✋ à contrôler") if carte else "⏳ sa carte va arriver")
            lignes.append("• %s · %s (%s) : %s" % (stock.reference(f), f["titre"], f["compte"], etat_))
        return "🔖 Fiches\n" + ("\n".join(lignes) or "Aucune pour l'instant.") + "\n\nPour revoir ou modifier : « annonce 1475 »."

    def _cmd_stock(self, nom):
        return stock.liste()

    def _cmd_publication(self, nom):
        return publication.resume()

    def _ordre_publication(self, sens, nom):
        """Règle P1 : seul Yacine ouvre ; tout le monde peut couper."""
        if sens == "off":
            publication.couper()
            return "🔴 Publication coupée. Rien ne part sur Vinted."
        if nom != config.ADMIN:
            return "Ouvrir la publication est réservé à Yacine."
        try:
            publication.ouvrir()
        except publication.PasEncorePossible as e:
            return "🔴 Pas possible pour l'instant : %s, ce n'est pas encore construit. Rien n'est parti." % e
        return "🟢 Publication ouverte. « publication off » coupe tout."

    def _ordre_en_ligne(self, en_ligne, ref, nom):
        """Après un clic au résultat incertain : Yacine a regardé le dressing."""
        if nom != config.ADMIN:
            return "Cette réponse est réservée à Yacine."
        try:
            f = publieur.trancher(ref, en_ligne)
        except ValueError as e:
            return "❌ Rien changé : %s." % e
        return ("🟢 Noté, « %s » est en ligne." if en_ligne else "👍 Noté, « %s » n'est pas partie. Je la reproposerai demain.") % f["titre"] \
            + (" Écris « compte ok » pour que je reprenne." if not boutique.compte_autorise(f["compte"]) else "")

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

    def _ordre_stock(self, ref, pieces):
        try:
            f = stock.trouver(ref)
            stock.fixer(f["compte"], f["id"], pieces)
        except ValueError as e:
            return "❌ Rien changé : %s. Tape « stock » pour voir la liste." % e
        return "📦 C'est noté.\n" + stock.ligne(f)

    def _ordre_annonce(self, ref):
        """La carte avec les 10 champs Vinted. Marche aussi quand la publication est coupée : rien ne part."""
        try:
            f = stock.trouver(ref)
            n = carte_envoi.proposer(f["compte"], f["id"], rouvrir=True)
            cartes.changer(n, "en_attente", "a_envoyer")          # déjà envoyée plus haut : elle revient en bas de la discussion
        except ValueError as e:
            return "❌ Pas de carte : %s." % e
        return "%s\n%s\nSa carte arrive : ✅, ✏️ ou ❌." % (comptes.etiquette(f), f["titre"])

    def _ordre_prix(self, genre, ref, montant):
        """« prix <article> <montant> » (prix fixé à la main) ou « achat <article> <montant> » (prix payé)."""
        c = prix.lire_montant(montant)
        if not c or c <= 0:
            return "Je n'ai pas compris le montant « %s »." % montant
        article, compte = comptes.separer(ref)
        try:
            if genre == "prix":
                a = prix.fixer_a_la_main(article, c, compte)
                return "✅ %s : prix fixé à %s. La grille ne le recalculera plus." % (a["titre"], boutique.euros(c))
            a, n = prix.achat_reel(article, c, compte)
            return "✅ %s : prix d'achat corrigé à %s, plancher %s%s." % (
                a["titre"], boutique.euros(c), boutique.euros(a["plancher"]),
                " (marge de %d vente corrigée)" % n if n else "")
        except prix.PrixInterdit as e:
            return "❌ " + str(e)

    def _chercher(self, chat_id, mots, compte):
        """Recherche Shein et chaîne des fiches, en fond. Rien n'est publié sur Vinted."""
        def repondre(texte, photo=None):
            envoyer(self.tg, chat_id, texte, "reponse", photo=photo)
        reglages = comptes.de(compte)
        if reglages.manque and not reglages.recherche_ouverte:    # règle ED6
            return repondre("⏳ Le compte %s n'est pas encore prêt, je ne cherche rien. Il manque : %s."
                            % (compte, reglages.manque))
        if not mots:
            mots = reglages.mots_suivants()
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

    def _cmd_pause(self, nom):
        base.ecrire("pause", "oui")
        return "⏸️ En pause. Les nouvelles cartes attendront, et rien n'est publié sur Vinted. Tape « reprends » pour relancer."

    def _cmd_reprends(self, nom):
        base.ecrire("pause", "non")
        return "▶️ C'est reparti."

    def _cmd_invite(self, nom):
        robot = base.lire("robot")
        if not robot:
            return "Je ne connais pas encore mon nom Telegram, réessaie dans une minute."
        code = base.inviter("adnene", 24 * 60)
        return ("👤 Transfère ce lien à Adnene, et à personne d'autre. Il doit l'ouvrir et appuyer sur Démarrer.\n"
                "Valable 24 h, une seule fois :\nhttps://t.me/%s?start=%s" % (robot, code))

    def _cmd_tableau(self, nom):
        def n(*s):
            return len(cartes.par_statut(*s))
        adresse = adresse_tableau()
        texte = ("✅ Ton tableau de bord est prêt. Touche ce lien :\n%s\n\n(Si la page ne s'ouvre pas, allume Tailscale sur cet appareil.)\n\n" % adresse if adresse else
                 "Le tableau de bord n'est pas joignable : Tailscale ne répond pas.\n\n")
        texte += ("🗂️ Cartes\n⏳ En attente : %d\n✅ Validées : %d\n✏️ Corrigées : %d\n❌ Refusées : %d"
                 % (n("a_envoyer", "en_attente", "en_correction"), n("valide"), n("corrige"), n("refuse")))
        attente = cartes.par_statut("en_attente", "en_correction")[-8:]
        for v in attente:
            texte += "\n• n°%d %s → %s" % (v["id"], config.TYPES[v["type"]][0], config.MEMBRES[v["pour"]]["prenom"])
        return texte

    # --- Claude -----------------------------------------------------------
    def _claude(self, nom, chat_id, texte):
        try:
            self.tg.appel("sendChatAction", chat_id=chat_id, action="typing")
        except ErreurTelegram:
            pass
        try:
            r = self.cerveau.comprendre(nom, chat_id, texte, etat())
        except claude.ErreurClaude as e:
            journal.error("Claude : %s", e)
            return self.dire(chat_id, "Claude ne répond pas pour l'instant, je n'ai rien lancé. Réessaie dans un moment.")
        journal.info("Claude a classé un message de %s : %s / %s", nom, r["nature"], r["action"])
        reponse = r["reponse"]
        if r["action"] in ("pause", "reprends"):
            reponse = getattr(self, "_cmd_" + r["action"])(nom)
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
            self._remettre(numero)
            return self.dire(chat_id, "Je n'ai pas réussi à corriger la carte n°%d. Elle est de nouveau en attente." % numero)
        if nouveau:
            self._rafraichir(numero)

    # --- cartes -----------------------------------------------------------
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

    def _rafraichir(self, numero):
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

    def _remettre(self, numero):
        cartes.changer(numero, "en_correction", "en_attente")
        self._rafraichir(numero)

    def envoyer_cartes(self):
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
                m = envoyer(self.tg, qui["chat_id"], self._texte(v), "carte", photo=v["photo"], reply_markup=self._boutons(v))
            except ErreurTelegram as e:
                cartes.changer(v["id"], "en_attente", "erreur" if definitif(e) else "a_envoyer")
                journal.error("carte %d non envoyée : %s", v["id"], e)
                if definitif(e):
                    alertes.signaler("panne", "La carte n°%d n'a pas pu être envoyée : %s" % (v["id"], e.message),
                                     cle="carte:%d" % v["id"], immediat=True)
                    continue
                return
            with base.connexion() as c:
                c.execute("UPDATE cartes SET message_id=?,legende=? WHERE id=?", (m["message_id"], int(m["legende"]), v["id"]))
            if cartes.lire(v["id"])["statut"] != "en_attente":
                self._rafraichir(v["id"])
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
            m = envoyer(self.tg, chef["chat_id"], self._texte_double(v, qui["nom"]), "carte", photo=v["photo"],
                        reply_markup=self._boutons(v))
        except ErreurTelegram as e:
            journal.warning("copie de la carte %d non envoyée : %s", v["id"], e)
            return
        with base.connexion() as c:
            c.execute("INSERT OR REPLACE INTO cartes_copies VALUES(?,?,?,?)",
                      (v["id"], chef["chat_id"], m["message_id"], int(m["legende"])))

    # --- alertes ----------------------------------------------------------
    @staticmethod
    def _bouton_corriger(numero):
        return {"inline_keyboard": [[{"text": "🔧 Corriger", "callback_data": "c:%d" % numero}]]}

    def envoyer_alertes(self):
        """Envoie ce que les règles ont retenu. Une pause retient les cartes, jamais les alertes."""
        with base.connexion() as c:
            attente = c.execute("SELECT * FROM alertes WHERE statut='a_envoyer' ORDER BY id").fetchall()
        for a in attente:
            p = alertes.probleme(a["probleme"]) if a["probleme"] else None
            regle = config.ALERTES[p["type"] if p else a["type"]]
            presents = [m for m in (base.membre(n) for n in regle["pour"]) if m] or [m for m in [base.membre(config.ADMIN)] if m]
            if not presents:
                return
            texte = a["texte"] if a["type"] == "regle" else regle["titre"] + "\n" + a["texte"]
            for m in presents:
                with base.connexion() as c:
                    if c.execute("SELECT 1 FROM alertes_envois WHERE alerte=? AND nom=?", (a["id"], m["nom"])).fetchone():
                        continue
                plus = {}
                if p and a["type"] != "regle" and m["nom"] == config.ADMIN and regle.get("corriger", True):
                    plus["reply_markup"] = self._bouton_corriger(p["id"])
                try:
                    numero = envoyer(self.tg, m["chat_id"], texte, "alerte", photo=a["photo"], **plus)["message_id"]
                except ErreurTelegram as e:
                    journal.error("alerte %d non envoyée à %s : %s", a["id"], m["nom"], e)
                    if not definitif(e):
                        return
                    numero = None
                with base.connexion() as c:
                    c.execute("INSERT OR REPLACE INTO alertes_envois VALUES(?,?,?,?)", (a["id"], m["nom"], m["chat_id"], numero))
            with base.connexion() as c:
                c.execute("UPDATE alertes SET statut='envoyee' WHERE id=? AND statut='a_envoyer'", (a["id"],))

    def envoyer_recap(self, maintenant=None):
        """Une seule fois par soir, à partir de 21 h, heure de Paris."""
        maintenant = maintenant or datetime.now(ZoneInfo(config.FUSEAU))
        jour = maintenant.strftime("%Y-%m-%d")
        if maintenant.hour < config.HEURE_RECAP:
            return
        for nom in config.MEMBRES:
            m = base.membre(nom)
            if m and base.lire("recap_" + nom) != jour:
                envoyer(self.tg, m["chat_id"], boutique.recap(), "recap")
                base.ecrire("recap_" + nom, jour)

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
        self.dire(chat_id, rapport, **({"reply_markup": self._bouton_corriger(p["id"])} if rate else {}))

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
        except ErreurTelegram:
            pass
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
        except ErreurTelegram:
            pass   # clic trop ancien : la décision, elle, est bien enregistrée
        if reponse != "Déjà traité.":
            self._rafraichir(carte["id"])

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
            self._remettre(n)


# --- boucle principale ------------------------------------------------------
def adresse_tableau():
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        ip = r.stdout.split()
        return "http://%s:%d" % (ip[0], config.PORT_TABLEAU) if r.returncode == 0 and ip else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def surveiller():
    """Ce que le pilote vérifie lui-même toutes les 5 minutes. Chaque contrôle ouvre OU règle son problème."""
    def controle(cle, ok, texte):
        alertes.regler(cle) if ok else alertes.signaler("panne", texte, cle=cle)
    for nom, service in (("AdsPower", "adspower"), ("Le tableau de bord", "vinted-tableau")):
        r = subprocess.run(["systemctl", "is-active", service], capture_output=True, text=True, timeout=10)
        controle("service:" + service, r.stdout.strip() == "active", "%s est arrêté sur le serveur." % nom)
    libre = shutil.disk_usage("/").free // 10**9
    controle("disque", libre >= 3, "Le disque du serveur est presque plein : %d Go libres." % libre)
    controle("correctifs", not list(correcteur.CORRECTIFS.glob("conflits/*.patch")),
             "Une correction de Claude n'a pas pu être reprise par le Mac : elle entre en conflit avec ton code.")
    boutique.verifier_envois()
    alertes.relancer_les_oublies()


def version_code():
    return max(f.stat().st_mtime for f in (config.DOSSIER / "pilote").glob("*.py"))


def code_valide():
    try:
        for f in (config.DOSSIER / "pilote").glob("*.py"):
            compile(f.read_text(), str(f), "exec")
        return True
    except (SyntaxError, OSError, ValueError):
        return False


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
    depart = version_code()
    jeton = lire_jeton()
    if not jeton:
        journal.info("en attente du jeton Telegram")
    while not jeton:
        time.sleep(2)
        jeton = lire_jeton()
        if version_code() != depart:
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
            taches = [pilote.envoyer_cartes, pilote.envoyer_alertes, pilote.envoyer_recap, prix.verifier_recalage,
                      publication.proposer_cartes, pilote.publier,
                      pilote.reprendre_shein]
            if time.time() >= prochain:
                prochain = time.time() + 300
                taches.insert(0, surveiller)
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
        if not pilote.corrections and version_code() != depart and time.time() - version_code() > 4 and code_valide():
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
