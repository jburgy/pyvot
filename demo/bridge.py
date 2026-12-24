"""Serve pyvot's ASGI app inside Pyodide, one request at a time."""

import json
from sqlite3 import Row, connect
from urllib.parse import urlsplit

from pyvot import main


async def _connect():
    # FastAPI runs sync dependencies in a thread pool, and Pyodide has no threads.
    conn = connect("elections.db")
    conn.row_factory = Row
    try:
        yield conn
    finally:
        conn.close()


main.app.dependency_overrides[main._connect] = _connect


async def handle(method: str, url: str, headers: str, body, root_path: str):
    parts = urlsplit(url)
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": parts.scheme,
        "path": parts.path,
        "raw_path": parts.path.encode(),
        "root_path": root_path,
        "query_string": parts.query.encode(),
        "headers": [
            (key.lower().encode("latin-1"), value.encode("latin-1"))
            for key, value in json.loads(headers)
        ],
        "server": (parts.hostname, parts.port or 443),
        "client": None,
    }
    pending = [
        {
            "type": "http.request",
            "body": bytes(body.to_py()) if body else b"",
            "more_body": False,
        }
    ]

    async def receive():
        return pending.pop() if pending else {"type": "http.disconnect"}

    status, response_headers, chunks = 500, [], []

    async def send(message):
        nonlocal status, response_headers
        if message["type"] == "http.response.start":
            status = message["status"]
            response_headers = [
                [key.decode("latin-1"), value.decode("latin-1")]
                for key, value in message.get("headers", [])
            ]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await main.app(scope, receive, send)
    return json.dumps({"status": status, "headers": response_headers}), b"".join(chunks)
