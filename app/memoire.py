"""Mémoire de conversation et cache sémantique dans Redis."""
import hashlib
import json
import math
import re
from pathlib import Path

import redis

from app.config import settings

MEMOIRE = "memoire:defaut"
DUREE_MEMOIRE = 7 * 24 * 3600     # 7 jours
DUREE_CACHE = 24 * 3600           # 24 heures
SEUIL = 0.95                      # similarité minimale pour réutiliser une réponse
MAX_MESSAGES = 6                  # 3 derniers échanges


def client_redis() -> redis.Redis:
    return redis.Redis(host=settings.redis_host, port=settings.redis_port,
                       password=settings.redis_password.get_secret_value(),
                       socket_timeout=5, decode_responses=True)


def lire_historique(r) -> list[tuple[str, str]]:
    return [tuple(json.loads(m)) for m in r.lrange(MEMOIRE, 0, -1)]


def ajouter_echange(r, question: str, reponse: str) -> None:
    r.rpush(MEMOIRE, json.dumps(["user", question]), json.dumps(["assistant", reponse]))
    r.ltrim(MEMOIRE, -MAX_MESSAGES, -1)
    r.expire(MEMOIRE, DUREE_MEMOIRE)


def oublier(r) -> None:
    r.delete(MEMOIRE)


def cle_cache() -> str:
    """Change dès qu'un document est ajouté, retiré ou modifié."""
    etat = [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted([*Path("data").glob("*.pdf"), *Path("data/sources").glob("*")])]
    return "cache:" + hashlib.sha256(repr(etat).encode()).hexdigest()[:16]


def similarite(a: list[float], b: list[float]) -> float:
    normes = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / normes if normes else 0.0


def chercher_cache(r, question: str, vecteur: list[float]) -> dict | None:
    for brut in r.lrange(cle_cache(), 0, -1):
        entree = json.loads(brut)
        # des nombres différents (années, montants) = question différente
        if (re.findall(r"\d+", entree["question"]) == re.findall(r"\d+", question)
                and similarite(entree["vecteur"], vecteur) >= SEUIL):
            return entree
    return None


def mettre_en_cache(r, question: str, vecteur: list[float], reponse: str, sources: list[str]) -> None:
    cle = cle_cache()
    r.lpush(cle, json.dumps({"question": question, "vecteur": vecteur,
                             "reponse": reponse, "sources": sources}))
    r.ltrim(cle, 0, 99)
    r.expire(cle, DUREE_CACHE)
