from ai.agents.color_agent.data_cleaning import clean_bo3_row
from ai.agents.color_agent.dataset_loader import load_bo3_dataset
from ai.agents.color_agent.profile_encoder import (
    build_profile_text,
    encode_profile,
)


dataset = load_bo3_dataset()

row = clean_bo3_row(dataset[0])

text = build_profile_text(row)
embedding = encode_profile(row)

print("Profile text:")
print(text)

print("\nEmbedding dimension:")
print(len(embedding))

print("\nFirst 5 values:")
print(embedding[:5])

print("\nRecommended colors:")
print(row["recommended_colors"])

print("\n✅ BO3 profile embedding generated successfully")