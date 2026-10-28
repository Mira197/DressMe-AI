"""Batch-ingest the complete BO3 dataset into Qdrant."""

from tqdm import tqdm

from ai.agents.color_agent.data_cleaning import clean_bo3_row
from ai.agents.color_agent.dataset_loader import load_bo3_dataset
from ai.agents.color_agent.qdrant_repository import (
    build_color_profile_point,
    COLLECTION_NAME,
)
from ai.rag.qdrant_client import qdrant_client


BATCH_SIZE = 32


if __name__ == "__main__":
    dataset = load_bo3_dataset()
    total = len(dataset)
    success = 0
    errors = 0
    batch = []

    for index in tqdm(range(total), desc="Ingestion BO3"):
        try:
            raw_row = dataset[index]
            clean_row = clean_bo3_row(raw_row)
            batch.append(build_color_profile_point(clean_row))
            success += 1
        except Exception as error:
            errors += 1
            print(f"\nErreur ligne {index} (dataset_id={dataset[index]['id']}): {error}")

        if len(batch) >= BATCH_SIZE:
            qdrant_client.upsert(collection_name=COLLECTION_NAME, points=batch)
            batch = []

    if batch:
        qdrant_client.upsert(collection_name=COLLECTION_NAME, points=batch)

    print("\nRésumé ingestion BO3")
    print("Total:", total)
    print("Succès:", success)
    print("Erreurs:", errors)
