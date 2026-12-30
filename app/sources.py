"""Lecture des sources de data/sources/ : texte, CSV, JSON, pages web et YouTube (liens.txt).

Chaque élément renvoyé est un triplet (nom, numéro de partie, texte).
"""
import csv
import ipaddress
import json
import socket
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import httpx

DOSSIER = Path("data/sources")
LIGNES_PAR_PARTIE = 20
TAILLE_MAX = 5_000_000      # octets


def lire_texte(chemin: Path) -> list[str]:
    return [chemin.read_text(encoding="utf-8-sig", errors="replace")]


def lire_csv(chemin: Path) -> list[str]:
    """Chaque ligne devient « colonne: valeur », pour garder le sens des colonnes."""
    contenu = chemin.read_text(encoding="utf-8-sig", errors="replace")
    entete = contenu.split("\n", 1)[0]
    separateur = max(";,\t", key=entete.count)
    lignes = [", ".join(f"{k}: {v}" for k, v in l.items())
              for l in csv.DictReader(contenu.splitlines(), delimiter=separateur)]
    return ["\n".join(lignes[i:i + LIGNES_PAR_PARTIE])
            for i in range(0, len(lignes), LIGNES_PAR_PARTIE)]


def lire_json(chemin: Path) -> list[str]:
    donnees = json.loads(chemin.read_text(encoding="utf-8-sig"))
    elements = donnees if isinstance(donnees, list) else [donnees]
    return [json.dumps(e, ensure_ascii=False, indent=1) for e in elements]


def verifier_adresse(url: str) -> None:
    """Refuse les adresses internes (Redis, Qdrant, votre réseau local...)."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("seules les adresses http et https sont acceptées")
    for info in socket.getaddrinfo(u.hostname, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("adresse interne refusée")


def telecharger(url: str) -> str:
    for _ in range(5):                                  # redirections contrôlées une à une
        verifier_adresse(url)
        r = httpx.get(url, timeout=30, headers={"User-Agent": "agent-ia/0.1"})
        if r.is_redirect:
            url = urljoin(url, r.headers["location"])
            continue
        r.raise_for_status()
        if len(r.content) > TAILLE_MAX:
            raise ValueError("page trop volumineuse")
        return r.text
    raise ValueError("trop de redirections")


def identifiant_youtube(url: str) -> str | None:
    u = urlparse(url)
    hote = (u.hostname or "").removeprefix("www.").removeprefix("m.")
    if hote == "youtu.be":
        return u.path.strip("/") or None
    if hote == "youtube.com":
        return parse_qs(u.query).get("v", [None])[0]
    return None


def lire_youtube(video: str) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi
    transcription = YouTubeTranscriptApi().fetch(video, languages=["fr", "en"])
    return " ".join(s.text for s in transcription.snippets)


def lire_web(url: str) -> str:
    import trafilatura
    texte = trafilatura.extract(telecharger(url))
    if not texte:
        raise ValueError("aucun texte exploitable")
    return texte


def lire_sources() -> list[tuple[str, int, str]]:
    lecteurs = {".txt": lire_texte, ".md": lire_texte, ".csv": lire_csv, ".json": lire_json}
    resultats = []
    for chemin in sorted(DOSSIER.glob("*")):
        lecteur = lecteurs.get(chemin.suffix.lower())
        if not lecteur:
            continue
        try:
            if chemin.name == "liens.txt":
                for ligne in lire_texte(chemin)[0].splitlines():
                    url = ligne.strip()
                    if not url or url.startswith("#"):
                        continue
                    try:
                        video = identifiant_youtube(url)
                        resultats.append((url, 1, lire_youtube(video) if video else lire_web(url)))
                        print(f"  lien lu : {url}")
                    except Exception as e:
                        print(f"  lien ignoré : {url} ({str(e).strip().splitlines()[0]})")
            else:
                resultats += [(chemin.name, i, t) for i, t in enumerate(lecteur(chemin), 1) if t.strip()]
        except Exception as e:
            print(f"  fichier ignoré : {chemin.name} ({e})")
    return resultats
