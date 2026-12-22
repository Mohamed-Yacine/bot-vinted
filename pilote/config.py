"""Réglages du pilote : qui fait quoi, et où sont rangées les choses."""
import os
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PILOTE_DATA", DOSSIER / "data"))
SECRETS = Path(os.environ.get("PILOTE_SECRETS", Path.home() / ".config"))
JETON_TELEGRAM = SECRETS / "telegram-bot-token"
JETON_CLAUDE = SECRETS / "claude-oauth-token"
MOT_DE_PASSE_TABLEAU = SECRETS / "tableau-mot-de-passe"   # empreinte seulement
PORT_TABLEAU = 8090
FUSEAU = "Europe/Paris"
HEURE_RECAP = 21
MODELE_CLAUDE = "sonnet"

ADMIN = "yacine"
MEMBRES = {
    "yacine": {"prenom": "Yacine", "role": "technique et finances (CTO)"},
    "adnene": {"prenom": "Adnene", "role": "expert produits Vinted"},
}

COPIE_ADMIN = True   # Yacine reçoit AUSSI les cartes adressées aux autres, avec les boutons : le 1er clic décide

# Type de carte -> (titre affiché, personne qui décide)
TYPES = {
    "fiche": ("🏷️ Fiche à publier", "adnene"),
    "reponse": ("💬 Réponse à une cliente", "adnene"),
    "finance": ("💶 Décision finances", "yacine"),
    "technique": ("🔧 Décision technique", "yacine"),
    "essai": ("🧪 Carte d'essai", "yacine"),
    "modele": ("👩 Choix de la modèle du compte", "yacine"),
    "studio": ("📸 Photos d'un article", "yacine"),
    "envoi": ("🚀 Annonce à valider avant Vinted", "yacine"),      # règle P8 : seul Yacine la reçoit
}

# Les SEULES alertes qui sonnent. nature "evenement" : arrive une fois. "probleme" : ouvert puis réglé.
ALERTES = {
    "vente": {"titre": "💰 Vente", "nature": "evenement", "pour": ["yacine", "adnene"]},
    "bordereau": {"titre": "🧾 Bordereau prêt", "nature": "evenement", "pour": ["yacine", "adnene"]},
    "colis": {"titre": "📦 Colis fournisseur arrivé", "nature": "evenement", "pour": ["yacine", "adnene"]},
    "envoi": {"titre": "⏰ Envoi en danger", "nature": "probleme", "pour": ["yacine", "adnene"]},
    "compte": {"titre": "🔑 Compte arrêté", "nature": "probleme", "pour": ["yacine", "adnene"], "repetable": True},
    "fabrique": {"titre": "🪫 Plus de fiches en réserve", "nature": "probleme", "pour": ["yacine", "adnene"]},
    "panne": {"titre": "🚨 Panne", "nature": "probleme", "pour": ["yacine"]},
    # Pas de bouton « Corriger » : il n'y a pas de code à réparer, c'est à Yacine de passer la vérification.
    "verification": {"titre": "🧩 Vérification Shein à passer", "nature": "probleme", "pour": ["yacine"],
                     "corriger": False, "repetable": True},
    "fenetre_shein": {"titre": "🪟 Fenêtre Shein inconnue", "nature": "probleme", "pour": ["yacine"],
                      "corriger": False, "repetable": True},
    "shein_connexion": {"titre": "🔑 Shein : reconnecte-toi", "nature": "probleme", "pour": ["yacine"],
                        "corriger": False},
    "en_ligne": {"titre": "🟢 Annonce en ligne", "nature": "evenement", "pour": ["yacine"]},
    "publication": {"titre": "⚠️ Annonce pas partie", "nature": "probleme", "pour": ["yacine"], "corriger": False,
                    "repetable": True},
    "prix_shein": {"titre": "📈 Article non publié", "nature": "probleme", "pour": ["yacine"], "corriger": False,
                   "repetable": True},      # deux articles au même titre sonnent tous les deux
}
# --- PRIX (montants en centimes). Voir CLAUDE.md, section Prix. ---------------------
# Grille : (prix d'achat, multiplicateur). Entre deux points : au prorata. Au-delà du dernier : le dernier.
# Après un recalage validé par Yacine, la grille en vigueur est rangée en base (commande « prix » pour la voir).
GRILLE = [(100, 6.0), (300, 4.5), (500, 3.6), (1000, 2.8), (1500, 2.5), (2000, 2.3), (3000, 2.0), (4000, 1.8)]
PLANCHER = {"marge_min": 1000, "coef_min": 1.4}          # jamais sous max(achat + 10 €, achat × 1,4)
RELEVE_MAX = 24 * 3600                                     # relevé Shein de moins de 24 h pour une carte fiche
BAISSES = {"jours": [3, 6], "pourcent": 10, "max": 2}      # −10 % au 3e jour, encore −10 % au 6e, 2 max
OFFRES = {"accepte": 0.92, "accepte_favoris": 0.88, "favoris": 40, "contre": 0.92, "remise_favoris": 0.05}
RECALAGE_TOUTES = 10                                       # bilan et proposition de grille toutes les 10 ventes
# Règles E1 et E2 (21/12/2026) : ce que l'annonce dit de l'état et de la marque.
ETAT_ANNONCE = "Très bon état"      # choix de Yacine ; la description ne dit donc jamais « neuf, jamais porté »
MARQUE_ANNONCE = "Sans marque"      # ces cargos n'ont pas d'étiquette de marque cousue : c'est la réponse exacte
# Cherchées dans le formulaire Vinted et introuvables (PAVTROS : 22/12/2026) : « Sans marque », et le nom va dans le titre.
MARQUES_ABSENTES_DE_VINTED = {"pavtros"}

# Le bot SAIT publier (22/12/2026). Il ne publie que si Yacine a écrit « publication on » : coupé par défaut, en base.
VINTED_RELIE = True
# Règle P2 (stock) retirée par Yacine le 22/12/2026 « pour le moment ». True = une annonce ne part que si la pièce est en main.
STOCK_EXIGE = False
CARTES_A_LA_FOIS = 3        # cartes de contrôle en attente en même temps : la suivante arrive quand Yacine a répondu

# --- SHEIN ET FICHES (voir CLAUDE.md, section Shein) -------------------------------
ADSPOWER_API = "http://127.0.0.1:50325"
CLE_ADSPOWER = SECRETS / "adspower-api-key"     # rangée par Yacine, jamais affichée
PROXY_SHEIN = SECRETS / "shein-proxy"           # une ligne : http://utilisateur:motdepasse@hote:port
# Règle S3 : « cherche » tout seul utilise ces mots, à tour de rôle (niche de Vittoria, précisée le 22/12/2026).
# Règle R3 : garde-fou du quota Codex, au plus N séances photo par jour (tous comptes confondus).
STUDIO_PAR_JOUR = 15
ECHECS_MAX = 3              # pannes sur un même article avant de l'écarter (audit du 21/12/2026)
RUPTURE_JOURS = 7           # un article en rupture n'est rouvert qu'après ce délai
MOTS_RECHERCHE = ["pantalon cargo parachute femme", "pantalon cargo large femme", "pantalon outdoor nylon ample femme",
                  "pantalon cargo baggy Y2K femme", "pantalon gorpcore femme", "pantalon cargo vintage 90 femme"]
# Eden (22/12/2026, règles ED) : (recherche, type). Un type absent de TYPES_STUDIO attend que le studio sache le photographier.
MOTS_EDEN = [("PAVTROS pantalon large homme", "bas"), ("PAVTROS jogging large homme", "bas"),
             ("PAVTROS pantalon baggy homme", "bas"),
             ("coupe-vent vintage homme", "haut"), ("sweat heavyweight homme", "haut"), ("sweat boxy homme", "haut"),
             ("bomber oversize homme", "haut"), ("doudoune courte homme style coréen", "haut")]
TYPES_STUDIO = ("bas",)
PROFIL_SHEIN = "k1kcmpph"   # numéro du profil AdsPower « Shein » (créé le 20/12/2026)
SHEIN = {"garder": 3, "ouvrir_max": 8, "pages_max": 3, "pause": (4, 11), "pause_courte": (0.8, 2.5),
         "verif_attente": 30 * 60, "verif_relire": 5}
# Rythme de la recherche Shein (règles 4 et 5 du module vérifications)
SHEIN_ECART = 3600            # au plus 1 recherche par heure
SHEIN_PAR_JOUR = 20           # au plus 20 recherches par jour, tous comptes confondus (Yacine, 22/12/2026)
SHEIN_VERIFS_MAX = 3          # 3 vérifications dans la journée = plus de recherche avant le lendemain
SHEIN_REPRISE_HEURE = 9       # le lendemain, les recherches reprennent à 9 h
VERIF_REPONSE_ATTENTE = 15    # après « ok », secondes pendant lesquelles Telegram attend que la page soit relue
# Écran du serveur pour l'iPhone : le lien n'est donné dans les alertes QUE si l'écran est protégé par mot de passe.
# Mot de passe obligatoire (réglé par Claude Code le 21/12/2026), joignable seulement par Tailscale.
ECRAN_SERVEUR = {"lien": "http://100.113.36.93:6080/vnc.html", "protege": True}
TAILLE_COMPTE = {"vittoria_nike": "M", "eden": "M"}   # la taille du modèle ; le 1er compte est celui par défaut
# Rampe d'un compte : annonces permises le 1er, 2e, 3e jour de publication (à partir de la 1re annonce), puis RAMPE_ENSUITE.
# Règle R2 (21/12/2026) : la rampe ne limite QUE la publication sur Vinted, plus les recherches ni les photos.
RAMPE = [1, 2, 3]
RAMPE_ENSUITE = 5
# Règle P4 (22/12/2026) : les heures et les écarts de publication, en secondes.
PUBLICATION = {"debut": 9, "ouverture_varie": 55 * 60, "fin": 22, "marge_fin": 10 * 60, "ecart": (45 * 60, 150 * 60)}
DEBUT_COMPTES = {}      # compte déjà ancien, qui publiait avant le bot : {"nom": "2026-01-31"}

SILENCE = 30 * 60          # un message identique ne repart pas avant 30 minutes
PATIENCE_PANNE = 15 * 60   # une panne isolée sonne si elle n'est toujours pas réglée après ce délai
