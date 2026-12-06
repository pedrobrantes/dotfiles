# Vector Search & Semantic Memory for AI Agents

[Versao em Portugues (PT-BR)](./VECTOR_SEARCH_AND_MEMORY.pt-BR.md)

## Overview

To minimize LLM token consumption and preserve quota across Antigravity (`agy`), `opencode`, and future MCP-compatible coding agents, this setup deploys a two-tier local vector stack with zero cloud API fees and zero Docker containers:

1. **`cocoindex-code` (AST Semantic Code Search):**
   - Chunks source code by syntax boundaries (functions, classes, modules) via Tree-sitter and performs incremental indexing into `.cocoindex_code/` (globally ignored by Git via `programs/git.nix`).
   - Returns exact file paths and line ranges so agents read 20-line slices instead of full 500-line files.
2. **`qdrant-memory` (`pkgs.qdrant` + `mcp-server-qdrant`):**
   - Stores and recalls cross-project architectural decisions, debugging root causes, and environment notes using local ONNX FastEmbed (`BAAI/bge-small-en-v1.5`).

## Architecture & Future-Proofing

```mermaid
flowchart LR
    CLIENTS["agy + opencode"] --> NIX["programs/mcp.nix (LD_LIBRARY_PATH: libstdc++, zlib)"]

    NIX --> COCO["~/.agents/mcp/cocoindex_mcp.py"]
    COCO --> GIT_CHK{"Inside Git Repo (not $HOME)?"}
    GIT_CHK -->|Yes| COCO_SRV["cocoindex-code serve (Tree-sitter AST)"]
    COCO_SRV --> IDX[".cocoindex_code/ (globally git-ignored)"]
    GIT_CHK -->|"No ($HOME)"| IDLE["Idle JSON-RPC Fallback (zero indexing)"]

    NIX --> QWRAP["~/.agents/mcp/qdrant_mcp.py"]
    QWRAP --> TCP_CHK{"127.0.0.1:6333 reachable?"}
    TCP_CHK -->|Yes| QSVC["qdrant.service (Rust daemon, multi-session safe)"]
    TCP_CHK -->|No| QEMB["Embedded fallback (~/.local/share/qdrant-mcp-embedded)"]
    QSVC --> FASTEMB["FastEmbed ONNX (BAAI/bge-small-en-v1.5)"]
    QEMB --> FASTEMB
```

Both servers follow the same **Thin Wrapper + Declarative Nix** pattern used by `~/.agents/hooks`:

- **Agent-agnostic wrappers (`~/.agents/mcp/`):**
  - `cocoindex_mcp.py`: resolves the enclosing Git repository root, refuses to index `$HOME` (serving a clean idle JSON-RPC responder when opened outside a project repo), registers `.nix` files automatically, and launches `cocoindex-code` via `uvx`.
  - `qdrant_mcp.py`: connects to the native Rust `qdrant` systemd user service (`http://127.0.0.1:6333`) so multiple concurrent `agy`, `opencode`, and subagent sessions share the database without file-lock collisions, falling back automatically to `~/.local/share/qdrant-mcp-embedded` if the service is stopped.
- **Nix wheel compatibility (`programs/mcp.nix`):**
  - Injects `LD_LIBRARY_PATH` with `stdenv.cc.cc.lib` (`libstdc++.so.6`) and `zlib` (`libz.so.1`) strictly into the MCP server environment (never polluting global shell `LD_LIBRARY_PATH`).
  - Automatically skips heavy local vector servers on `android` (Termux) targets.

## Operations & Verification

Check Qdrant user service status:

```bash
systemctl --user status qdrant.service
```

Run MCP wrapper unit tests:

```bash
uv run --with pytest pytest ~/.agents/mcp/tests -v
```

Manually pre-index a large repository (optional — `cocoindex-code` also indexes incrementally in the background):

```bash
COCOINDEX_CODE_EXTRA_EXTENSIONS=nix uvx --prerelease=allow --from "cocoindex-code[embeddings-local]" cocoindex-code index
```
