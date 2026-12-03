#!/usr/bin/env python3
"""Exercise the SSH/App Server router in an ephemeral chat."""

import json
from pathlib import Path
import subprocess
import socket
import sys
import tempfile

from websockets.sync.client import unix_connect

HOME = Path.home()
SCRATCH = HOME / "codex-vm-routing-scratch"


def probe(launcher):
    client, child = socket.socketpair()
    connection = subprocess.Popen(launcher, stdin=child, stdout=child)
    child.close()
    ws = unix_connect(sock=client, proxy=None, max_size=32 * 1024 * 1024)

    def send(message):
        ws.send(json.dumps(message))

    def read():
        return json.loads(ws.recv(timeout=75))

    sequence = 0
    def request(method, params):
        nonlocal sequence
        sequence += 1
        send({"id": sequence, "method": method, "params": params})
        while True:
            msg = read()
            if msg.get("id") == sequence:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']['message']}")
                return msg["result"]

    try:
        request("initialize", {"clientInfo": {"name": "remote-executor-probe", "version": "1"}})
        send({"method": "initialized"})
        thread = request("thread/start", {"cwd": str(SCRATCH), "ephemeral": True})["thread"]["id"]
        print("App Server proxy opened a guest-backed chat.", flush=True)
        with tempfile.TemporaryDirectory(prefix=".desktop-routing-probe-", dir=SCRATCH) as folder:
            results = []
            for index, prefix in enumerate(("", "On this computer, ", "")):
                receipt = Path(folder) / str(index)
                turn = request("turn/start", {
                    "threadId": thread, "cwd": str(SCRATCH),
                    "input": [{"type": "text", "text": f"{prefix}use the native shell to run only hostname > {receipt}. Do not use SSH or MCP for this command."}],
                })["turn"]["id"]
                diagnostic = []
                while True:
                    event = read()
                    params = event.get("params", {})
                    if event.get("method") == "item/completed" and params.get("turnId") == turn:
                        item = params.get("item", {})
                        if item.get("type") == "agentMessage":
                            diagnostic.append(item.get("text"))
                        elif item.get("type") == "commandExecution":
                            diagnostic.append(json.dumps({key: item.get(key) for key in ("command", "status", "exitCode", "aggregatedOutput")}))
                    if event.get("method") == "turn/completed" and params.get("turn", {}).get("id") == turn:
                        if not receipt.is_file():
                            raise RuntimeError("; ".join(diagnostic) or str(params["turn"]))
                        results.append(receipt.read_text().strip())
                        print(f"Turn {index + 1}: {results[-1]}", flush=True)
                        break
            local = subprocess.check_output(["hostname"], text=True).strip()
            assert results[0].startswith("a-") and results[0] == results[2] and results[1] == local, results
        turn = request("turn/start", {
            "threadId": thread, "cwd": str(SCRATCH),
            "input": [{"type": "text", "text": "Go open up Chrome on Computer B. Use the remote_browser MCP and open a blank tab. Do not share any tab titles."}],
        })["turn"]["id"]
        browsed = False
        while True:
            event = read()
            params = event.get("params", {})
            if event.get("method") == "item/completed" and params.get("turnId") == turn:
                item = params.get("item", {})
                if item.get("type") == "mcpToolCall" and item.get("server") == "remote_browser" and item.get("status") == "completed":
                    browsed = True
            if event.get("method") == "turn/completed" and params.get("turn", {}).get("id") == turn:
                assert browsed, "Remote browser MCP call did not complete."
                print("Chromium MCP ran inside the same Computer B guest.", flush=True)
                break
    finally:
        ws.close()
        if connection.poll() is None:
            connection.terminate()
        connection.wait(timeout=10)


if __name__ == "__main__":
    probe(sys.argv[1:])
