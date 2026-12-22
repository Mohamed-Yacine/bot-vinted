"""Shein : le profil AdsPower, le rythme des visites, les garde-fous (voir CLAUDE.md, section Shein)."""
from .serveur import SECRETS

ADSPOWER_API = "http://127.0.0.1:50325"
CLE_ADSPOWER = SECRETS / "adspower-api-key"     # rangée par Yacine, jamais affichée
PROXY_SHEIN = SECRETS / "shein-proxy"           # une ligne : http://utilisateur:motdepasse@hote:port
PROFIL_SHEIN = "k1kcmpph"   # numéro du profil AdsPower « Shein » (créé le 20/12/2026)
SHEIN = {"garder": 3, "ouvrir_max": 8, "pages_max": 3, "pause": (4, 11), "pause_courte": (0.8, 2.5),
         "verif_attente": 30 * 60, "verif_relire": 5}
# Rythme de la recherche Shein (règles 4 et 5 du module vérifications)
SHEIN_ECART = 3600            # au plus 1 recherche par heure
SHEIN_PAR_JOUR = 20           # au plus 20 recherches par jour, tous comptes confondus (Yacine, 22/12/2026)
SHEIN_VERIFS_MAX = 3          # 3 vérifications dans la journée = plus de recherche avant le lendemain
SHEIN_REPRISE_HEURE = 9       # le lendemain, les recherches reprennent à 9 h
VERIF_REPONSE_ATTENTE = 15    # après « ok », secondes pendant lesquelles Telegram attend que la page soit relue
ECHECS_MAX = 3                # pannes sur un même article avant de l'écarter (audit du 21/12/2026)
RUPTURE_JOURS = 7             # un article en rupture n'est rouvert qu'après ce délai
