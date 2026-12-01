"""Run the five-request Lab 16 demo, either over Compose or in process."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def demo(send):
    status, body = send("POST", "/recommend", {
        "query": "Потрібен вступ до участі акумуляторів у частотному резерві",
        "topic": "storage",
    })
    assert status == 200 and body["status"] == "ok"
    assert body["items"][0]["path"]["document"] == body["items"][0]["id"]
    yield "Hybrid recommendations with graph evidence", status, body

    status, body = send("POST", "/recommend", {"topic": "renewables", "top_k": 3})
    assert status == 200 and body["status"] == "ok"
    assert "doc13_solar_forecasting" in {item["id"] for item in body["items"]}
    yield "New user chooses a topic without history", status, body

    status, body = send("GET", "/hub/generation", None)
    assert status == 200 and "Lab 12 demo data" in body[0]["text"]
    yield "Read the Hub's modeled dispatch total", status, body

    status, body = send("POST", "/recommend", {"query": "Які дерева цвітуть у ботанічному саду?"})
    assert status == 200 and body["status"] == "unknown" and not body["items"]
    yield "Out-of-domain request: abstain", status, body

    status, body = send("GET", "/sources/doc04_n_minus_one_criterion", None)
    assert status == 404 and body == {"detail": "Source unavailable"}
    yield "Simulated unauthorized request to a restricted demo source", status, body


def http_send(base, method, path, payload):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def run(send):
    for number, (label, status, body) in enumerate(demo(send), 1):
        print(json.dumps({"case": number, "label": label, "status": status, "response": body}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8016")
    parser.add_argument("--in-process", action="store_true")
    args = parser.parse_args()
    if args.in_process:
        from fastapi.testclient import TestClient

        from src.reco.api import app

        with TestClient(app) as client:
            def send(method, path, payload):
                response = client.request(method, path, json=payload)
                return response.status_code, response.json()

            run(send)
    else:
        run(lambda method, path, payload: http_send(args.url, method, path, payload))


if __name__ == "__main__":
    main()
