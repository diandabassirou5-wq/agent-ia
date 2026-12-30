"""Évaluation : python -m scripts.evaluer   (questions dans data/evaluation.csv)"""
import csv
import time
import unicodedata

from app.agent import construire_agent


def normaliser(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower().replace("’", "'"))
    return "".join(c for c in texte if not unicodedata.combining(c))


def correct(reponse: str, attendu: str) -> bool:
    """| sépare les éléments obligatoires ; / sépare les variantes acceptées."""
    r = normaliser(reponse)
    return all(any(normaliser(v).strip() in r for v in bloc.split("/") if v.strip())
               for bloc in attendu.split("|"))


with open("data/evaluation.csv", encoding="utf-8-sig", newline="") as f:
    cas = [l for l in csv.DictReader(f, delimiter=";") if (l["attendu"] or "").strip()]

agent = construire_agent()
resultats = []
for i, c in enumerate(cas, 1):
    debut = time.perf_counter()
    try:
        etat = agent.invoke({"messages": [("user", c["question"])]}, {"recursion_limit": 10})
        reponse = etat["messages"][-1].content
        verdict = "OK" if correct(reponse, c["attendu"]) else "ECHEC"
    except Exception as e:
        reponse, verdict = f"Erreur : {e}", "ERREUR"
    print(f"{i}/{len(cas)} [{verdict}] {c['question']}")
    resultats.append({**c, "verdict": verdict, "duree_s": round(time.perf_counter() - debut, 1),
                      "reponse": reponse})

if resultats:
    with open("data/resultats.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(resultats[0]), delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(resultats)
    reussis = sum(r["verdict"] == "OK" for r in resultats)
    print(f"\nScore : {reussis}/{len(resultats)}. Détails dans data/resultats.csv")
else:
    print("Aucune question avec réponse attendue dans data/evaluation.csv")
