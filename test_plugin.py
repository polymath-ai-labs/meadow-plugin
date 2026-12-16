#!/usr/bin/env python3
"""Parity, hygiene, deeplink, and live `meadow mcp` / CLI verification suite
for integrations/meadow-plugin.

Runs in CI via scripts/test_tooling.sh and directly via:
  python3 integrations/meadow-plugin/test_plugin.py -v
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

PLUGIN_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLUGIN_DIR.parent.parent
SKILLS_DIR = PLUGIN_DIR / ".agents" / "skills"
RULES_FILE = PLUGIN_DIR / "rules" / "AGENTS.md"
README_FILE = PLUGIN_DIR / "README.md"
DOCS_GUIDE = REPO_ROOT / "docs" / "site" / "guides" / "agent-plugins.md"
CHANGELOG_ENTRY = (
    REPO_ROOT
    / "docs"
    / "site"
    / "guides"
    / "changelog-entries"
    / "feature-official-meadow-plugin.md"
)

EXPECTED_NAME = "meadow"
EXPECTED_LICENSE = "MIT"
EXPECTED_REPOSITORY = "https://github.com/polymath-ai-labs/meadow-plugin"
EXPECTED_COMMAND = "meadow"
EXPECTED_ARGS = ["mcp"]


def _resolve_expected_version() -> str:
    env_ver = os.environ.get("MEADOW_PLUGIN_EXPECTED_VERSION", "").strip()
    if env_ver:
        return env_ver
    plugin_json = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    version = str(plugin_json.get("version") or "").strip()
    if not version:
        raise RuntimeError("plugin.json is missing a non-empty version field")
    return version
EXPECTED_SKILLS = {
    "meadow-machines",
    "meadow-models",
    "meadow-coding-agents",
    "meadow-ci-runners",
    "meadow-keys-and-budgets",
}

# Verb-prefixed snake_case identifiers in SKILL.md and rules/AGENTS.md correspond
# to MCP tool names. Any typo in a tool name fails the test against real tools/list.
MCP_TOOL_PATTERN = re.compile(
    r"`((?:list|get|create|delete|revoke|exec|upload|download|route|pause|resume|"
    r"fork|attach|make|copy|move|stat|search|find|bulk|run|diagnose|resolve)"
    r"_[a-z0-9_]+)`"
)
# API enum values that share a verb prefix with MCP tools.
NON_TOOL_IDENTIFIERS = {"pause_machines"}

# Top-level commands that take a subcommand vs standalone commands.
STANDALONE_CLI_COMMANDS = {
    "audit-log",
    "code",
    "help",
    "mcp",
    "ports",
    "pricing",
    "usage",
    "version",
}

# Subcommands of standalone commands that accept an optional subcommand word.
STANDALONE_SUBCOMMANDS = {
    "code": {
        "contexts",
        "conversations",
        "delete-context",
        "events",
        "interrupt",
        "open",
        "prompt",
        "proxy",
        "restart-context",
        "run",
        "steer",
    },
    "ports": {"publish", "unpublish"},
    "usage": {"generation", "requests", "retention"},
}

SECRET_PATTERNS = [
    re.compile(r"mdw_(?!\.\.\.|test_0{16,})[A-Za-z0-9_-]{16,}"),
    re.compile(r"sk-(?!\.\.\.)[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-ant-(?!\.\.\.)[A-Za-z0-9_-]{16,}"),
    re.compile(r"dtn_(?!\.\.\.)[A-Za-z0-9_-]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
]

CURSOR_DEEPLINK_RE = re.compile(
    r"cursor://anysphere\.cursor-deeplink/mcp/install\?[^\s)\"'>`]+"
)
VSCODE_DEEPLINK_RE = re.compile(r"vscode:mcp/install\?[^\s)\"'>`]+")


def _find_go_binary() -> str | None:
    on_path = shutil.which("go")
    if on_path:
        return on_path
    candidates = [
        Path("/usr/local/go/bin/go"),
        *sorted(Path.home().glob(".cache/meadow-go/go*/go/bin/go"), reverse=True),
    ]
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _resolve_meadow_binary(tmp_dir: Path) -> Path | None:
    env_bin = os.environ.get("MEADOW_BIN", "").strip()
    if env_bin:
        p = Path(env_bin)
        if not p.is_file():
            raise RuntimeError(f"MEADOW_BIN={env_bin} does not exist")
        return p

    local_bin = REPO_ROOT / "bin" / "meadow"
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return local_bin

    go_bin = _find_go_binary()
    if not go_bin:
        return None

    out_bin = tmp_dir / "meadow"
    proc = subprocess.run(
        [go_bin, "build", "-o", str(out_bin), "./cmd/meadow"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"go build ./cmd/meadow failed:\n{proc.stderr}")
    return out_bin


def _snake_case(operation_id: str) -> str:
    chars = list(operation_id)
    out: list[str] = []
    for i, ch in enumerate(chars):
        if ch.isupper():
            starts_word = i > 0 and (
                not chars[i - 1].isupper()
                or (i + 1 < len(chars) and chars[i + 1].islower())
            )
            if starts_word:
                out.append("_")
            ch = ch.lower()
        out.append(ch)
    return "".join(out)


def _source_mcp_tool_names() -> set[str]:
    """Parse real MCP tool names directly from internal/meadowcli Go source."""
    tools: set[str] = set()
    mcp_tools_go = (REPO_ROOT / "internal" / "meadowcli" / "mcp_tools.go").read_text(
        encoding="utf-8"
    )
    for m in re.finditer(r'Name:\s*"([a-z0-9_]+)"', mcp_tools_go):
        tools.add(m.group(1))

    mcp_ops_go = (REPO_ROOT / "internal" / "meadowcli" / "mcp_ops.go").read_text(
        encoding="utf-8"
    )
    op_names = set(re.findall(r'"([^"]+)":\s*mcp(?:Read|Add|Destroy)', mcp_ops_go))

    ops_table_go = (REPO_ROOT / "internal" / "meadowcli" / "ops_table.go").read_text(
        encoding="utf-8"
    )
    for name, op_id in re.findall(
        r'name:\s*"([^"]+)",[^\n]*?\bop:\s*"([^"]+)"', ops_table_go
    ):
        if name in op_names:
            tools.add(_snake_case(op_id))
    return tools


def _source_cli_commands() -> dict[str, set[str]]:
    """Parse real top-level commands and subcommands from internal/meadowcli source."""
    cli_go = (REPO_ROOT / "internal" / "meadowcli" / "cli.go").read_text(
        encoding="utf-8"
    )
    help_go = (REPO_ROOT / "internal" / "meadowcli" / "help.go").read_text(
        encoding="utf-8"
    )
    ops_table_go = (REPO_ROOT / "internal" / "meadowcli" / "ops_table.go").read_text(
        encoding="utf-8"
    )
    commands: dict[str, set[str]] = {}
    for m in re.finditer(r'\{name:\s*"([a-z0-9-]+)"', cli_go):
        commands.setdefault(m.group(1), set())

    for source in (help_go, ops_table_go):
        for m in re.finditer(r'"([a-z0-9-]+)\s+([a-z0-9-]+)"', source):
            group, sub = m.group(1), m.group(2)
            if group in commands:
                commands[group].add(sub)
    for group, subs in STANDALONE_SUBCOMMANDS.items():
        if group in commands:
            commands[group].update(subs)
    return commands


def _parse_frontmatter(text: str) -> dict[str, str]:
    lines = text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        raise AssertionError("SKILL.md must start with YAML frontmatter '---'")
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        raise AssertionError("SKILL.md frontmatter is missing closing '---'")

    fm_lines = lines[1:end]
    data: dict[str, str] = {}
    current_key: str | None = None
    folded: list[str] = []
    for raw in fm_lines:
        if current_key is not None and (raw.startswith("  ") or raw.startswith("\t")):
            folded.append(raw.strip())
            continue
        if current_key is not None:
            data[current_key] = " ".join(folded).strip()
            current_key = None
            folded = []
        if ":" not in raw:
            continue
        key, val = raw.split(":", 1)
        key = key.strip()
        val = val.strip()
        if val in (">-", ">", "|", "|-"):
            current_key = key
            folded = []
        else:
            data[key] = val.strip('"').strip("'")
    if current_key is not None:
        data[current_key] = " ".join(folded).strip()
    return data


def _extract_meadow_cli_invocations(text: str) -> set[tuple[str, str | None]]:
    """Extract (top_command, optional_subcommand) pairs from markdown docs/skills."""
    invocations: set[tuple[str, str | None]] = set()
    # Match inline code `meadow ...` and shell lines starting with meadow ...
    patterns = [
        re.compile(r"`meadow\s+([^`\n]+)`"),
        re.compile(r"(?:^|[|(]\s*|\$\(\s*)meadow\s+([^\n`\"')|;]+)", re.MULTILINE),
    ]
    for pat in patterns:
        for m in pat.finditer(text):
            tokens = m.group(1).strip().split()
            if not tokens:
                continue
            # Skip global flags like --json or --base-url URL
            i = 0
            while i < len(tokens) and tokens[i].startswith("-"):
                if tokens[i] == "--base-url":
                    i += 2
                else:
                    i += 1
            if i >= len(tokens):
                continue
            top = tokens[i].rstrip(".,;:")
            if not re.fullmatch(r"[a-z][a-z0-9-]*", top):
                continue
            sub: str | None = None
            if i + 1 < len(tokens):
                cand = tokens[i + 1].rstrip(".,;:")
                if (
                    re.fullmatch(r"[a-z][a-z0-9-]*", cand)
                    and not cand.startswith("mch_")
                    and not cand.startswith("prj_")
                    and not cand.startswith("key_")
                    and not cand.startswith("img_")
                    and not cand.startswith("exec_")
                    and not cand.startswith("convo_")
                    and cand not in {"openai", "anthropic", "google", "daytona", "modal", "base", "untrusted", "dev"}
                ):
                    if top in STANDALONE_CLI_COMMANDS:
                        if cand in STANDALONE_SUBCOMMANDS.get(top, set()):
                            sub = cand
                    else:
                        sub = cand
            invocations.add((top, sub))
    return invocations


def _extract_mcp_tools_from_docs() -> dict[Path, set[str]]:
    found: dict[Path, set[str]] = {}
    targets = sorted(SKILLS_DIR.glob("*/SKILL.md")) + [RULES_FILE]
    for path in targets:
        text = path.read_text(encoding="utf-8")
        found[path] = set(MCP_TOOL_PATTERN.findall(text)) - NON_TOOL_IDENTIFIERS
    return found


def _parse_meadow_help(binary: Path) -> dict[str, set[str]]:
    proc = subprocess.run(
        [str(binary), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    commands: dict[str, set[str]] = {}
    in_commands = False
    for line in proc.stdout.splitlines():
        if line.strip() == "Commands:":
            in_commands = True
            continue
        if in_commands:
            if not line.strip():
                break
            m = re.match(r"^\s{2}([a-z0-9-]+)\s+(.*)$", line)
            if not m:
                continue
            cmd = m.group(1)
            desc = m.group(2)
            subs: set[str] = set()
            if cmd in STANDALONE_CLI_COMMANDS:
                subs.update(STANDALONE_SUBCOMMANDS.get(cmd, set()))
            else:
                # Format: "sub1 | sub2 | sub3, optional note"
                head = desc.split(",", 1)[0]
                for part in head.split("|"):
                    tok = part.strip()
                    if re.fullmatch(r"[a-z0-9-]+", tok):
                        subs.add(tok)
            commands[cmd] = subs
    return commands


class MeadowPluginTest(unittest.TestCase):
    _tmp_dir: tempfile.TemporaryDirectory[str]
    _meadow_bin: Path | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory()
        cls._meadow_bin = _resolve_meadow_binary(Path(cls._tmp_dir.name))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp_dir.cleanup()

    def test_manifests_and_mcp_configs_parity(self) -> None:
        manifest_paths = [
            PLUGIN_DIR / "plugin.json",
            PLUGIN_DIR / ".claude-plugin" / "plugin.json",
            PLUGIN_DIR / ".claude-plugin" / "marketplace.json",
            PLUGIN_DIR / ".cursor-plugin" / "plugin.json",
            PLUGIN_DIR / "mcp_config.json",
            PLUGIN_DIR / "mcp.json",
            PLUGIN_DIR / ".mcp.json",
            PLUGIN_DIR / ".cursor" / "mcp.json",
            PLUGIN_DIR / ".vscode" / "mcp.json",
        ]
        parsed: dict[str, dict] = {}
        for path in manifest_paths:
            self.assertTrue(path.is_file(), f"missing manifest: {path}")
            rel = path.relative_to(PLUGIN_DIR).as_posix()
            parsed[rel] = json.loads(path.read_text(encoding="utf-8"))

        expected_version = _resolve_expected_version()
        self.assertRegex(
            expected_version,
            r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$",
            f"invalid plugin version: {expected_version!r}",
        )

        # Check AGY root plugin.json
        agy = parsed["plugin.json"]
        self.assertEqual(agy["name"], EXPECTED_NAME)
        self.assertEqual(agy["displayName"], "Meadow")
        self.assertEqual(agy["version"], expected_version)
        self.assertEqual(agy["license"], EXPECTED_LICENSE)
        self.assertEqual(agy["repository"], EXPECTED_REPOSITORY)
        self.assertEqual(agy["skills"], ["./.agents/skills"])
        self.assertTrue(agy.get("suggestedPrompts"), "AGY plugin.json needs suggestedPrompts")
        self.assertTrue((PLUGIN_DIR / agy["skills"][0]).resolve() == SKILLS_DIR.resolve())

        # Check Claude Code .claude-plugin/plugin.json
        claude = parsed[".claude-plugin/plugin.json"]
        self.assertEqual(claude["name"], EXPECTED_NAME)
        self.assertEqual(claude["version"], expected_version)
        self.assertEqual(claude["license"], EXPECTED_LICENSE)
        self.assertEqual(claude["repository"], EXPECTED_REPOSITORY)
        self.assertEqual((PLUGIN_DIR / claude["skills"]).resolve(), SKILLS_DIR.resolve())
        self.assertEqual((PLUGIN_DIR / claude["mcpServers"]).resolve(), (PLUGIN_DIR / ".mcp.json").resolve())

        # Check Claude Code .claude-plugin/marketplace.json
        market = parsed[".claude-plugin/marketplace.json"]
        self.assertEqual(market["name"], EXPECTED_NAME)
        self.assertEqual(market["metadata"]["version"], expected_version)
        self.assertEqual(len(market["plugins"]), 1)
        mp = market["plugins"][0]
        self.assertEqual(mp["name"], EXPECTED_NAME)
        self.assertEqual(mp["version"], expected_version)
        self.assertEqual(mp["license"], EXPECTED_LICENSE)
        self.assertEqual(mp["repository"], EXPECTED_REPOSITORY)
        self.assertEqual((PLUGIN_DIR / mp["source"]).resolve(), PLUGIN_DIR.resolve())

        # Check Cursor .cursor-plugin/plugin.json
        cursor = parsed[".cursor-plugin/plugin.json"]
        self.assertEqual(cursor["name"], EXPECTED_NAME)
        self.assertEqual(cursor["version"], expected_version)
        self.assertEqual(cursor["license"], EXPECTED_LICENSE)
        self.assertEqual(cursor["repository"], EXPECTED_REPOSITORY)
        self.assertEqual((PLUGIN_DIR / cursor["skills"]).resolve(), SKILLS_DIR.resolve())
        self.assertEqual(
            (PLUGIN_DIR / cursor["mcpServers"]).resolve(),
            (PLUGIN_DIR / ".cursor" / "mcp.json").resolve(),
        )

        # Check all stdio MCP configs agree on ["meadow", "mcp"] with zero hardcoded secrets
        for rel in ("mcp_config.json", "mcp.json", ".mcp.json", ".cursor/mcp.json"):
            cfg = parsed[rel]
            self.assertIn("mcpServers", cfg, rel)
            srv = cfg["mcpServers"]["meadow"]
            self.assertEqual(srv["command"], EXPECTED_COMMAND, rel)
            self.assertEqual(srv["args"], EXPECTED_ARGS, rel)
            self.assertNotIn("env", srv, f"{rel} must not hardcode env secrets")

        vscode = parsed[".vscode/mcp.json"]
        self.assertIn("servers", vscode)
        vsrv = vscode["servers"]["meadow"]
        self.assertEqual(vsrv["type"], "stdio")
        self.assertEqual(vsrv["command"], EXPECTED_COMMAND)
        self.assertEqual(vsrv["args"], EXPECTED_ARGS)
        self.assertNotIn("env", vsrv, ".vscode/mcp.json must not hardcode env secrets")

        self.assertTrue((PLUGIN_DIR / "LICENSE").is_file())
        self.assertTrue(RULES_FILE.is_file())

    def test_single_canonical_skills_source_zero_duplication(self) -> None:
        all_skill_files = sorted(PLUGIN_DIR.rglob("SKILL.md"))
        found_names = set()
        for skill_file in all_skill_files:
            rel = skill_file.relative_to(PLUGIN_DIR).parts
            self.assertEqual(
                rel[:2],
                (".agents", "skills"),
                f"duplicated or misplaced SKILL.md outside .agents/skills/: {skill_file}",
            )
            self.assertEqual(len(rel), 4, f"unexpected SKILL.md nesting: {skill_file}")
            found_names.add(rel[2])
        self.assertEqual(found_names, EXPECTED_SKILLS)

        # Ensure no sibling skills/ directory exists outside .agents/skills/
        for candidate in PLUGIN_DIR.rglob("skills"):
            if candidate.is_dir():
                self.assertEqual(
                    candidate.resolve(),
                    SKILLS_DIR.resolve(),
                    f"unexpected duplicate skills directory: {candidate}",
                )

    def test_skill_frontmatter_and_copy_hygiene(self) -> None:
        for skill_dir in sorted(SKILLS_DIR.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"missing SKILL.md in {skill_dir}")
            text = skill_md.read_text(encoding="utf-8")
            fm = _parse_frontmatter(text)
            self.assertEqual(
                fm.get("name"),
                skill_dir.name,
                f"{skill_md}: frontmatter name must match directory name",
            )
            self.assertTrue(
                len(fm.get("description", "")) >= 30,
                f"{skill_md}: frontmatter description is missing or too short",
            )

        # Hygiene across every plugin file (excluding this test) plus docs guide and changelog entry
        files_to_scan = [
            p
            for p in sorted(PLUGIN_DIR.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and p.resolve() != Path(__file__).resolve()
        ]
        for extra in (DOCS_GUIDE, CHANGELOG_ENTRY):
            if extra.is_file():
                files_to_scan.append(extra)

        for path in files_to_scan:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO_ROOT).as_posix()
            self.assertNotIn("\u2014", text, f"{rel}: contains em dash")
            self.assertNotIn("\u2013", text, f"{rel}: contains en dash")
            self.assertIsNone(
                re.search(r"\bvendor\b", text, re.IGNORECASE),
                f"{rel}: uses 'vendor' instead of 'provider'",
            )
            self.assertNotIn(
                "/v1/sandboxes",
                text,
                f"{rel}: references retired /v1/sandboxes endpoint",
            )
            for secret_re in SECRET_PATTERNS:
                match = secret_re.search(text)
                self.assertIsNone(
                    match,
                    f"{rel}: potential hardcoded secret matched {secret_re.pattern}",
                )

    def test_deeplinks_and_agent_snippets_decode_to_canonical_mcp_config(self) -> None:
        expected_cursor_cfg = {"command": EXPECTED_COMMAND, "args": EXPECTED_ARGS}
        expected_vscode_cfg = {
            "name": EXPECTED_NAME,
            "type": "stdio",
            "command": EXPECTED_COMMAND,
            "args": EXPECTED_ARGS,
        }
        docs_to_check = [README_FILE]
        if DOCS_GUIDE.is_file():
            docs_to_check.append(DOCS_GUIDE)

        for doc in docs_to_check:
            text = doc.read_text(encoding="utf-8")
            rel = doc.relative_to(REPO_ROOT).as_posix()

            # Cursor 1-click deeplink
            cursor_links = CURSOR_DEEPLINK_RE.findall(text)
            self.assertGreaterEqual(len(cursor_links), 1, f"{rel}: missing Cursor 1-click deeplink")
            for link in cursor_links:
                parsed = urlparse(link)
                self.assertEqual(parsed.scheme, "cursor")
                self.assertEqual(parsed.netloc, "anysphere.cursor-deeplink")
                self.assertEqual(parsed.path, "/mcp/install")
                qs = parse_qs(parsed.query, strict_parsing=True)
                self.assertEqual(qs.get("name"), [EXPECTED_NAME], f"{rel}: bad Cursor deeplink name")
                raw_cfg = qs.get("config", [""])[0]
                decoded_cfg = json.loads(base64.b64decode(raw_cfg).decode("utf-8"))
                self.assertEqual(decoded_cfg, expected_cursor_cfg, f"{rel}: Cursor deeplink payload mismatch")

            # VS Code 1-click deeplink
            vscode_links = VSCODE_DEEPLINK_RE.findall(text)
            self.assertGreaterEqual(len(vscode_links), 1, f"{rel}: missing VS Code 1-click deeplink")
            for link in vscode_links:
                parsed = urlparse(link)
                self.assertEqual(parsed.scheme, "vscode")
                self.assertEqual(parsed.path, "mcp/install")
                decoded_cfg = json.loads(unquote(parsed.query))
                self.assertEqual(decoded_cfg, expected_vscode_cfg, f"{rel}: VS Code deeplink payload mismatch")

            # Required agent coverage in README and docs guide
            self.assertIn("codex mcp add meadow -- meadow mcp", text, f"{rel}: missing Codex command")
            self.assertIn("npx skills add polymath-ai-labs/meadow-plugin", text, f"{rel}: missing npx skills add")
            self.assertIn("opencode.json", text, f"{rel}: missing OpenCode snippet")
            self.assertIn("mcp_config.json", text, f"{rel}: missing Windsurf/AGY mcp_config.json reference")
            self.assertIn("agy plugin install", text, f"{rel}: missing Antigravity install command")

    def test_mcp_tool_names_match_source_and_live_meadow_mcp(self) -> None:
        doc_tools = _extract_mcp_tools_from_docs()
        all_referenced: set[str] = set().union(*doc_tools.values())
        self.assertGreaterEqual(
            len(all_referenced),
            25,
            "expected substantial MCP tool coverage across skills and rules",
        )

        # Always cross-check against internal/meadowcli Go source (works with zero Go toolchain)
        source_tools = _source_mcp_tool_names()
        self.assertGreaterEqual(len(source_tools), 50)
        for path, names in doc_tools.items():
            missing = sorted(names - source_tools)
            self.assertEqual(
                missing,
                [],
                f"{path.relative_to(REPO_ROOT)}: references unknown MCP tool(s) vs Go source: {missing}",
            )

        # Live stdio JSON-RPC handshake against real compiled `meadow mcp`
        require_live = os.environ.get("MEADOW_PLUGIN_REQUIRE_LIVE") == "1"
        if self._meadow_bin is None:
            if require_live:
                self.fail("MEADOW_PLUGIN_REQUIRE_LIVE=1 but neither MEADOW_BIN nor go toolchain was found")
            return

        # Test launching with exact command/args from every MCP config file
        mcp_configs = [
            json.loads((PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8"))["mcpServers"]["meadow"],
            json.loads((PLUGIN_DIR / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["meadow"],
            json.loads((PLUGIN_DIR / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["meadow"],
            json.loads((PLUGIN_DIR / ".cursor" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]["meadow"],
            json.loads((PLUGIN_DIR / ".vscode" / "mcp.json").read_text(encoding="utf-8"))["servers"]["meadow"],
        ]
        # Every config must produce the exact same command+args pair
        cmd_tuples = {(c["command"], tuple(c["args"])) for c in mcp_configs}
        self.assertEqual(cmd_tuples, {(EXPECTED_COMMAND, tuple(EXPECTED_ARGS))})

        command, args = next(iter(cmd_tuples))
        env = os.environ.copy()
        env["PATH"] = f"{self._meadow_bin.parent}:{env.get('PATH', '')}"
        env["MEADOW_API_KEY"] = "mdw_test_000000000000000000000000"

        proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        try:
            assert proc.stdin is not None and proc.stdout is not None
            init_req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "meadow-plugin-test", "version": _resolve_expected_version()},
                },
            }
            proc.stdin.write(json.dumps(init_req) + "\n")
            proc.stdin.flush()
            init_line = proc.stdout.readline()
            if not init_line:
                proc.stdin.close()
                proc.wait(timeout=5)
                stderr_out = proc.stderr.read() if proc.stderr else ""
                self.fail(f"meadow mcp closed stdout on initialize; stderr={stderr_out}")
            init_resp = json.loads(init_line)
            self.assertEqual(init_resp["id"], 1)
            self.assertEqual(init_resp["result"]["serverInfo"]["name"], "meadow")

            proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
            )
            proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
            )
            proc.stdin.flush()
            tools_line = proc.stdout.readline()
            self.assertTrue(tools_line, "meadow mcp closed stdout on tools/list")
            tools_resp = json.loads(tools_line)
            self.assertEqual(tools_resp["id"], 2)
            live_tools = {t["name"] for t in tools_resp["result"]["tools"]}
            tools_by_name = {t["name"]: t for t in tools_resp["result"]["tools"]}
        finally:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
            if proc.stdout and not proc.stdout.closed:
                proc.stdout.close()
            if proc.stderr and not proc.stderr.closed:
                proc.stderr.close()
            proc.wait(timeout=10)

        self.assertGreaterEqual(len(live_tools), 50)
        self.assertEqual(
            live_tools,
            source_tools,
            "live meadow mcp tools/list drifted from source parser",
        )
        create_machine_props = tools_by_name["create_machine"]["inputSchema"]["properties"]
        types_go = (REPO_ROOT / "internal" / "domain" / "types.go").read_text(encoding="utf-8")
        const_map = dict(
            re.findall(r'\b(Provider[A-Za-z0-9]+)\s+ProviderSlug\s*=\s*"([a-z0-9]+)"', types_go)
        )
        m_all_models = re.search(
            r"func AllModelProviders\(\)\s*\[\]ProviderSlug\s*\{(.*?)\n\}",
            types_go,
            re.DOTALL,
        )
        self.assertIsNotNone(m_all_models, "could not parse AllModelProviders from internal/domain/types.go")
        expected_model_slugs = {
            const_map[c] for c in re.findall(r"\b(Provider[A-Za-z0-9]+)\b", m_all_models.group(1)) if c in const_map
        }
        m_all = re.search(
            r"func AllMachineProviders\(\)\s*\[\]ProviderSlug\s*\{(.*?)\n\}",
            types_go,
            re.DOTALL,
        )
        self.assertIsNotNone(m_all, "could not parse AllMachineProviders from internal/domain/types.go")
        expected_machine_slugs = {
            const_map[c] for c in re.findall(r"\b(Provider[A-Za-z0-9]+)\b", m_all.group(1)) if c in const_map
        }
        for field in ("provider_only", "provider_order"):
            items = create_machine_props[field].get("items", {})
            any_of = items.get("anyOf", [])
            self.assertEqual(
                len(any_of),
                2,
                f"live create_machine.{field}.items must define anyOf bare enum and named provider:key pattern",
            )
            enum_branch = next((b for b in any_of if "enum" in b), None)
            pattern_branch = next((b for b in any_of if "pattern" in b), None)
            self.assertIsNotNone(enum_branch, f"live create_machine.{field}.items.anyOf missing bare enum branch")
            self.assertIsNotNone(pattern_branch, f"live create_machine.{field}.items.anyOf missing pattern branch")
            actual_enum = set(enum_branch.get("enum", []))
            self.assertEqual(
                actual_enum,
                expected_machine_slugs,
                f"live create_machine.{field}.items.anyOf enum drifted from AllMachineProviders",
            )
            ref_re = re.compile(pattern_branch["pattern"])
            self.assertIsNotNone(ref_re.match("modal:team-b"), f"live create_machine.{field} pattern must match modal:team-b")
            self.assertIsNone(ref_re.match("unknown:team-b"), f"live create_machine.{field} pattern must reject unknown:team-b")
            self.assertIsNone(ref_re.match("modal:"), f"live create_machine.{field} pattern must reject modal:")

        create_key_props = tools_by_name["create_key"]["inputSchema"]["properties"]
        self.assertEqual(
            set(create_key_props["allowed_providers"].get("items", {}).get("enum", [])),
            expected_model_slugs,
            "live create_key.allowed_providers.items.enum drifted from AllModelProviders",
        )
        self.assertEqual(
            set(create_key_props["allowed_machine_providers"].get("items", {}).get("enum", [])),
            expected_machine_slugs,
            "live create_key.allowed_machine_providers.items.enum drifted from AllMachineProviders",
        )
        for path, names in doc_tools.items():
            missing = sorted(names - live_tools)
            self.assertEqual(
                missing,
                [],
                f"{path.relative_to(REPO_ROOT)}: references unknown MCP tool(s) vs live meadow mcp: {missing}",
            )

    def test_cli_subcommands_match_source_and_live_meadow_help(self) -> None:
        source_cmds = _source_cli_commands()
        live_cmds = _parse_meadow_help(self._meadow_bin) if self._meadow_bin else None
        if live_cmds is not None:
            self.assertGreaterEqual(len(live_cmds), 20)

        targets = sorted(SKILLS_DIR.glob("*/SKILL.md")) + [RULES_FILE]
        checked_total = 0
        for path in targets:
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(REPO_ROOT).as_posix()
            for top, sub in sorted(
                _extract_meadow_cli_invocations(text),
                key=lambda item: (item[0], item[1] or ""),
            ):
                checked_total += 1
                self.assertIn(top, source_cmds, f"{rel}: unknown CLI command 'meadow {top}' (source)")
                if sub is not None:
                    self.assertIn(
                        sub,
                        source_cmds[top],
                        f"{rel}: unknown CLI subcommand 'meadow {top} {sub}' (source)",
                    )
                if live_cmds is not None:
                    self.assertIn(top, live_cmds, f"{rel}: unknown CLI command 'meadow {top}' (live --help)")
                    if sub is not None:
                        self.assertIn(
                            sub,
                            live_cmds[top],
                            f"{rel}: unknown CLI subcommand 'meadow {top} {sub}' (live --help)",
                        )
        self.assertGreaterEqual(checked_total, 20, "expected CLI subcommands to be verified")


if __name__ == "__main__":
    unittest.main()
