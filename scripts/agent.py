"""Discussion avec l'agent : python -m scripts.agent"""
import json
import re
import time
import uuid
from datetime import datetime

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app import memoire
from app.agent import construire_agent
from app.rag import modele_embedding

agent = construire_agent(InMemorySaver())
embedding = modele_embedding()
r = memoire.client_redis()


def repondre(question: str) -> tuple[str, list[str]]:
    historique = memoire.lire_historique(r)
    vecteur = None
    if not historique:       # le cache ne sert que hors contexte de conversation
        vecteur = embedding.get_text_embedding(question)
        trouve = memoire.chercher_cache(r, question, vecteur)
        if trouve:
            print("  [cache] réponse réutilisée")
            return trouve["reponse"], trouve["sources"]

    messages = historique + [("user", question)]
    config = {"recursion_limit": 10, "configurable": {"thread_id": str(uuid.uuid4())}}
    etat = agent.invoke({"messages": messages}, config)
    while "__interrupt__" in etat:                          # l'agent attend votre accord
        demande = etat["__interrupt__"][0].value
        print(f"\n  [validation] {demande['action']} : {demande['texte']}")
        accord = input("  Autoriser ? (oui/non) : ").strip().lower()
        etat = agent.invoke(Command(resume=accord), config)
    sources, action = set(), False
    for message in etat["messages"][len(messages):]:       # ce tour seulement
        for appel in getattr(message, "tool_calls", []):
            print(f"  [outil] {appel['name']} {appel['args']}")
            action = action or appel["name"] == "enregistrer_note"
        if message.type == "tool" and message.name == "chercher_documents":
            sources.update(re.findall(r"^\[(.+?), page (\d+)\]$", message.content, re.M))
    reponse = etat["messages"][-1].content
    liste = [f"{f}, page {p}" for f, p in sorted(sources, key=lambda s: (s[0], int(s[1])))]
    if vecteur and not action:        # une action ne doit jamais venir du cache
        memoire.mettre_en_cache(r, question, vecteur, reponse, liste)
    return reponse, liste


print("Posez votre question (/oublier : nouvelle conversation ; ligne vide : quitter).")
while question := input("\n> ").strip():
    if question == "/oublier":
        memoire.oublier(r)
        print("Conversation effacée.")
        continue
    debut = time.perf_counter()
    reponse, sources = repondre(question)
    memoire.ajouter_echange(r, question, reponse)
    print(f"\n{reponse}")
    if sources:
        print("\nSources consultées :")
        for s in sources:
            print(f"  - {s}")
    print(f"\n({time.perf_counter() - debut:.1f} s)")
    note = input("Votre avis (+ / - / Entrée pour passer) : ").strip()
    if note in ("+", "-"):
        with open("data/feedback.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"date": datetime.now().isoformat(timespec="seconds"), "question": question,
                                "reponse": reponse, "avis": note}, ensure_ascii=False) + "\n")
