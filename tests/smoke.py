import argparse
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")

    def request(self, path, method="GET", expected=200, token=None, data=None):
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = None
        if data is not None:
            payload = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, payload, headers, method=method)
        try:
            response = urllib.request.urlopen(request, timeout=8)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            if response.status != expected:
                raise RuntimeError(f"{method} {path}: ожидался HTTP {expected}, получен {response.status}")
            content = response.read()
            if content and "json" in response.headers.get("Content-Type", ""):
                return json.loads(content)
            return content

    def wait(self, operation, predicate, timeout=75):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                result = operation()
                if predicate(result):
                    return result
            except (OSError, RuntimeError):
                if time.monotonic() + 1 >= deadline:
                    raise
            time.sleep(1)
        raise TimeoutError("Стенд не достиг ожидаемого состояния")

    def login(self, username):
        return self.request("/api/login", "POST", data={
            "username": username, "password": os.environ[f"{username.upper()}_PASSWORD"]
        })["token"]


def load_passwords():
    path = Path(__file__).resolve().parents[1] / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            key, _, value = line.partition("=")
            if key in {"USER_PASSWORD", "OPERATOR_PASSWORD"}:
                os.environ.setdefault(key, value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--version")
    parser.add_argument("--category", choices=("network", "software"), default="network")
    parser.add_argument("--queue", default="network")
    parser.add_argument("--priority", default="high")
    args = parser.parse_args()
    load_passwords()
    client = Client(args.url)
    ready = client.wait(lambda: client.request("/api/health/ready"),
                        lambda result: not args.version or result["version"] == args.version)
    assert "Служба поддержки" in client.request("/").decode()
    client.request("/api/tickets", expected=401)
    client.request("/api/login", "POST", expected=401, data={"username": "user", "password": "invalid-login"})
    user = client.login("user")
    operator = client.login("operator")
    title = {"network": "Сеть недоступна всему отделу", "software": "ПО недоступно всему отделу"}[args.category]
    case = {"title": title,
            "description": "Сквозная проверка маршрутизации заявки.",
            "category": args.category, "impact": "department"}
    client.request("/api/tickets", "POST", expected=403, token=operator, data=case)
    client.request("/api/tickets", "POST", expected=422, token=user, data={**case, "impact": "unsupported"})
    created = client.request("/api/tickets", "POST", expected=201, token=user, data=case)
    path = f"/api/tickets/{created['id']}"
    ticket = client.wait(lambda: client.request(path, token=user), lambda result: result["status"] == "queued")
    assert (ticket["queue"], ticket["priority"]) == (args.queue, args.priority), ticket
    assert created["id"] in [item["id"] for item in client.request("/api/tickets", token=operator)]
    client.request(path, "PATCH", expected=403, token=user, data={"status": "in_progress"})
    client.request(path, "PATCH", expected=409, token=operator, data={"status": "closed"})
    client.request(path, "PATCH", token=operator, data={"status": "in_progress"})
    client.request(path, "PATCH", token=operator, data={"status": "closed"})
    ticket = client.request(path, token=user)
    assert ticket["status"] == "closed" and ticket["operator"] == "operator"
    assert [event["action"] for event in ticket["events"]] == ["created", "routed", "in_progress", "closed"]
    client.request("/api/session", "DELETE", expected=204, token=user)
    client.request("/api/session", "DELETE", expected=204, token=operator)
    client.request("/api/me", expected=401, token=user)
    print(f"PASS version={ready['version']} ticket={ticket['id']} queue={ticket['queue']} priority={ticket['priority']} status={ticket['status']} events={len(ticket['events'])}")


if __name__ == "__main__":
    main()
