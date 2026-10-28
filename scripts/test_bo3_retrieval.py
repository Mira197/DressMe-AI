"""Test profile-vector and image-vector retrieval with dataset[0]."""

from ai.agents.color_agent.dataset_loader import load_bo3_dataset
from ai.agents.color_agent.data_cleaning import clean_bo3_row
from ai.agents.color_agent.qdrant_repository import search_by_image, search_by_profile


def print_results(title: str, results) -> None:
    print(f"\n{title}")
    for index, result in enumerate(results, start=1):
        payload = result.payload or {}
        print(
            f"{index}. score={result.score:.4f} "
            f"dataset_id={payload.get('dataset_id')} "
            f"skin_tone={payload.get('skin_tone')} "
            f"undertone={payload.get('undertone')} "
            f"hair_color={payload.get('hair_color')} "
            f"eye_color={payload.get('eye_color')} "
            f"recommended_colors={payload.get('recommended_colors')}"
        )


if __name__ == "__main__":
    row = clean_bo3_row(load_bo3_dataset()[0])
    print_results("Top 5 - recherche via profile_vector", search_by_profile(row, limit=5))
    print_results(
        "Top 5 - recherche via image_vector",
        search_by_image(row["image_original"], limit=5),
    )
