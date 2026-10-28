from ai.agents.color_agent.dataset_loader import load_bo3_dataset
from ai.agents.color_agent.data_cleaning import clean_bo3_row
from ai.agents.color_agent.qdrant_repository import search_by_profile


def main():
    dataset = load_bo3_dataset()

    # On prend un profil réel du dataset
    raw_row = dataset[0]

    # Même nettoyage que pendant l'ingestion
    clean_row = clean_bo3_row(raw_row)

    print("\n=== QUERY PROFILE ===")
    print("id:", clean_row["id"])
    print("skin_tone:", clean_row["skin_tone"])
    print("undertone:", clean_row["undertone"])
    print("hair_color:", clean_row["hair_color"])
    print("eye_color:", clean_row["eye_color"])
    print("style_preference:", clean_row["style_preference"])

    print("\n=== QDRANT TOP-5 ===")

    results = search_by_profile(
        clean_row,
        limit=5
    )

    for rank, result in enumerate(results, start=1):
        payload = result.payload or {}

        print(f"\n--- Rank {rank} ---")
        print("score:", round(float(result.score), 4))
        print("dataset_id:", payload.get("dataset_id"))
        print("skin_tone:", payload.get("skin_tone"))
        print("undertone:", payload.get("undertone"))
        print("hair_color:", payload.get("hair_color"))
        print("eye_color:", payload.get("eye_color"))
        print("style_preference:", payload.get("style_preference"))
        print(
            "recommended_colors:",
            payload.get("recommended_colors")
        )


if __name__ == "__main__":
    main()