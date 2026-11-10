from datasets import load_dataset


DATASET_NAME = "lihicarmeli/fashion-stylist-multimodal-v2"


def load_bo3_dataset():
    dataset = load_dataset(DATASET_NAME, split="train")

    useful_columns = [
        "id",
        "gender",
        "age_group",
        "skin_tone",
        "undertone",
        "style_preference",
        "recommended_colors",
        "skin_tone_description",
        "hair_color",
        "eye_color",
        "image_original",
    ]

    return dataset.select_columns(useful_columns)