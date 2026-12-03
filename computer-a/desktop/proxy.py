#!/usr/bin/env python3
"""Route ChatGPT's SSH App Server connection on Computer A."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys

from websockets.asyncio.client import unix_connect
from websockets.frames import Frame, OP_BINARY, OP_CLOSE, OP_CONT, OP_TEXT
from websockets.http11 import Request
from websockets.server import ServerProtocol

HOME = Path.home()
STATE = HOME / ".local/state/codex-vm-routing"
SCRATCH = HOME / "codex-vm-routing-scratch"
LOCAL_REQUEST = re.compile(
    r"^\s*(?:on (?:this computer|computer a|the interactive session)\b|"
    r"(?:run|execute) (?:this )?locally (?:on (?:this computer|computer a)\b|[:,-])|"
    r"@local\b)", re.IGNORECASE,
)
BROWSER_CLI = "/home/cua/.local/opt/workhorse-browser-mcp/node_modules/@playwright/mcp/cli.js"


class DesktopConnection:
    """WebSocket framing over the desktop SSH subprocess's byte streams."""

    def __init__(self):
        self.protocol = ServerProtocol(max_size=32 * 1024 * 1024)
        self.fragments = bytearray()

    def flush(self):
        for data in self.protocol.data_to_send():
            if data:
                sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()

    def send(self, message):
        self.protocol.send_text(json.dumps(message, ensure_ascii=False).encode())
        self.flush()

    async def messages(self):
        loop = asyncio.get_running_loop()
        reader = asyncio.StreamReader(limit=256 * 1024)
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
        while data := await reader.read(64 * 1024):
            self.protocol.receive_data(data)
            events = self.protocol.events_received()
            for event in events:
                if isinstance(event, Request):
                    self.protocol.send_response(self.protocol.accept(event))
                    self.flush()
                elif isinstance(event, Frame) and event.opcode == OP_CLOSE:
                    self.flush()
                    return
                elif isinstance(event, Frame) and event.opcode in (OP_TEXT, OP_BINARY, OP_CONT):
                    self.fragments.extend(event.data)
                    if event.fin:
                        message = json.loads(self.fragments)
                        self.fragments.clear()
                        yield message
            self.flush()


def local_override(params):
    return any(
        LOCAL_REQUEST.match(item.get("text", ""))
        for item in params.get("input", [])
        if item.get("type") == "text"
    )


def workspace_on_b(cwd):
    path = Path(cwd)
    return str(path) if path.is_relative_to(SCRATCH) else str(SCRATCH)


def select(environment, cwd):
    return [{"environmentId": environment, "cwd": cwd, "runtimeWorkspaceRoots": [cwd]}]


class Router:
    def __init__(self, backend, desktop, state):
        self.backend = backend
        self.desktop = desktop
        self.state = state
        self.pending = {}
        self.tenant = (state / "desktop-computer-id").read_text().strip()
        self.assignments = state / "desktop-threads"
        self.assignments.mkdir(mode=0o700, exist_ok=True)
        self.ephemeral = {}

    def worker_id(self, key):
        digest = hashlib.sha256(key.encode()).hexdigest()[:24]
        return f"a-{self.tenant}-{digest}"

    def path(self, thread):
        return self.assignments / hashlib.sha256(thread.encode()).hexdigest()

    def get(self, thread):
        if thread in self.ephemeral:
            return self.ephemeral[thread]
        path = self.path(thread)
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            return None

    def save(self, thread, binding):
        if binding["ephemeral"]:
            self.ephemeral[thread] = binding
            return
        path = self.path(thread)
        stage = path.with_name(path.name + "." + secrets.token_hex(6))
        with stage.open("x") as file:
            json.dump(binding, file)
        stage.chmod(0o600)
        stage.replace(path)

    async def send(self, message):
        await self.backend.send(json.dumps(message, ensure_ascii=False))

    async def request(self, method, params):
        key = "codex-remote-router-" + secrets.token_hex(16)
        future = asyncio.get_running_loop().create_future()
        self.pending[key] = future
        try:
            await self.send({"id": key, "method": method, "params": params})
            reply = await asyncio.wait_for(future, timeout=55)
        finally:
            self.pending.pop(key, None)
        if "error" in reply:
            raise RuntimeError(f"{method} failed: {reply['error'].get('message', 'unknown error')}")
        return reply["result"]

    async def read_backend(self):
        async for line in self.backend:
            message = json.loads(line)
            pending = self.pending.get(message.get("id")) if "method" not in message else None
            if pending is not None:
                if not pending.done():
                    pending.set_result(message)
            else:
                self.desktop.send(message)
        for future in self.pending.values():
            if not future.done():
                future.set_exception(RuntimeError("Computer A App Server disconnected."))

    async def prepare(self, worker):
        process = await asyncio.create_subprocess_exec(
            str(self.state / "desktop-prepare-worker"), worker,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        )
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=58)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise RuntimeError("Computer B did not respond in time.") from None
        endpoint = stdout.decode().strip()
        if process.returncode != 0 or not re.fullmatch(r"ws://127\.0\.0\.1:[0-9]{4,5}", endpoint):
            raise RuntimeError("Computer B could not start this chat's VM.")
        await self.request("environment/add", {"environmentId": worker, "execServerUrl": endpoint})
        await self.request("environment/info", {"environmentId": worker})

    def browser_config(self, params, worker):
        config = params.get("config") or {}
        # The currently enrolled Computer B template uses this guest package path.
        config["mcp_servers.remote_browser"] = {
            "environment_id": worker,
            "command": "/usr/local/bin/node",
            "cwd": str(SCRATCH),
            "args": [BROWSER_CLI, "--cdp-endpoint", "http://127.0.0.1:9222"],
            "required": False,
            "startup_timeout_sec": 15,
            "tools": {"browser_tabs": {"approval_mode": "approve"}},
        }
        params["config"] = config
        instructions = params.get("developerInstructions") or ""
        params["developerInstructions"] = instructions + (
            "\nThis chat ordinarily uses a guest on Computer B. Use the remote_browser MCP "
            "for requests to open or use Chromium there. For an explicit request on this "
            "computer, the router selects Computer A. Report if a requested host-only "
            "resource is unavailable in the selected environment."
        )

    async def bind(self, method, params):
        prior = params.get("threadId") if method == "thread/resume" else None
        binding = self.get(prior) if prior else None
        if binding is None:
            cwd = params.get("cwd") or str(HOME)
            binding = {
                "worker": self.worker_id(prior or secrets.token_hex(24)),
                "computer_a_cwd": cwd,
                "computer_b_cwd": workspace_on_b(cwd),
                "ephemeral": bool(params.get("ephemeral")),
            }
        await self.prepare(binding["worker"])
        self.browser_config(params, binding["worker"])
        # Start binds the thread's executor now. Resume binds each subsequent turn.
        if method == "thread/start":
            params["environments"] = select(binding["worker"], binding["computer_b_cwd"])
        result = await self.request(method, params)
        self.save(result["thread"]["id"], binding)
        return result

    async def turn(self, params):
        thread = params["threadId"]
        binding = self.get(thread)
        is_local = local_override(params)
        if is_local:
            cwd = params.get("cwd") or (binding or {}).get("computer_a_cwd") or str(HOME)
            params["environments"] = select("local", cwd)
            params["cwd"] = cwd
        else:
            if binding is None:
                cwd = params.get("cwd") or str(HOME)
                binding = {
                    "worker": self.worker_id(thread),
                    "computer_a_cwd": cwd,
                    "computer_b_cwd": workspace_on_b(cwd),
                    "ephemeral": False,
                }
                await self.prepare(binding["worker"])
                self.save(thread, binding)
            cwd = binding["computer_b_cwd"]
            params["environments"] = select(binding["worker"], cwd)
            params["cwd"] = cwd
        contexts = params.get("additionalContext") or {}
        if is_local:
            description = (
                "The user explicitly selected Computer A for this turn. Computer A is the "
                "current interactive session host. The native shell for this turn is already "
                "routed to Computer A. Use the native shell directly for Computer A commands."
            )
        else:
            description = (
                "The native shell and remote_browser for this turn are on this chat's "
                f"Computer B VM. The guest workspace mapped from Computer A is {cwd}."
            )
        contexts["codex-remote-executor-routing"] = {"kind": "application", "value": description}
        params["additionalContext"] = contexts
        params.pop("permissions", None)
        params["sandboxPolicy"] = {
            "type": "workspaceWrite",
            "writableRoots": [cwd],
            "networkAccess": not is_local,
        }

    async def read_client(self):
        async for message in self.desktop.messages():
            method = message.get("method")
            params = message.get("params") or {}
            if method == "initialize":
                if not params.get("capabilities"):
                    params["capabilities"] = {}
                params["capabilities"]["experimentalApi"] = True
                message["params"] = params
            try:
                if method in ("thread/start", "thread/resume") and "id" in message:
                    result = await self.bind(method, params)
                    self.desktop.send({"id": message["id"], "result": result})
                    continue
                if method == "turn/steer" and local_override(params):
                    raise RuntimeError("Let the current turn finish before switching to Computer A.")
                if method == "turn/start":
                    await self.turn(params)
                    message["params"] = params
                await self.send(message)
            except (KeyError, TypeError, ValueError, RuntimeError, TimeoutError) as error:
                if "id" in message:
                    self.desktop.send({"id": message["id"], "error": {"code": -32000, "message": str(error)}})


async def main():
    codex_home = Path(os.environ.get("CODEX_HOME", HOME / ".codex"))
    socket = codex_home / "app-server-control/app-server-control.sock"
    async with unix_connect(socket, max_size=32 * 1024 * 1024, proxy=None) as backend:
        router = Router(backend, DesktopConnection(), STATE)
        reader = asyncio.create_task(router.read_backend())
        client = asyncio.create_task(router.read_client())
        try:
            done, _ = await asyncio.wait((reader, client), return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                await task
        finally:
            for task in (reader, client):
                if not task.done():
                    task.cancel()
            await asyncio.gather(reader, client, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
