"""Qui fait quoi, et qui décide de quelle carte."""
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
