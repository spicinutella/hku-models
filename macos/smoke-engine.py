"""Exercise the shipped engine offline in a relocated, disposable copy of the app."""
import asyncio
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


async def list_tools(engine, env):
    # Speak the MCP wire protocol directly so testing does not depend on an installed SDK.
    child = await asyncio.create_subprocess_exec(
        str(engine), "mcp", env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        async def send(message):
            child.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
            await child.stdin.drain()

        await send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05",
                    "capabilities": {}, "clientInfo": {"name": "smoke-test", "version": "1"}}})
        first = json.loads(await asyncio.wait_for(child.stdout.readline(), 10))
        assert first["id"] == 1 and "serverInfo" in first["result"], first
        await send({"method": "notifications/initialized"})
        await send({"id": 2, "method": "tools/list", "params": {}})
        second = json.loads(await asyncio.wait_for(child.stdout.readline(), 10))
        assert {tool["name"] for tool in second["result"]["tools"]} == {"ask_hku", "generate_hku_image"}
        child.stdin.close()
        await asyncio.wait_for(child.wait(), 5)
        errors = (await child.stderr.read()).decode()
        assert child.returncode == 0 and "Traceback" not in errors, errors
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()


def check_server(engine, env):
    # Use an ephemeral port in the disposable engine so an existing adapter can keep running.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (engine.parent / "_internal" / "port.txt").write_text(f"{port}\n")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    origin = f"http://127.0.0.1:{port}"
    child = subprocess.Popen([engine, "serve"], env=env, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 10
        while True:
            if child.poll() is not None:
                raise RuntimeError(child.stderr.read())
            try:
                with opener.open(origin + "/healthz", timeout=1) as response:
                    assert json.load(response)["service"] == "hku-staff-adapter"
                break
            except urllib.error.URLError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        try:
            opener.open(origin + "/v1/models", timeout=2)
            raise AssertionError("Unauthenticated model list was accepted")
        except urllib.error.HTTPError as error:
            assert error.code == 401
        request = urllib.request.Request(origin + "/v1/models",
                    headers={"Authorization": "Bearer " + env["PROXY_API_KEY"]})
        with opener.open(request, timeout=2) as response:
            assert len(json.load(response)["data"]) == 6
    finally:
        child.terminate()
        child.wait(timeout=5)


def check(app):
    with tempfile.TemporaryDirectory(prefix="hku-bundle-smoke-") as temporary:
        root = Path(temporary)
        moved = root / "Moved HKU Models.app"
        shutil.copytree(app, moved, symlinks=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", moved], check=True)
        engine = moved / "Contents/Resources/engine/hku-engine"
        native = moved / "Contents/MacOS/HKUModels"
        # The isolated home and test token keep this check independent of real user settings and HKU.
        env = {"HOME": str(root), "PATH": "/usr/bin:/bin", "PROXY_API_KEY": "offline-smoke-token"}
        subprocess.run([engine, "configure", native], check=True, env=env)
        settings = root / ".workbuddy-ai"
        assert len(json.loads((settings / "models.json").read_text())) == 4
        connector = json.loads((settings / "mcp.json").read_text())["mcpServers"]["hku-staff"]
        assert connector["command"] == str(native) and connector["args"] == ["--mcp"]
        asyncio.run(list_tools(engine, env))
        check_server(engine, env)
    print("Passed relocated configuration, MCP discovery and authenticated loopback checks.")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
