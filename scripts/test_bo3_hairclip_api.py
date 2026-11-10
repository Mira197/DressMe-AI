"""Check the configured HairCLIP service with an explicitly supplied image."""
import argparse
import base64
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from ai.agents.color_agent.tools.bo3_hairclip_client import generate_hair_color_preview


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path, help="Path to a test portrait")
    parser.add_argument("--color", default="honey blonde")
    args = parser.parse_args()
    load_dotenv()
    url = os.getenv("BO3_HAIRCLIP_API_URL", "").strip().rstrip("/")
    if not url:
        raise SystemExit("HairCLIP API URL is not configured")
    try:
        health = httpx.get(f"{url}/health", timeout=10, follow_redirects=True)
        health.raise_for_status()
    except httpx.HTTPError as error:
        raise SystemExit(f"HairCLIP health check failed ({type(error).__name__})") from error
    print("HAIRCLIP API URL ....... OK")
    print("HEALTH HTTP STATUS .....", health.status_code)
    result = generate_hair_color_preview(args.image.read_bytes(), args.color)
    print("HTTP STATUS ............", result.get("http_status", "unavailable"))
    print("SUCCESS ................", "YES" if result["success"] else "NO")
    print("REQUESTED COLOR ........", args.color)
    print("IMAGE RECEIVED .........", "YES" if result["image_base64"] else "NO")
    print("BASE64 SIZE ............", len(result["image_base64"] or ""))
    if not result["success"]:
        raise SystemExit(result["error"])
    output = Path("output/bo3_hairclip_test.png")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(base64.b64decode(result["image_base64"], validate=True))
    print("SAVED ..................", output)


if __name__ == "__main__":
    main()
