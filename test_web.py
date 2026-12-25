import json
import os
import secrets

import httpx


def verify():
    with httpx.Client(
        base_url=os.getenv("BASE", "http://127.0.0.1:8000"), trust_env=False
    ) as c:
        assert "Twiggy" in c.get("/").text
        credentials = {
            "email": secrets.token_hex(10) + "@example.org",
            "password": secrets.token_hex(10),
        }
        assert c.post("/api/signup", json=credentials).is_success
        c.headers["authorization"] = (
            "Bearer " + c.post("/api/login", json=credentials).json()["token"]
        )

        def chat(t):
            events = [
                json.loads(line)
                for line in c.post("/api/stream", json={"text": t}).text.splitlines()
            ]
            print("".join(e.get("word", "") for e in events))
            return events[-1]["kind"]

        assert chat("Something spicy under ₹300") == "preview"
        assert chat("make it 10") == "blocked"
        assert chat("yes") == "clarify"
        # A new dish can no longer discard an existing cart or lift a stated limit.
        assert chat("masala dosa") == "blocked"
        assert chat("clear cart") == "clear"
        assert c.post("/api/new", json={}).is_success
        assert chat("masala dosa") == "preview"
        assert chat("make it two") == "preview"
        assert chat("yes") == "placed"
        assert chat("track") == "status"
        assert chat("cancel") == "status"


if __name__ == "__main__":
    verify()
