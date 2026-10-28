"""Explainable undertone estimation from RGB/LAB color properties."""


def analyze_undertone(rgb: list[int], lab: list[float]) -> dict[str, float | str]:
    """Estimate undertone and confidence from warm/cool chromatic balance."""
    red, green, blue = [float(value) for value in rgb]
    warm_score = (red - blue) / 255 + (float(lab[2]) - 128) / 128
    if warm_score > 0.16:
        undertone = "warm"
    elif warm_score < -0.16:
        undertone = "cool"
    else:
        undertone = "neutral"
    confidence = min(1.0, max(0.0, abs(warm_score) / 0.32))
    if undertone == "neutral":
        confidence = min(1.0, 1.0 - abs(warm_score) / 0.16)
    return {"undertone": undertone, "confidence": round(confidence, 3)}
