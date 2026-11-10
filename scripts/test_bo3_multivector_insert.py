"""Insert dataset[0] into the BO3 multimodal collection."""

from ai.agents.color_agent.dataset_loader import load_bo3_dataset
from ai.agents.color_agent.data_cleaning import clean_bo3_row
from ai.agents.color_agent.image_profile_encoder import encode_image_profile
from ai.agents.color_agent.profile_encoder import encode_profile
from ai.agents.color_agent.qdrant_repository import (
    IMAGE_VECTOR_SIZE,
    PROFILE_VECTOR_SIZE,
    upsert_color_profile,
)


if __name__ == "__main__":
    row = clean_bo3_row(load_bo3_dataset()[0])
    image_vector = encode_image_profile(row["image_original"])
    profile_vector = encode_profile(row)

    if len(image_vector) != IMAGE_VECTOR_SIZE:
        raise ValueError(f"Expected image vector dimension {IMAGE_VECTOR_SIZE}")
    if len(profile_vector) != PROFILE_VECTOR_SIZE:
        raise ValueError(f"Expected profile vector dimension {PROFILE_VECTOR_SIZE}")

    upsert_color_profile(row)
    recommended_colors = [
        color.strip()
        for color in str(row["recommended_colors"]).split(",")
        if color.strip()
    ]

    print("SUCCESS: 1 profil BO3 multimodal insere dans Qdrant")
    print("Dataset ID:", row["id"])
    print("Dimensions: image_vector=512, profile_vector=384")
    print("Skin tone:", row["skin_tone"])
    print("Undertone:", row["undertone"])
    print("Recommended colors:", recommended_colors)
