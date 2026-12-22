"""Mémoire du pilote (SQLite) : membres, invitations, cartes, réglages, discussion."""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS membres(
  nom TEXT PRIMARY KEY, chat_id INTEGER UNIQUE NOT NULL, branche_le REAL NOT NULL,
  correction INTEGER);
CREATE TABLE IF NOT EXISTS invitations(
  nom TEXT PRIMARY KEY, empreinte TEXT NOT NULL, expire REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS cartes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, texte TEXT NOT NULL, photo TEXT,
  pour TEXT NOT NULL, statut TEXT NOT NULL DEFAULT 'a_envoyer', chat_id INTEGER, message_id INTEGER,
  legende INTEGER NOT NULL DEFAULT 0, correction TEXT, parent INTEGER, decide_par TEXT,
  cree_le REAL NOT NULL, decide_le REAL);
CREATE TABLE IF NOT EXISTS discussion(
  id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL, qui TEXT NOT NULL,
  texte TEXT NOT NULL, le REAL NOT NULL);
CREATE TABLE IF NOT EXISTS problemes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cle TEXT NOT NULL, type TEXT NOT NULL, texte TEXT NOT NULL,
  ouvert_le REAL NOT NULL, regle_le REAL, passages INTEGER NOT NULL DEFAULT 1,
  annonce INTEGER NOT NULL DEFAULT 0, essai INTEGER NOT NULL DEFAULT 0, correction TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS un_seul_ouvert ON problemes(cle) WHERE regle_le IS NULL;
CREATE TABLE IF NOT EXISTS alertes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, cle TEXT, signature TEXT NOT NULL, texte TEXT NOT NULL,
  photo TEXT, probleme INTEGER, statut TEXT NOT NULL DEFAULT 'a_envoyer', le REAL NOT NULL);
CREATE TABLE IF NOT EXISTS alertes_envois(
  alerte INTEGER NOT NULL, nom TEXT NOT NULL, chat_id INTEGER, message_id INTEGER, PRIMARY KEY(alerte, nom));
CREATE TABLE IF NOT EXISTS tus(
  id INTEGER PRIMARY KEY AUTOINCREMENT, texte TEXT NOT NULL, raison TEXT NOT NULL, le REAL NOT NULL);
CREATE TABLE IF NOT EXISTS comptes(
  nom TEXT PRIMARY KEY, consignes TEXT NOT NULL DEFAULT '', arrete TEXT, essai INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS annonces(
  id TEXT PRIMARY KEY, compte TEXT NOT NULL, titre TEXT NOT NULL, categorie TEXT, prix INTEGER,
  publiee_le REAL NOT NULL, retiree_le REAL, essai INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS ventes(
  id TEXT PRIMARY KEY, annonce TEXT, compte TEXT NOT NULL, titre TEXT NOT NULL, taille TEXT, photo TEXT,
  acheteuse TEXT, prix INTEGER NOT NULL, frais INTEGER NOT NULL DEFAULT 0, cout INTEGER, fournisseur TEXT,
  point_depot TEXT, date_limite REAL, bordereau TEXT, colis_le REAL, envoye_le REAL,
  vendu_le REAL NOT NULL, essai INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS prix_articles(
  id TEXT NOT NULL, titre TEXT NOT NULL, compte TEXT NOT NULL DEFAULT '', achat INTEGER, taille TEXT,
  coupon INTEGER NOT NULL DEFAULT 0,
  releve_le REAL, source TEXT, prix INTEGER, premier_prix INTEGER, plancher INTEGER, manuel INTEGER NOT NULL DEFAULT 0,
  marche INTEGER, marche_n INTEGER, publie_le REAL, vendu_le REAL, masque INTEGER NOT NULL DEFAULT 0,
  baisses INTEGER NOT NULL DEFAULT 0, favoris INTEGER NOT NULL DEFAULT 0, cree_le REAL NOT NULL,
  PRIMARY KEY(compte, id));
CREATE TABLE IF NOT EXISTS cartes_copies(
  carte INTEGER NOT NULL, chat_id INTEGER NOT NULL, message_id INTEGER, legende INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(carte, chat_id));
CREATE TABLE IF NOT EXISTS fiches(
  id TEXT NOT NULL, compte TEXT NOT NULL, url TEXT, titre TEXT, type TEXT, taille TEXT, couleur TEXT, matiere TEXT,
  description TEXT, mesures TEXT, dossier TEXT, statut TEXT NOT NULL, doute TEXT, carte INTEGER, cree_le REAL NOT NULL,
  PRIMARY KEY(compte, id));
CREATE TABLE IF NOT EXISTS shein_vus(
  compte TEXT NOT NULL, produit TEXT NOT NULL, photo TEXT NOT NULL, le REAL NOT NULL, PRIMARY KEY(compte, produit));
CREATE TABLE IF NOT EXISTS shein_ruptures(
  compte TEXT NOT NULL, produit TEXT NOT NULL, le REAL NOT NULL, PRIMARY KEY(compte, produit));
CREATE TABLE IF NOT EXISTS envois(
  carte INTEGER PRIMARY KEY, compte TEXT NOT NULL, article TEXT NOT NULL, photos TEXT NOT NULL, le REAL NOT NULL);
CREATE TABLE IF NOT EXISTS publications(
  id INTEGER PRIMARY KEY AUTOINCREMENT, compte TEXT NOT NULL, article TEXT NOT NULL, carte INTEGER, etat TEXT NOT NULL,
  vinted TEXT, url TEXT, detail TEXT, le REAL NOT NULL);
CREATE TABLE IF NOT EXISTS stock(
  compte TEXT NOT NULL, article TEXT NOT NULL, pieces INTEGER NOT NULL, PRIMARY KEY(compte, article));
"""
PAR_COMPTE = ("fiches", "prix_articles")      # règle MC1 : le même article peut être sur deux comptes, une ligne chacun


def _cle_par_compte(c, table):
    return "compte" in [l["name"] for l in c.execute("PRAGMA table_info(%s)" % table) if l["pk"]]


def _ranger_par_compte(c):
    """Règle MC1 (22/12/2026) : une base d'avant (une ligne par article) passe à une ligne par compte et article.
    Tout ou rien, une seule fois, même si deux programmes démarrent ensemble."""
    if all(_cle_par_compte(c, t) for t in PAR_COMPTE):
        return
    with c:
        c.execute("BEGIN IMMEDIATE")
        for table in PAR_COMPTE:
            if _cle_par_compte(c, table):              # un autre programme vient de le faire
                continue
            if table == "prix_articles":
                c.execute("UPDATE prix_articles SET compte=COALESCE((SELECT f.compte FROM fiches f WHERE f.id=prix_articles.id), '') "
                          "WHERE compte IS NULL")
            colonnes = ",".join(l["name"] for l in c.execute("PRAGMA table_info(%s)" % table))
            c.execute("ALTER TABLE %s RENAME TO %s_avant" % (table, table))
            c.execute(re.search(r"CREATE TABLE IF NOT EXISTS %s\(.*?\);" % table, SCHEMA, re.S).group(0))
            c.execute("INSERT INTO %s(%s) SELECT %s FROM %s_avant" % (table, colonnes, colonnes, table))
            c.execute("DROP TABLE %s_avant" % table)


@contextmanager
def connexion(reserver=False):
    """reserver=True : bloque les autres programmes le temps de lire PUIS écrire."""
    config.DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(config.DATA / "pilote.db"), timeout=15)
    c.row_factory = sqlite3.Row
    try:
        c.executescript(SCHEMA)
        _ranger_par_compte(c)
        with c:
            if reserver:
                c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


# --- réglages -------------------------------------------------------------
def lire(cle, defaut=None):
    with connexion() as c:
        r = c.execute("SELECT valeur FROM reglages WHERE cle=?", (cle,)).fetchone()
    return r["valeur"] if r else defaut


def ecrire(cle, valeur):
    with connexion() as c:
        c.execute("INSERT INTO reglages VALUES(?,?) ON CONFLICT(cle) DO UPDATE SET valeur=excluded.valeur",
                  (cle, valeur))


def en_pause():
    return lire("pause", "non") == "oui"


# --- membres et invitations -----------------------------------------------
def membre_par_chat(chat_id):
    with connexion() as c:
        return c.execute("SELECT * FROM membres WHERE chat_id=?", (chat_id,)).fetchone()


def membre(nom):
    with connexion() as c:
        return c.execute("SELECT * FROM membres WHERE nom=?", (nom,)).fetchone()


def _empreinte(code):
    return hashlib.sha256(code.encode()).hexdigest()


def inviter(nom, minutes):
    """Crée un code secret à usage unique (l'ancien code de cette personne est annulé)."""
    if nom not in config.MEMBRES:
        raise ValueError("personne inconnue : %s" % nom)
    code = secrets.token_urlsafe(18)
    with connexion() as c:
        c.execute("INSERT OR REPLACE INTO invitations VALUES(?,?,?)",
                  (nom, _empreinte(code), time.time() + minutes * 60))
    return code


def invitation_en_cours(nom):
    with connexion() as c:
        return c.execute("SELECT 1 FROM invitations WHERE nom=? AND expire>?", (nom, time.time())).fetchone() is not None


def utiliser_invitation(code, chat_id):
    """Renvoie le nom branché, ou None si le code est faux, expiré ou si ce compte est déjà quelqu'un d'autre."""
    with connexion() as c:
        r = c.execute("SELECT nom FROM invitations WHERE empreinte=? AND expire>?",
                      (_empreinte(code), time.time())).fetchone()
        if not r:
            return None
        deja = c.execute("SELECT nom FROM membres WHERE chat_id=?", (chat_id,)).fetchone()
        if deja and deja["nom"] != r["nom"]:
            return None
        if c.execute("DELETE FROM invitations WHERE nom=? AND empreinte=?",
                     (r["nom"], _empreinte(code))).rowcount != 1:
            return None
        c.execute("INSERT OR REPLACE INTO membres(nom,chat_id,branche_le) VALUES(?,?,?)",
                  (r["nom"], chat_id, time.time()))
        return r["nom"]


# --- discussion (pour que Claude suive le fil) -----------------------------
def noter(chat_id, qui, texte):
    with connexion() as c:
        c.execute("INSERT INTO discussion(chat_id,qui,texte,le) VALUES(?,?,?,?)", (chat_id, qui, texte[:2000], time.time()))
        c.execute("DELETE FROM discussion WHERE chat_id=? AND id NOT IN "
                  "(SELECT id FROM discussion WHERE chat_id=? ORDER BY id DESC LIMIT 40)", (chat_id, chat_id))


def fil(chat_id, n=8):
    with connexion() as c:
        lignes = c.execute("SELECT qui,texte FROM discussion WHERE chat_id=? ORDER BY id DESC LIMIT ?", (chat_id, n)).fetchall()
    return [(l["qui"], l["texte"]) for l in reversed(lignes)]
