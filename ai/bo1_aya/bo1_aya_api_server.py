"""Launch the gated BO1 development API on loopback only."""

from __future__ import annotations

import uvicorn

from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_env import load_bo1_root_env


def main() -> None:
    load_bo1_root_env()
    uvicorn.run(create_app(), host="127.0.0.1", port=8761, workers=1, access_log=False)


if __name__ == "__main__":
    main()
