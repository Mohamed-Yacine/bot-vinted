"""La santé du serveur : services, disque, mémoire, version du code. Ne connaît pas Telegram."""
import shutil
import subprocess
import time

from . import alertes, base, boutique, cartes, config, correcteur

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
    except OSError:                       # pas de /proc : c'est un Mac, pas une panne
        lignes.append("Mémoire libre : inconnue")
    lignes.append("Disque libre : %d Go" % (shutil.disk_usage("/").free // 10**9))
    ouverts = alertes.problemes_ouverts()
    lignes.append("Problèmes en cours : %s" % (len(ouverts) or "aucun"))
    lignes += ["• " + p["texte"].split("\n")[0] for p in ouverts[:5]]
    minutes = int((time.time() - DEMARRAGE) // 60)
    lignes.append("Pilote lancé depuis : %d h %02d" % (minutes // 60, minutes % 60))
    lignes.append("Branchés : " + (", ".join(m["prenom"] for n, m in config.MEMBRES.items() if base.membre(n)) or "personne"))
    return "\n".join(lignes)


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


def adresse_tableau():
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        ip = r.stdout.split()
        return "http://%s:%d" % (ip[0], config.PORT_TABLEAU) if r.returncode == 0 and ip else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def version_code():
    return max(f.stat().st_mtime for f in (config.DOSSIER / "pilote").glob("*.py"))


def code_valide():
    try:
        for f in (config.DOSSIER / "pilote").glob("*.py"):
            compile(f.read_text(), str(f), "exec")
        return True
    except (SyntaxError, OSError, ValueError):
        return False
