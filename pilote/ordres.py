"""Ce que fait chaque commande et chaque ordre tapé sur Telegram. Chacun renvoie la phrase à répondre, et n'envoie rien."""
from . import aiguillage, alertes, base, boutique, carte_envoi, cartes, comptes, config, depot_prix, prix, publication, \
    publieur, stock, surveillance


def commande(mot, nom):
    """La réponse à un mot-commande (« statut », « pause »…)."""
    if mot in aiguillage.COMMANDES_ADMIN and nom != config.ADMIN:
        return "Cette commande est réservée à Yacine."
    return globals()["cmd_" + mot](nom)


def cmd_aide(nom):
    liste = {k: v for k, v in aiguillage.COMMANDES.items() if k != "stock" or config.STOCK_EXIGE}
    if nom == config.ADMIN:
        liste.update(aiguillage.COMMANDES_ADMIN)
    return ("Tape un de ces mots, tout seul :\n" + "\n".join("• %s : %s" % x for x in liste.items())
            + "\n\nPour tout le reste, écris-moi une phrase : c'est Claude qui te répond.")


def cmd_statut(nom):
    return "📊 Statut\n" + surveillance.etat()


def cmd_ventes(nom):
    return boutique.resume_ventes()


def cmd_tus(nom):
    lignes = alertes.tus()
    if not lignes:
        return "🔇 Rien n'a été tu ces dernières 24 h."
    return "🔇 Gardé pour moi (24 h) :\n" + "\n".join("• %s : %s (%s)" % (
        boutique.jour(l["le"], "%H:%M"), l["texte"].replace("\n", " ")[:120], l["raison"]) for l in lignes)


def cmd_photo(nom):
    return ("📸 Envoie-moi la photo du vêtement : je le pose sur ton parquet, sans le modifier.\n"
            "• En entier, bien à plat, rien autour.\n• Foncé sur un fond clair, ou clair sur un fond foncé.\n"
            "Pour changer le sol : une photo du parquet vide, avec la légende /parquet.")


def cmd_prix(nom):
    return prix.texte_grille(depot_prix.grille())


def cmd_fiches(nom):
    """Toutes les fiches, avec leur numéro et où en est leur contrôle."""
    dit = {"valide": "✅ validée", "refuse": "❌ refusée"}
    lignes = []
    for f in stock.suivies():
        carte = carte_envoi.actuelle(f["compte"], f["id"])
        etat_ = {"doute": "⚠️ doute, réponds à sa carte", "en_ligne": "🟢 en ligne", "a_verifier": "❓ à vérifier sur Vinted"}.get(
            f["statut"]) or (dit.get(carte["statut"], "✋ à contrôler") if carte else "⏳ sa carte va arriver")
        lignes.append("• %s · %s (%s) : %s" % (stock.reference(f), f["titre"], f["compte"], etat_))
    return "🔖 Fiches\n" + ("\n".join(lignes) or "Aucune pour l'instant.") + "\n\nPour revoir ou modifier : « annonce 1475 »."


def cmd_stock(nom):
    return stock.liste()


def cmd_publication(nom):
    return publication.resume()


def cmd_pause(nom):
    base.ecrire("pause", "oui")
    return "⏸️ En pause. Les nouvelles cartes attendront, et rien n'est publié sur Vinted. Tape « reprends » pour relancer."


def cmd_reprends(nom):
    base.ecrire("pause", "non")
    return "▶️ C'est reparti."


def cmd_invite(nom):
    robot = base.lire("robot")
    if not robot:
        return "Je ne connais pas encore mon nom Telegram, réessaie dans une minute."
    code = base.inviter("adnene", 24 * 60)
    return ("👤 Transfère ce lien à Adnene, et à personne d'autre. Il doit l'ouvrir et appuyer sur Démarrer.\n"
            "Valable 24 h, une seule fois :\nhttps://t.me/%s?start=%s" % (robot, code))


def cmd_tableau(nom):
    def n(*s):
        return len(cartes.par_statut(*s))
    adresse = surveillance.adresse_tableau()
    texte = ("✅ Ton tableau de bord est prêt. Touche ce lien :\n%s\n\n(Si la page ne s'ouvre pas, allume Tailscale sur cet appareil.)\n\n" % adresse if adresse else
             "Le tableau de bord n'est pas joignable : Tailscale ne répond pas.\n\n")
    texte += ("🗂️ Cartes\n⏳ En attente : %d\n✅ Validées : %d\n✏️ Corrigées : %d\n❌ Refusées : %d"
             % (n("a_envoyer", "en_attente", "en_correction"), n("valide"), n("corrige"), n("refuse")))
    attente = cartes.par_statut("en_attente", "en_correction")[-8:]
    for v in attente:
        texte += "\n• n°%d %s → %s" % (v["id"], config.TYPES[v["type"]][0], config.MEMBRES[v["pour"]]["prenom"])
    return texte


def ordre_publication(sens, nom):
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


def ordre_en_ligne(en_ligne, ref, nom):
    """Après un clic au résultat incertain : Yacine a regardé le dressing."""
    if nom != config.ADMIN:
        return "Cette réponse est réservée à Yacine."
    try:
        f = publieur.trancher(ref, en_ligne)
    except ValueError as e:
        return "❌ Rien changé : %s." % e
    return ("🟢 Noté, « %s » est en ligne." if en_ligne else "👍 Noté, « %s » n'est pas partie. Je la reproposerai demain.") % f["titre"] \
        + (" Écris « compte ok » pour que je reprenne." if not boutique.compte_autorise(f["compte"]) else "")


def ordre_stock(ref, pieces):
    try:
        f = stock.trouver(ref)
        stock.fixer(f["compte"], f["id"], pieces)
    except ValueError as e:
        return "❌ Rien changé : %s. Tape « stock » pour voir la liste." % e
    return "📦 C'est noté.\n" + stock.ligne(f)


def ordre_annonce(ref):
    """La carte avec les 10 champs Vinted. Marche aussi quand la publication est coupée : rien ne part."""
    try:
        f = stock.trouver(ref)
        n = carte_envoi.proposer(f["compte"], f["id"], rouvrir=True)
        cartes.changer(n, "en_attente", "a_envoyer")          # déjà envoyée plus haut : elle revient en bas de la discussion
    except ValueError as e:
        return "❌ Pas de carte : %s." % e
    return "%s\n%s\nSa carte arrive : ✅, ✏️ ou ❌." % (comptes.etiquette(f), f["titre"])


def ordre_prix(genre, ref, montant):
    """« prix <article> <montant> » (prix fixé à la main) ou « achat <article> <montant> » (prix payé)."""
    c = prix.lire_montant(montant)
    if not c or c <= 0:
        return "Je n'ai pas compris le montant « %s »." % montant
    article, compte = comptes.separer(ref)
    try:
        if genre == "prix":
            a = depot_prix.fixer_a_la_main(article, c, compte)
            return "✅ %s : prix fixé à %s. La grille ne le recalculera plus." % (a["titre"], boutique.euros(c))
        a, n = depot_prix.achat_reel(article, c, compte)
        return "✅ %s : prix d'achat corrigé à %s, plancher %s%s." % (
            a["titre"], boutique.euros(c), boutique.euros(a["plancher"]),
            " (marge de %d vente corrigée)" % n if n else "")
    except prix.PrixInterdit as e:
        return "❌ " + str(e)
