"""Run all checks against disposable local state. No model calls or weather lookup."""

import argparse
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", action="store_true")
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parent)
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Use .twiggy312/bin/python")
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = dict(
            os.environ,
            BASE=base,
            PORT=str(port),
            DB=str(Path(tmp) / "verify.db"),
            AI_PROVIDER="fallback",
            GEMINI_API_KEY="",
            DEV_DASHBOARD_KEY=secrets.token_urlsafe(32),
            WEATHER_ENABLED="false",
        )

        def run(script):
            subprocess.run([sys.executable, script], env=env, check=True)

        run("test_safety.py")
        server = subprocess.Popen(["sh", "start.sh"], env=env)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Server failed to start")
                try:
                    health = (
                        httpx.get(base + "/health", trust_env=False, timeout=2)
                        .raise_for_status()
                        .json()
                    )
                    assert health == dict(ok=True, dishes=3000, restaurants=120)
                    print("Health check passed.", flush=True)
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Health check timed out")
            for script in ["test_mcp.py", "test_web.py", "evaluate.py"]:
                run(script)
            if args.browser:
                run("test_browser.py")
        finally:
            server.terminate()
            server.wait(timeout=12)


if __name__ == "__main__":
    main()
