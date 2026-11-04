"""Validation script for BO2 Step 2: User Profile, Balanced Ingestion & Vector Retrieval."""

import sys
from pprint import pprint

from ai.stylist_bo2.profile_bo2 import load_profile_bo2
from ai.stylist_bo2.ingestion_bo2 import (
    run_ingestion_bo2,
    get_collection_category_distribution_bo2,
    COLLECTION_NAME
)
from ai.stylist_bo2.retrieval_bo2 import search_garments_bo2
from ai.rag.qdrant_client import qdrant_client


def main():
    print("=" * 60)
    print("TEST 1: Validating Synthetic User Profile (BO2)")
    print("=" * 60)
    profile = load_profile_bo2()
    print(f"Profile Loaded: {profile.name} ({profile.gender})")
    print(f"Style DNA: {profile.style_dna}")
    print(f"Preferred Colors: {profile.preferred_colors}")
    print(f"Disliked Colors: {profile.disliked_colors}")
    print(f"Preferred Occasions: {profile.preferred_occasions}")
    assert profile.name == "Nour", "Profile name should be Nour"
    print("User profile validation PASSED.\n")

    print("=" * 60)
    print("TEST 2: Running Balanced Dataset Ingestion into Qdrant")
    print("=" * 60)
    # Check collections before
    colls_before = [c.name for c in qdrant_client.get_collections().collections]
    print(f"Collections before ingestion: {colls_before}")
    assert "bo3_color_profiles" in colls_before, "Existing bo3 collection must be present"

    category_counts = run_ingestion_bo2(batch_size=16)
    print(f"\nIngested Category Distribution: {category_counts}")

    # Check collections after
    colls_after = [c.name for c in qdrant_client.get_collections().collections]
    print(f"Collections after ingestion: {colls_after}")
    assert "bo3_color_profiles" in colls_after, "Existing bo3 collection must remain untouched"
    assert COLLECTION_NAME in colls_after, f"{COLLECTION_NAME} must be created"

    # Get collection info
    col_info = qdrant_client.get_collection(COLLECTION_NAME)
    indexed_count = col_info.points_count
    print(f"\nTotal points indexed in '{COLLECTION_NAME}': {indexed_count}")
    print(f"Vector size: {col_info.config.params.vectors.size}")
    print(f"Distance: {col_info.config.params.vectors.distance}")
    assert indexed_count >= 450, f"Expected at least 450 items, got {indexed_count}"

    distribution = get_collection_category_distribution_bo2()
    print(f"Verified category distribution in Qdrant: {distribution}")

    print("=" * 60)
    print("TEST 3: Multimodal Similarity & Filtered Search")
    print("=" * 60)
    test_queries = [
        {"query": "beige blazer", "category": "outerwear"},
        {"query": "classic blue denim jeans", "category": "bottoms"},
        {"query": "white casual sneakers", "category": "footwear"},
        {"query": "chic handbag", "category": "accessories"},
    ]

    for tq in test_queries:
        print(f"\nSearching for: '{tq['query']}' (filter category='{tq['category']}')")
        hits = search_garments_bo2(
            query_text=tq["query"],
            category=tq["category"],
            limit=2
        )
        for i, hit in enumerate(hits, 1):
            print(f"  {i}. [{hit['garment_id']}] {hit['name']} | Category: {hit['category']} | Color: {hit['color']} | Score: {hit['score']}")
        assert len(hits) > 0, f"Expected at least 1 hit for query '{tq['query']}'"

    print("\n" + "=" * 60)
    print("ALL STEP 2 VALIDATION TESTS PASSED SUCCESSFULLY!")
    print("=" * 60)


if __name__ == "__main__":
    main()
