"""Les SEULES alertes qui sonnent. nature « evenement » : arrive une fois. « probleme » : ouvert puis réglé."""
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

SILENCE = 30 * 60          # un message identique ne repart pas avant 30 minutes
PATIENCE_PANNE = 15 * 60   # une panne isolée sonne si elle n'est toujours pas réglée après ce délai
