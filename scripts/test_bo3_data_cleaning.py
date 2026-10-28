"""Test the canonical BO3 data cleaning flow."""

from ai.agents.color_agent.data_cleaning import clean_bo3_row


if __name__ == "__main__":
    raw_row = {
        "id": 1,
        "gender": " Female ",
        "age_group": " Adult ",
        "skin_tone": " Medium ",
        "undertone": " Warm ",
        "hair_color": " BLACK ",
        "eye_color": " Brown ",
        "style_preference": " Casual ",
        "recommended_colors": " Camel, MUSTARD, olive ",
        "skin_tone_description": " Medium warm skin ",
        "image_original": "unchanged",
    }
    clean_row = clean_bo3_row(raw_row)

    expected = {
        "gender": "female",
        "age_group": "adult",
        "skin_tone": "medium",
        "undertone": "warm",
        "hair_color": "black",
        "eye_color": "brown",
        "style_preference": "casual",
        "recommended_colors": ["camel", "mustard", "olive"],
    }
    for key, value in expected.items():
        assert clean_row[key] == value, f"{key}: {clean_row[key]!r} != {value!r}"
    assert clean_row["image_original"] == raw_row["image_original"]
    print("BO3 data cleaning test: SUCCESS")
    print(clean_row)
