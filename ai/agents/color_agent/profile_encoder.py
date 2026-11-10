from sentence_transformers import SentenceTransformer


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EXPECTED_EMBEDDING_DIMENSION = 384

_model = None


def get_model():
    global _model

    if _model is None:
        _model = SentenceTransformer(MODEL_NAME)

    return _model


def build_profile_text(row: dict) -> str:
    """Build profile text from an already-cleaned BO3 row."""
    return (
        f"skin tone: {row['skin_tone']}; "
        f"undertone: {row['undertone']}; "
        f"hair color: {row['hair_color']}; "
        f"eye color: {row['eye_color']}; "
        f"style preference: {row['style_preference']}"
    )


def encode_profile(row: dict) -> list[float]:
    model = get_model()

    text = build_profile_text(row)

    embedding = model.encode(
        text,
        normalize_embeddings=True
    )

    vector = embedding.tolist()
    if len(vector) != EXPECTED_EMBEDDING_DIMENSION:
        raise ValueError(
            "Unexpected profile embedding dimension: "
            f"{len(vector)} (expected {EXPECTED_EMBEDDING_DIMENSION})"
        )

    return vector