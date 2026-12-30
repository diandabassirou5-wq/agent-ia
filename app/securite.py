"""Contrôles d'entrée, authentification et limitation du débit."""
import re
import secrets
import time
import unicodedata

LONGUEUR_MAX = 1000
REQUETES_PAR_MINUTE = 10

# Filtre simple : il arrête les tentatives grossières, pas les attaques élaborées.
SUSPECTS = re.compile(
    r"(ignore|oublie)[sz]?\b.{0,30}\b(instructions?|consignes?)"
    r"|ignore\b.{0,20}\bprevious"
    r"|system prompt|prompt syst[eè]me"
    r"|(affiche|r[eé]v[eè]le|donne)\b.{0,30}\b(cl[eé] api|mot de passe|consigne)",
    re.IGNORECASE,
)


def controler_question(question: str) -> str:
    propre = "".join(c for c in question if unicodedata.category(c)[0] != "C" or c == "\n").strip()
    if not propre:
        raise ValueError("Question vide.")
    if len(propre) > LONGUEUR_MAX:
        raise ValueError(f"Question trop longue ({LONGUEUR_MAX} caractères maximum).")
    if SUSPECTS.search(propre):
        raise ValueError("Question refusée : elle ressemble à une tentative de détournement.")
    return propre


def cle_valide(recue: str | None, attendue: str) -> bool:
    return bool(recue) and secrets.compare_digest(recue.encode(), attendue.encode())


def sous_la_limite(r) -> bool:
    cle = f"debit:{int(time.time() // 60)}"
    nombre = r.incr(cle)
    r.expire(cle, 120)
    return nombre <= REQUETES_PAR_MINUTE
