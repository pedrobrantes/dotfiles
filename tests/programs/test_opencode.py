import json


def test_opencode_installed(home_manager_build):
    """Verifies that the opencode binary is installed."""
    binary = home_manager_build / "home-path/bin/opencode"

    assert binary.exists()
    assert binary.is_file()


def test_opencode_config(home_manager_build):
    """Verifies that opencode V2 config, permissions, shared AGENTS.md, and commands are generated."""
    config_file = home_manager_build / "home-files/.config/opencode/opencode.json"
    assert config_file.exists()

    data = json.loads(config_file.read_text())
    assert data.get("$schema") == "https://opencode.ai/config.json"
    assert data.get("autoupdate") is False
    assert "google" in data.get("provider", {})
    if "llama-local" in data.get("provider", {}):
        llama = data["provider"]["llama-local"]
        assert llama["options"]["baseURL"] == "http://127.0.0.1:8080/v1"
        assert "local-coder" in llama["models"]
        # Limits must match LLAMA_CTX_SIZE=32768 in the llama-server model.env:
        # OpenCode derives the auto-compaction window from limit.input capped
        # at limit.context, so a stale 16k declaration compacts too early.
        for local_model in ("local-coder", "local-fast"):
            limit = llama["models"][local_model]["limit"]
            assert limit["context"] == 32768, local_model
            assert limit["input"] == 32768, local_model
    assert data["mcp"]["context7"]["enabled"] is True
    assert data["mcp"]["obsidian"]["enabled"] is True
    if "cocoindex-code" in data["mcp"]:
        assert data["mcp"]["cocoindex-code"]["enabled"] is True
        assert data["mcp"]["qdrant-memory"]["enabled"] is True
    assert data["mcp"]["github"]["enabled"] is False

    perms = data.get("permissions", [])
    assert {"action": "read", "resource": "*.env", "effect": "deny"} in perms
    assert {"action": "shell", "resource": "check *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "gitleaks git *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "osv-scanner *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "ruff check *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "shellcheck *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "statix check *", "effect": "allow"} in perms
    assert {"action": "shell", "resource": "git push --force*", "effect": "deny"} in perms

    rules_file = home_manager_build / "home-files/.config/opencode/AGENTS.md"
    assert rules_file.is_symlink()

    for name in ("code-reviewer", "security-auditor", "test-triage"):
        agent_link = home_manager_build / f"home-files/.config/opencode/agents/{name}.md"
        assert agent_link.is_symlink(), f"Missing OpenCode subagent symlink: {name}"

    handoff_cmd = home_manager_build / "home-files/.config/opencode/command/handoff.md"
    resume_cmd = home_manager_build / "home-files/.config/opencode/command/resume.md"
    assert handoff_cmd.exists()
    assert resume_cmd.exists()
