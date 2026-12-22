"""Eden : streetwear asiatique et vintage pour homme (règles ED1 à ED6)."""
from . import Compte
from .. import config, redaction_eden, style

COMPTE = Compte(
    "eden", style.StyleEden(types=config.TYPES_STUDIO), recherches="MOTS_EDEN", taille_fr="48", entrepot_ue=True, homme=True,
    redaction=redaction_eden.SYSTEME, hors_niche=redaction_eden.HORS_NICHE, faux_vecu=redaction_eden.FAUX_VECU,
    recherche_ouverte=True, manque="connecter le compte à Vinted et vérifier son formulaire")
