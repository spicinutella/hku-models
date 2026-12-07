"""Connect this user's copy of WorkBuddy to the local HKU Models app."""
import json
import os
import tempfile
from pathlib import Path

import gateway

URL_PATH = "/workbuddy/v1/chat/completions"
MODEL_URL = gateway.LOCAL_URL + URL_PATH
KNOWN_URLS = {base + path for base in (gateway.LOCAL_URL, "http://127.0.0.1:8765")
              for path in (URL_PATH, "/v1/chat/completions")}


def read_settings(path, default):
    # Keep the original bytes to detect concurrent edits before replacing a file.
    original = path.read_bytes() if path.exists() else None
    return original, json.loads(original) if original is not None else default


def write_settings(path, data, original):
    rendered = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
    if rendered == original:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(rendered)
            staged.flush()
            os.fsync(staged.fileno())
            if (path.read_bytes() if path.exists() else None) != original:
                raise SystemExit("WorkBuddy settings changed during setup. Quit WorkBuddy and try again.")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def same_connector(entry, launcher):
    # Allow relocation of this app and upgrade of the original project-based connector.
    if not isinstance(entry, dict) or not isinstance(entry.get("command"), str):
        return False
    path = Path(entry["command"])
    args = entry.get("args", [])
    native = args == ["--mcp"] and (path == launcher or path.parts[-4:] == (
        "HKU Models.app", "Contents", "MacOS", "HKUModels"))
    legacy = (path.parts[-3:] == (".venv-hku6", "bin", "python") and
              args == [str(path.parents[2] / "hku6" / "connector.py")])
    return native or legacy


def configure(launcher):
    # Only the generated loopback token enters WorkBuddy. HKU keys stay in Keychain.
    token = gateway.setting("PROXY_API_KEY")
    if not token:
        raise SystemExit("Open HKU Models and save your subscription key before setup.")
    if not launcher.is_absolute() or not launcher.is_file() or launcher.name != "HKUModels":
        raise SystemExit("Move HKU Models to Applications, open it there, and retry setup.")
    directory = Path.home() / ".workbuddy-ai"
    try:
        directory.mkdir(mode=0o700, exist_ok=True)
        model_file, mcp_file = directory / "models.json", directory / "mcp.json"
        old_models, models = read_settings(model_file, [])
        old_mcp, mcp = read_settings(mcp_file, {"mcpServers": {}})
        if not isinstance(models, list) or any(not isinstance(row, dict) for row in models):
            raise SystemExit("WorkBuddy models.json must contain a list of models.")
        if not isinstance(mcp, dict) or not isinstance(mcp.get("mcpServers"), dict):
            raise SystemExit("WorkBuddy mcp.json must contain an mcpServers object.")
        servers = mcp["mcpServers"]
        if "hku-staff" in servers and not same_connector(servers["hku-staff"], launcher):
            raise SystemExit("A different connector already uses the name hku-staff in WorkBuddy. Rename it and try again.")
        for model in gateway.TEXT_MODELS:
            matches = [row for row in models if row.get("id") == model]
            if len(matches) > 1 or (matches and matches[0].get("url") not in KNOWN_URLS):
                raise SystemExit(f"A different WorkBuddy entry already uses {model}. Rename the conflicting entry and try again.")
            row = matches[0] if matches else {}
            row.update({"id": model, "name": f"HKU {model}", "vendor": "Custom",
                        "url": MODEL_URL, "apiKey": token, "supportsToolCall": False,
                        "supportsImages": False, "supportsReasoning": True, "useCustomProtocol": False,
                        "onlyReasoning": True, "reasoning": {"canDisableThinking": False,
                        "defaultEffort": gateway.default_level(model),
                        "supportedEfforts": ["low", "medium", "high"] + ([] if model == "gemini-4-carbon" else ["xhigh"])}})
            if not matches:
                models.append(row)
        # Validate both documents before either write. Repeating setup completes interrupted updates.
        servers["hku-staff"] = {**servers.get("hku-staff", {}), "type": "stdio",
                                "command": str(launcher), "args": ["--mcp"], "timeout": 300000}
        write_settings(model_file, models, old_models)
        write_settings(mcp_file, mcp, old_mcp)
    except (ValueError, UnicodeError) as exc:
        raise SystemExit("WorkBuddy settings contain invalid JSON. Correct the settings and retry.") from exc
    except OSError as exc:
        raise SystemExit("Could not read or save WorkBuddy settings. Check folder permissions and retry.") from exc
    print(f"{len(gateway.TEXT_MODELS)} chat models and the hku-staff connector are configured.")
