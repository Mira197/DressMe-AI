"""Generate and display a CLIP embedding for a test image."""

import argparse

from ai.vision.image_encoder import encode_image


def main() -> None:
    parser = argparse.ArgumentParser(description="Test CLIP image embedding generation.")
    parser.add_argument("image_path", help="Path to the image to encode")
    args = parser.parse_args()

    embedding = encode_image(args.image_path)
    print(f"Dimension embedding: {len(embedding)}")
    print(f"5 premières valeurs: {embedding[:5]}")
    print("✅ CLIP image embedding generated successfully")


if __name__ == "__main__":
    main()
