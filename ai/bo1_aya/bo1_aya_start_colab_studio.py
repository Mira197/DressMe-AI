"""Interactive BO1 remote-GPU launcher. Secrets stay in process memory, not files/CLI."""
from __future__ import annotations

import argparse
from getpass import getpass
import os
import socket

from ai.bo1_aya.bo1_aya_3d_remote_service import BO1RemoteStudioService
from ai.bo1_aya.bo1_aya_env import load_bo1_root_env


def backend_port_in_use() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(.5)
        return probe.connect_ex(("127.0.0.1", 8761)) == 0


def configure_remote(url: str, token: str) -> dict:
    """Configure only this process, then verify real authenticated GPU readiness."""
    os.environ["BO1_3D_MODE"] = "remote"
    os.environ["BO1_3D_REMOTE_URL"] = url.strip().rstrip("/")
    os.environ["BO1_3D_REMOTE_TOKEN"] = token
    service = BO1RemoteStudioService()
    try:
        return service.public_status()
    finally:
        service.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Activate the existing BO1 backend with an authenticated Colab GPU")
    parser.add_argument("--url", help="Temporary HTTPS tunnel origin; no token in this argument")
    parser.add_argument("--prompt-token", action="store_true", help="Ask for the matching secret even if a token is already configured")
    parser.add_argument("--check-only", action="store_true", help="Verify the GPU service without starting/restarting the backend")
    args = parser.parse_args(argv)
    if not args.check_only and backend_port_in_use():
        print("BO1 port 8761 is already in use. Stop your existing backend with Ctrl+C, then rerun this launcher. No process was stopped automatically.")
        return 2
    load_bo1_root_env()
    try:
        url = args.url or os.environ.get("BO1_3D_REMOTE_URL") or input("Temporary Colab HTTPS URL: ").strip()
        token = None if args.prompt_token else os.environ.get("BO1_3D_REMOTE_TOKEN")
        token = token or getpass("Matching Colab API token (hidden): ")
    except (EOFError, KeyboardInterrupt):
        print("Configuration cancelled. No backend was started.")
        return 2
    status = configure_remote(url, token)
    if not status["available"]:
        print("Colab GPU is not ready. No backend was started:")
        for item in status["missing"]:
            print("- " + item)
        return 2
    print("Authenticated Colab V5 GPU readiness verified; checkpoint matches the existing BO1 export.")
    if args.check_only:
        print("Check only: the running backend was not reconfigured. Run without --check-only after stopping the old backend to activate remote mode.")
        return 0
    os.environ.setdefault("BO1_ENABLE_DEV_API", "1")
    from ai.bo1_aya.bo1_aya_api_server import main as start_backend
    # Existing .env/key/model configuration is preserved by the normal entry point.
    start_backend()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
