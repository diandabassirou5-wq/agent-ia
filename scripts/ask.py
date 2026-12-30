"""Questions sur les documents : python -m scripts.ask"""
from app.rag import interroger

print("Posez votre question (ligne vide pour quitter).")
while question := input("\n> ").strip():
    reponse, sources = interroger(question)
    print(f"\n{reponse}\n\nSources consultées :")
    for s in sources:
        print(f"  - {s}")
