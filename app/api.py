"""API protégée. Documentation : http://localhost:8000/docs"""
import json
import logging
import re
import time

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from app import documents, journal, securite
from app.agent import calculer, chercher_documents, construire_agent, lister_documents
from app.config import settings
from app.memoire import client_redis

if not settings.api_key or len(settings.api_key.get_secret_value()) < 16:
    raise RuntimeError("Définissez API_KEY (16 caractères minimum) dans .env")

app = FastAPI(title="Assistant documentaire")
# outils en lecture seule : aucune écriture possible par l'API
agent = construire_agent(outils=[chercher_documents, lister_documents, calculer])
entete = APIKeyHeader(name="X-API-Key", auto_error=False)


def verifier_cle(cle: str | None = Depends(entete)) -> None:
    if not securite.cle_valide(cle, settings.api_key.get_secret_value()):
        raise HTTPException(401, "Clé absente ou incorrecte.")


class Echange(BaseModel):
    question: str = Field(max_length=1000)
    reponse: str = Field(max_length=4000)


class Demande(BaseModel):
    question: str
    historique: list[Echange] = Field(default_factory=list, max_length=3)
    document_id: str | None = None      # document temporaire


@app.get("/sante")
def sante():
    return {"etat": "ok"}


@app.post("/ask", dependencies=[Depends(verifier_cle)])
def ask(demande: Demande):
    debut = time.perf_counter()

    def tracer(statut: int, outils: list[str] | None = None) -> None:
        journal.noter(statut=statut, duree_s=round(time.perf_counter() - debut, 1),
                      outils=outils or [], question=demande.question[:200])

    if not securite.sous_la_limite(client_redis()):
        tracer(429)
        raise HTTPException(429, "Trop de requêtes, réessayez dans une minute.")
    try:
        question = securite.controler_question(demande.question)
        messages = []
        for e in demande.historique:          # l'historique est contrôlé lui aussi
            messages += [("user", securite.controler_question(e.question)), ("assistant", e.reponse)]
    except ValueError as e:
        tracer(400)
        raise HTTPException(400, str(e))
    if demande.document_id:                  # question sur un document temporaire
        if demande.document_id not in documents.temporaires:
            tracer(404)
            raise HTTPException(404, "Document expiré : rechargez-le.")
        try:
            reponse, liste, extraits = documents.interroger_temporaire(
                demande.document_id, question, demande.historique)
        except Exception:
            logging.exception("Erreur sur le document temporaire")
            tracer(500)
            raise HTTPException(500, "Erreur interne.")
        tracer(200, ["document_temporaire"])
        return {"reponse": reponse, "sources": liste, "passages": extraits}
    try:
        messages.append(("user", question))
        etat = agent.invoke({"messages": messages}, {"recursion_limit": 10})
    except Exception:
        logging.exception("Erreur de l'agent")
        tracer(500)
        raise HTTPException(500, "Erreur interne.")          # pas de détails vers l'extérieur
    sources = set()
    for m in etat["messages"][len(messages):]:      # ce tour seulement
        if m.type == "tool" and m.name == "chercher_documents":
            sources.update(re.findall(r"^\[(.+?), page (\d+)\]$", m.content, re.M))
    tracer(200, [m.name for m in etat["messages"][len(messages):] if m.type == "tool"])
    consulte = any(m.type == "tool" for m in etat["messages"][len(messages):])
    extraits = []
    for m in etat["messages"][len(messages):]:
        if m.type == "tool" and m.name == "chercher_documents":
            blocs = re.split(r"^\[(.+?), page (\d+)\]$", m.content, flags=re.M)
            extraits += [{"source": f"{f}, page {n}", "texte": t.strip()}
                         for f, n, t in zip(blocs[1::3], blocs[2::3], blocs[3::3])]
    return {"passages": extraits[:8], "consulte": consulte, "reponse": etat["messages"][-1].content,
            "sources": [f"{f}, page {p}" for f, p in sorted(sources)]}


def lire_envoi(fichier: UploadFile) -> bytes:
    if not securite.sous_la_limite(client_redis()):
        raise HTTPException(429, "Trop de requêtes, réessayez dans une minute.")
    return fichier.file.read(documents.TAILLE_MAX + 1)


@app.post("/documents", dependencies=[Depends(verifier_cle)])
def ajouter_document(fichier: UploadFile = File(...)):
    try:
        nom, morceaux = documents.ajouter(lire_envoi(fichier), fichier.filename or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    journal.noter(statut=200, duree_s=0, outils=["ajout_document"], question=nom)
    return {"nom": nom, "morceaux": morceaux}


@app.post("/documents/temporaire", dependencies=[Depends(verifier_cle)])
def document_temporaire(fichier: UploadFile = File(...)):
    try:
        identifiant, nom, morceaux = documents.preparer(lire_envoi(fichier), fichier.filename or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"document_id": identifiant, "nom": nom, "morceaux": morceaux}


@app.get("/documents", dependencies=[Depends(verifier_cle)])
def liste_documents():
    return documents.lister()


@app.delete("/documents", dependencies=[Depends(verifier_cle)])
def retirer_document(nom: str):
    try:
        documents.retirer(nom)
    except ValueError as e:
        raise HTTPException(404, str(e))
    journal.noter(statut=200, duree_s=0, outils=["retrait_document"], question=nom)
    return {"retire": nom}


@app.post("/ask/stream", dependencies=[Depends(verifier_cle)])
def ask_stream(demande: Demande):
    """Comme /ask, mais la réponse arrive morceau par morceau (une ligne JSON par morceau)."""
    debut = time.perf_counter()

    def tracer(statut: int, outils: list[str] | None = None) -> None:
        journal.noter(statut=statut, duree_s=round(time.perf_counter() - debut, 1),
                      outils=outils or [], question=demande.question[:200])

    if not securite.sous_la_limite(client_redis()):
        tracer(429)
        raise HTTPException(429, "Trop de requêtes, réessayez dans une minute.")
    try:
        question = securite.controler_question(demande.question)
        messages = []
        for e in demande.historique:
            messages += [("user", securite.controler_question(e.question)), ("assistant", e.reponse)]
    except ValueError as e:
        tracer(400)
        raise HTTPException(400, str(e))
    if demande.document_id and demande.document_id not in documents.temporaires:
        tracer(404)
        raise HTTPException(404, "Document expiré : rechargez-le.")

    def ligne(**d) -> str:
        return json.dumps(d, ensure_ascii=False) + "\n"

    def flux():
        try:
            if demande.document_id:
                reponse, sources, extraits = documents.interroger_temporaire(
                    demande.document_id, question, demande.historique)
                yield ligne(t=reponse)
                tracer(200, ["document_temporaire"])
                yield ligne(fin={"sources": sources, "passages": extraits, "consulte": True})
                return
            entree = messages + [("user", question)]
            etat = None
            for mode, valeur in agent.stream({"messages": entree}, {"recursion_limit": 10},
                                             stream_mode=["messages", "values"]):
                if mode == "values":
                    etat = valeur
                else:
                    morceau, info = valeur
                    if info.get("langgraph_node") == "agent" and isinstance(morceau.content, str) and morceau.content:
                        yield ligne(t=morceau.content)
            outils, extraits, sources = [], [], set()
            for m in etat["messages"][len(entree):]:
                if m.type != "tool":
                    continue
                outils.append(m.name)
                if m.name == "chercher_documents":
                    blocs = re.split(r"^\[(.+?), page (\d+)\]$", m.content, flags=re.M)
                    for f, n, t in zip(blocs[1::3], blocs[2::3], blocs[3::3]):
                        sources.add((f, int(n)))
                        extraits.append({"source": f"{f}, page {n}", "texte": t.strip()})
            tracer(200, outils)
            yield ligne(fin={"sources": [f"{f}, page {n}" for f, n in sorted(sources)],
                             "passages": extraits[:8], "consulte": bool(outils)})
        except Exception:
            logging.exception("Erreur pendant la réponse")
            tracer(500)
            yield ligne(erreur="Erreur interne.")

    return StreamingResponse(flux(), media_type="application/x-ndjson")
