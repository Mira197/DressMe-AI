from ai.rag.qdrant_client import qdrant_client


try:
    collections = qdrant_client.get_collections()

    print("✅ Connexion Qdrant réussie")
    print(collections)

except Exception as e:
    print("❌ Erreur Qdrant")
    print(e)