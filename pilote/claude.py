"""Discussion avec Claude. Il n'a AUCUN outil : il renvoie une réponse, et c'est le pilote qui agit."""
import json
import os
import subprocess

from . import base, config

ACTIONS = ("aucune", "pause", "reprends")


class ErreurClaude(Exception):
    pass


def _demander(systeme, message, schema, delai=75):
    vide = config.DATA / "claude"
    vide.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG")}
    try:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = config.JETON_CLAUDE.read_text().strip()
        r = subprocess.run(
            ["claude", "-p", "--model", config.MODELE_CLAUDE, "--tools", "", "--strict-mcp-config", "--safe-mode",
             "--no-session-persistence", "--output-format", "json", "--system-prompt", systeme,
             "--json-schema", json.dumps(schema)],
            input=message, capture_output=True, text=True, timeout=delai, cwd=str(vide), env=env)
        d = json.loads(r.stdout)
        if r.returncode or d.get("is_error") or not isinstance(d.get("structured_output"), dict):
            raise ErreurClaude("réponse inutilisable (code %s)" % r.returncode)
        return d["structured_output"]
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise ErreurClaude(type(e).__name__) from None


def regarder(systeme, message, dossier, schema, delai=300):
    """Comme _demander, mais Claude peut LIRE (seulement lire) les images du dossier donné."""
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG")}
    try:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = config.JETON_CLAUDE.read_text().strip()
        r = subprocess.run(
            ["claude", "-p", "--model", config.MODELE_CLAUDE, "--tools", "Read", "--allowedTools", "Read",
             "--strict-mcp-config", "--safe-mode", "--no-session-persistence", "--output-format", "json",
             "--system-prompt", systeme, "--json-schema", json.dumps(schema)],
            input=message, capture_output=True, text=True, timeout=delai, cwd=str(dossier), env=env)
        d = json.loads(r.stdout)
        if r.returncode or d.get("is_error") or not isinstance(d.get("structured_output"), dict):
            raise ErreurClaude("réponse inutilisable (code %s)" % r.returncode)
        return d["structured_output"]
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise ErreurClaude(type(e).__name__) from None


def comprendre(nom, chat_id, texte, etat):
    """Renvoie {'nature': question|ordre|doute, 'action': ..., 'reponse': ...}."""
    qui = config.MEMBRES[nom]
    systeme = """Tu es l'assistant Telegram d'un petit bot de revente Vinted utilisé par deux frères :
- Yacine : technique et finances (CTO).
- Adnene : expert produits Vinted.
Tu parles à %s (%s). Réponds en français simple, en quelques phrases, sans jargon ni Markdown.

Classe le message :
- "question" : il demande une information ou un avis. action = "aucune".
- "ordre" : il demande clairement de faire quelque chose MAINTENANT.
- "doute" : tu hésites. action = "aucune" ; demande-lui de préciser.
Une phrase qui commence par un mot comme « pause » ou « statut » n'est pas forcément un ordre : lis tout le sens.

Seules actions possibles, uniquement pour un ordre clair sur le bot lui-même :
- "pause" : le bot arrête d'envoyer des cartes. - "reprends" : il recommence.
Pour tout autre ordre, action = "aucune" et dis honnêtement que tu ne sais pas encore le faire.

N'invente jamais de vente, de commande, de cliente ou de chiffre. N'affirme jamais avoir fait quelque chose.
Le bot ne voit pas encore les ventes, les commandes ni les messages de clientes. Il publie seulement si Yacine a écrit « publication on ».
Les commandes tapées seules sont : statut, ventes, pause, reprends, tableau, tus, prix, stock, publication, aide.
Il peut aussi taper « stock <4 derniers chiffres de l'article> <nombre> » « annonce <4 derniers chiffres> » pour voir et valider l'annonce Vinted, et « publication on » ou « publication off ».

État actuel du bot :
%s""" % (qui["prenom"], qui["role"], etat)
    fil = "\n".join("%s : %s" % (q, t) for q, t in base.fil(chat_id))
    message = ("Derniers échanges :\n%s\n\n" % fil if fil else "") + "Message à traiter :\n" + texte
    r = _demander(systeme, message, {
        "type": "object", "required": ["nature", "action", "reponse"], "additionalProperties": False,
        "properties": {"nature": {"enum": ["question", "ordre", "doute"]}, "action": {"enum": list(ACTIONS)},
                       "reponse": {"type": "string"}}})
    if r.get("nature") != "ordre" or r.get("action") not in ACTIONS:
        r["action"] = "aucune"   # garde-fou : seul un ordre clair peut agir
    r["reponse"] = str(r.get("reponse", "")).strip()[:3500] or "Je n'ai pas compris, peux-tu reformuler ?"
    return r


def corriger(texte, correction):
    """Applique la correction demandée au texte d'une carte."""
    r = _demander(
        "Tu corriges un texte destiné à Vinted. Applique exactement la correction demandée et ne change rien d'autre. "
        "N'ajoute aucune information sur l'article qui ne soit ni dans le texte ni dans la correction. "
        "Renvoie le texte complet corrigé, sans commentaire.",
        "TEXTE ACTUEL :\n%s\n\nCORRECTION DEMANDÉE :\n%s" % (texte, correction),
        {"type": "object", "required": ["texte"], "additionalProperties": False, "properties": {"texte": {"type": "string"}}})
    return str(r.get("texte", "")).strip()
