"""Validate the plugin against its documented Linux amd64 CLI release."""

import base64
import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = "0.2.10"
SHA256 = "283e4fae450282ea05978445d6513d255678a7733248991f08b48961d2bcc28c"
SERVER = {"command": "meadow", "args": ["mcp"]}
CONFIG = {"mcpServers": {"meadow": SERVER}}
STDIO = {"type": "stdio", **SERVER}
SKILLS = "./.agents/skills"


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def validate_configs(files, readme):
    root = files["plugin.json"]
    version = root["version"]
    check(re.fullmatch(r"\d+\.\d+\.\d+", version), "Invalid plugin version")
    check(f"Plugin v{version} tracks Meadow CLI v{CLI}." in readme, "README version mismatch")
    check(root["skills"] == [SKILLS], "Invalid skill path")
    market = files[".claude-plugin/marketplace.json"]
    entry, = market["plugins"]
    check(market["metadata"]["version"] == version and entry["source"] == "./", "Invalid marketplace")
    claude = files[".claude-plugin/plugin.json"]
    cursor = files[".cursor-plugin/plugin.json"]
    for plugin in (root, entry, claude, cursor):
        check(plugin["name"] == "meadow" and plugin["version"] == version, "Manifest mismatch")
    for plugin, path in ((claude, ".mcp.json"), (cursor, ".cursor/mcp.json")):
        check(plugin["skills"] == SKILLS and plugin["mcpServers"] == "./" + path, path)
    for path in (".mcp.json", ".cursor/mcp.json", "mcp.json", "mcp_config.json"):
        check(files[path] == CONFIG, path)
    check(files[".vscode/mcp.json"] == {"servers": {"meadow": STDIO}}, "Invalid VS Code config")

    snippets = [json.loads(s) for s in re.findall(r"^ *```json\n(.*?)\n *```", readme, re.S | re.M)]
    local = {"mcp": {"meadow": {"type": "local", "command": ["meadow", "mcp"]}}}
    check(snippets == [CONFIG, files[".vscode/mcp.json"], local, CONFIG], "Invalid README MCP snippets")
    cursor_links = re.findall(r"cursor://anysphere\.cursor-deeplink/mcp/install\?([^\s)`]+)", readme)
    vscode_links = re.findall(r"vscode:mcp/install\?([^\s)`]+)", readme)
    check(cursor_links and vscode_links, "Missing MCP install links")
    for query in cursor_links:
        params = urllib.parse.parse_qs(query)
        config = json.loads(base64.b64decode(params["config"][0], validate=True))
        check(params["name"] == ["meadow"] and config == SERVER, "Invalid Cursor link")
    for query in vscode_links:
        check(json.loads(urllib.parse.unquote(query)) == dict(STDIO, name="meadow"), "Invalid VS Code link")


def validate_files():
    files = {}
    docs = []
    skills = set()
    for path in ROOT.rglob("*"):
        if ".git" in path.parts or path.suffix not in (".md", ".json"):
            continue
        name = path.relative_to(ROOT).as_posix()
        text = path.read_text()
        if path.suffix == ".json":
            files[name] = json.loads(text)
            text = json.dumps(files[name], ensure_ascii=False)
        else:
            docs.append(text)
        for repo in re.findall(r"(?<=\bpolymath-ai-labs/)[\w.-]+|(?<![\w.-])\w[\w.-]*-plugin(?:-[\w.-]+)?",
                               text, re.I):
            slug = repo.lower().rstrip(".").removesuffix(".git")
            check("plugin" not in slug or slug == "meadow-plugin", f"{name}: unexpected plugin reference")
        check(not re.search(r"[\u2013\u2014]|\b(?:vendors?|sandbox(?:es)?)\b",
                            text, re.I), f"{name}: prohibited copy")
        check(not re.search(r"(?:mdw_|sk-|dtn_|AIza|ghp_)[\w-]{16,}|"
                            r"\b(?:mch|prj|key|img|exec|convo|usr|org|vol|snp)_[a-zA-Z0-9]{12,}",
                            text), f"{name}: possible secret or ID")
        if path.name == "SKILL.md":
            skill = path.parent.name
            check(path.parent.parent == ROOT / SKILLS, f"{name}: unexpected skill location")
            match = re.match(r"---\nname: (meadow-[a-z0-9-]+)\ndescription: >-\n((?:  .+\n)+)---\n", text)
            check(match and match[1] == skill and match[2].strip(), f"{name}: invalid frontmatter")
            skills.add(skill)
    check(skills == {"meadow-ci-runners", "meadow-coding-agents", "meadow-keys-and-budgets",
                     "meadow-machines", "meadow-models"}, "Unexpected skill set")
    validate_configs(files, (ROOT / "README.md").read_text())
    return "\n".join(docs)


def validate_commands(commands, docs):
    for args in re.findall(r"(?:^[ \t]*|[`|(] *)(?:meadow|mdw) +([^`\n|)]+)", docs, re.M):
        words = args.split()
        while words and words[0].startswith("-"):
            del words[:2 if words[0] == "--base-url" else 1]
        if not words or not re.fullmatch("[a-z][a-z0-9-]*", words[0]):
            continue
        cmd = words[0]
        check(cmd in commands, f"Unknown CLI command: {cmd}")
        if commands[cmd] and len(words) > 1 and re.fullmatch("[a-z][a-z0-9-]*", words[1]):
            check(words[1] in commands[cmd], f"Unknown {cmd} subcommand: {words[1]}")


def validate_cli(binary, docs):
    env = {"HOME": str(binary.parent), "MEADOW_API_KEY": "mdw_test_" + "0" * 24}
    output = subprocess.check_output([binary, "--help"], env=env, text=True, timeout=20)
    help_text = output.split("Commands:\n")[1].split("\n\n")[0]
    commands = {}
    for line in help_text.splitlines():
        cmd, description = line.split(None, 1)
        subs = description.split(",")[0].split(" | ")
        commands[cmd] = set(subs) if " " not in subs[0] else set(re.findall(f'"{cmd} ([a-z-]+)"', description))
    for indent in ("    ", "\t"):
        try:
            validate_commands(commands, indent + "meadow invalid-example")
        except SystemExit as error:
            if error.code != "Unknown CLI command: invalid-example":
                raise
        else:
            raise SystemExit("Indented invalid command passed validation")
    validate_commands(commands, docs)

    params = {"protocolVersion": "2024-11-05", "capabilities": {},
              "clientInfo": {"name": "plugin-validation", "version": "1"}}
    requests = [{"id": 1, "method": "initialize", "params": params},
                {"method": "notifications/initialized"},
                {"id": 2, "method": "tools/list", "params": {}}]
    # Closing stdin early cancels outstanding MCP requests.
    with subprocess.Popen([binary, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, env=env) as proc:
        try:
            for request in requests:
                print(json.dumps(dict(request, jsonrpc="2.0")), file=proc.stdin, flush=True)
                if "id" in request:
                    reply = json.loads(proc.stdout.readline())
                    check(reply["id"] == request["id"], "Unexpected MCP response")
                    if request["id"] == 1:
                        check(reply["result"]["serverInfo"]["name"] == "meadow", "Unexpected server")
            tools = {tool["name"] for tool in reply["result"]["tools"]}
        finally:
            proc.terminate()
    documented = set(MCP_TOOL_PATTERN.findall(docs)) - {"pause_machines"}
    check(documented and documented <= tools, f"Unknown MCP tools: {sorted(documented - tools)}")


MCP_TOOL_PATTERN = re.compile(
    r"`((?:list|get|create|delete|revoke|exec|upload|download|route|pause|resume|"
    r"fork|attach|make|copy|move|stat|search|find|bulk|run|diagnose|resolve)"
    r"_[a-z0-9_]+)`"
)


def main():
    docs = validate_files()
    url = f"https://github.com/polymath-ai-labs/meadow-cli/releases/download/v{CLI}/meadow_{CLI}_linux_amd64.tar.gz"
    with urllib.request.urlopen(url, timeout=60) as response:
        archive = response.read()
    check(hashlib.sha256(archive).hexdigest() == SHA256, "CLI checksum mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "meadow"
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            binary.write_bytes(tar.extractfile("meadow").read())
        binary.chmod(0o700)
        validate_cli(binary, docs)
    print(f"PASS: plugin validated against Meadow CLI v{CLI}")


if __name__ == "__main__":
    main()
