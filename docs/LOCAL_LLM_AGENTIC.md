# Local LLM Inference & 24/7 Agentic Stack

[Versao em Portugues (PT-BR)](./LOCAL_LLM_AGENTIC.pt-BR.md)

## Current reality (2026-12-11)

The always-on model is **Qwen3-8B Q4_K_M** (dense, fully on GPU): ~6.5 GB VRAM,
prompt ~100 tok/s, generation ~65 tok/s on the RTX 3060 Ti. It serves both
OpenAI-compatible aliases `local-coder` and `local-fast` from one
`llama-server` process on `127.0.0.1:8080`.

The originally planned always-on model, **Qwen3-Coder-30B-A3B IQ4_XS (MoE)**,
was retired after measurement: with CPU-resident experts it ran at
~0.5-2 tok/s prompt and ~1-3.6 tok/s generation, every `llm-bench` sweep
candidate timed out, and `--load-mode none` pushed RAM to ~9.6 GB of the
12 GB WSL VM. Quantization (4 bits/weight) compresses storage
(8B: 16 GB FP16 -> 5 GB; 30B: 60 GB -> 16 GB), but tokens still have to read
the activated weights — a dense model that fits entirely in VRAM is
~30-60x faster on this host. Keep the 30B GGUF only for occasional manual
use (`model.env.30b.bak` is kept next to the active `model.env`).

```mermaid
flowchart LR
    subgraph NB["Notebook (20GB RAM, WSL2)"]
        NB_OC["opencode client"] --> TUN["llm-tunnel (ssh -f -N -L 8080)"]
    end

    subgraph DESK["Desktop PC (RTX 3060 Ti 8GB + 16GB RAM)"]
        TS["llm-expose (tailscale serve)"] --> SRV["llama-server.service (127.0.0.1:8080, Qwen3-8B)"]
        TMR["agent-task-runner.timer (5m)"] --> RUN["task_runner.py run-once"]
        RUN --> CLONE["local git clone (disposable)"]
        CLONE --> SRV
    end

    subgraph CLOUD_GRP["Cloud"]
        CLOUD["Google AI Pro / Gemini API + OpenCode free models"]
    end

    TUN --> TS
    NB_OC -. "complex tasks" .-> CLOUD
    CLONE -. "optional fallback" .-> CLOUD
```

## Components

- **Inference server** (`programs/llama-server.nix` + `~/.agents/local-llm/serve.py`):
  systemd user unit running `serve.py`, which builds the `llama-server` argv
  from `~/.config/llama-server/model.env`. Binds to `127.0.0.1:8080` only.
  Flags: `-fa on`, q8_0 KV cache, `--cache-reuse 256`, `--jinja` (tool
  calling), `--parallel 1`, `--alias local-coder` plus
  `LLAMA_EXTRA_ARGS=--alias local-fast`.
- **MoE offload (optional):** `LLAMA_N_CPU_MOE=N` keeps the first N layers'
  experts on CPU; `LLAMA_NO_MMAP=1` emits `--load-mode none` (llama.cpp
  b13171 removed `--no-mmap`; passing it makes the server exit instantly).
  Only needed for MoE models that do not fit in VRAM — expect single-digit
  tok/s on this host.
- **Auto-tuner** (`~/.agents/local-llm/bench.py`, alias `llm-bench`):
  hardware check (warns when WSL2 exposes < 11 GB RAM) and a
  `--n-cpu-moe` sweep writing `model.env`. Options: `--moe-values`,
  `--timeout` (per-candidate seconds, default 600; 30B cold loads exceed
  180 s), `--ctx`, `--threads`, `--write-env`. Set `LLAMA_NO_MMAP=1` in the
  environment to make the sweep use `-lm none` like the server.
- **OpenCode profiles** (`programs/opencode.nix`): `llama-local/local-coder`
  and `llama-local/local-fast` next to `google/...` cloud models and, when
  Ollama is enabled, `ollama/...` (note: `ollama/qwen3:8b` may already be
  pulled — same weights via a different runtime; do not run both servers
  loaded at once, they share the 8 GB VRAM).
- **24/7 task runner** (`~/.agents/local-llm/task_runner.py`, alias
  `agent-task`, timer every 5 min): see isolation notes below.

## Desktop GPU setup

### 1. WSL2 memory (16 GB host)

Default WSL2 caps the VM at ~50% RAM. `C:\Users\<user>\.wslconfig`:

```ini
[wsl2]
networkingMode=mirrored
memory=12GB
```

Restart with `wsl --shutdown` from PowerShell. Skip explicit `swap=`
when C: has little free space (the swap VHDX lives on C: too).

### 2. CUDA binary (prebuilt, patched for Ubuntu 22.04 WSL)

The Nix `pkgs.llama-cpp` is CPU/BLAS only. On the GPU desktop use the
prebuilt CUDA release from `ggml-org/llama.cpp` (pick the CUDA 12.8 pair
when the Windows driver reports CUDA UMD < 13.5):

- `llama-b<build>-bin-ubuntu-cuda-12.8-x64.tar.gz` (binaries + libs)
- `cudart-llama-b<build>-bin-ubuntu-cuda-12.8-x64.tar.gz` (CUDA runtime)

Extract both (strip the top folder) into `~/.local/llama-cuda/`.
Ubuntu prebuilds need GLIBC 2.38; Ubuntu 22.04 WSL has 2.35, so patch the
binaries to the Nix glibc 2.40 loader and wrap them:

```bash
GLIBC_LIB=$(ldd ~/.nix-profile/bin/llama-server | grep 'libc\.so\.6' | awk '{print $3}' | xargs dirname)
NIXDIRS=$(ldd ~/.nix-profile/bin/llama-server | awk '{print $3}' | grep ^/nix/store | grep -v llama-cpp | xargs -n1 dirname | sort -u | paste -sd:)
nix shell nixpkgs#patchelf -c patchelf \
  --set-interpreter "$GLIBC_LIB/ld-linux-x86-64.so.2" \
  --force-rpath --set-rpath '$ORIGIN:/home/brantes/.local/llama-cuda:/usr/lib/wsl/lib:'"$NIXDIRS" \
  ~/.local/llama-cuda/llama-server ~/.local/llama-cuda/llama-bench
```

Then create wrappers `~/.local/bin/llama-server` and `~/.local/bin/llama-bench`
that export `LD_LIBRARY_PATH="/usr/lib/wsl/lib:$NIXDIRS:$HOME/.local/llama-cuda"`
and exec the real binary. This is required because:

1. Without the wrapper's `LD_LIBRARY_PATH`, indirect deps of
   `libllama-server-impl.so` (e.g. `libssl.so.3`) are not found — the Nix
   loader does not search Ubuntu system dirs, and DT_RUNPATH is not
   transitive.
2. Invoking the binary through `ld.so` directly breaks backend discovery
   (`/proc/self/exe` points at the loader, so `--list-devices` shows none).

Regenerate the store paths after profile updates (`ldd` output changes).
Verify with `~/.local/bin/llama-server --list-devices` expecting `CUDA0`.

### 3. Model download + integrity check (mandatory)

```bash
aria2c -x16 -s16 -d ~/models -o Qwen3-8B-Q4_K_M.gguf \
  "https://huggingface.co/Qwen/Qwen3-8B-GGUF/resolve/main/Qwen3-8B-Q4_K_M.gguf"
sha256sum ~/models/Qwen3-8B-Q4_K_M.gguf
# compare with x-linked-etag from: curl -sI -L <url> | grep -i x-linked-etag
```

**Never resume a killed download blindly.** A `curl -C -` resumed after a
server/machine restart produced a file with the right size but wrong
SHA-256 — it loaded fine and generated garbage in Chinese on both CUDA and
CPU backends while the same weights via Ollama were coherent. If the hash
mismatches, delete and download clean (aria2's own resume is safer).

### 4. Configure and start

`~/.config/llama-server/model.env` (machine-local, not in git; template in
`programs/llama-server.nix`):

```ini
LLAMA_MODEL_PATH=/home/brantes/models/Qwen3-8B-Q4_K_M.gguf
LLAMA_ALIAS=local-coder
LLAMA_HOST=127.0.0.1
LLAMA_PORT=8080
LLAMA_NGL=99
LLAMA_CTX_SIZE=16384
LLAMA_PARALLEL=1
LLAMA_CACHE_TYPE_K=q8_0
LLAMA_CACHE_TYPE_V=q8_0
LLAMA_CACHE_REUSE=256
LLAMA_THREADS=8
LLAMA_EXTRA_ARGS=--alias local-fast
```

```bash
systemctl --user enable --now llama-server.service
curl 127.0.0.1:8080/health        # {"status":"ok"} once loaded (503 while loading)
```

The unit has `ConditionPathExists=model.env`, so it stays inactive until
the env file exists. Switching models later: edit `LLAMA_MODEL_PATH`
(backup first), restart the unit — aliases stay the same, OpenCode needs
no changes. Between the two local runtimes, only one server should hold
the model in VRAM at a time (8 GB total).

### 5. Expose to the notebook (Tailscale)

Desktop: `llm-expose` (`tailscale serve --bg --tcp=8080 tcp://127.0.0.1:8080`),
tailnet-only. Notebook: `llm-tunnel`
(`ssh -f -N -L 8080:127.0.0.1:8080 brantes@desktop`) — `-f` forks after
auth so the prompt returns; the plain `-N` form is silent and blocks the
terminal while open (expected, not hung). Close with
`pkill -f "ssh -f -N -L 8080"`.

SSH reaches the desktop through the `Host desktop` block in
`programs/openssh.nix` (`ProxyCommand ... tailscale nc`), because WSL with
userspace Tailscale has no kernel route/DNS for MagicDNS names. The
desktop sshd (`:22`) and the notebook's key in the desktop's
`authorized_keys` are prerequisites (sops templates in both machine
configs). Bare `opencode -m ...` does not exist: use
`opencode run -m llama-local/local-coder "<prompt>"` or pick the model
with `/models` inside the TUI.

## 24/7 autonomous task queue

```mermaid
stateDiagram-v2
    [*] --> Inbox
    Inbox --> HealthCheck : agent-task-runner.timer (flock)
    HealthCheck --> Inbox : Local down and no fallback (deferred)
    HealthCheck --> Running : Local healthy or cloud fallback
    Running --> VerifyGate : opencode run in disposable clone
    VerifyGate --> Committed : verify_cmd passed
    VerifyGate --> CleanupFailed : verify_cmd failed
    Committed --> Done : fetch branch agent-task/id into source repo, remove clone
    CleanupFailed --> Failed : remove clone, main repo untouched
    Done --> [*]
    Failed --> [*]
```

```bash
agent-task add \
  --repo ~/projects/my-app \
  --prompt "Add unit tests for parser.py" \
  --verify "pytest -q" \
  --allow-fallback \
  --fallback-model google/gemini-3.8-flash
agent-task status
git -C ~/projects/my-app diff main..agent-task/<id>
```

Isolation (learned the hard way — do not regress):

- Tasks run in a **local `git clone --local`** of the repo, not a linked
  worktree: OpenCode resolves the project root via the git common dir and
  a linked worktree leaks writes into the main checkout. On verified
  success the branch is fetched back (`git fetch <clone> <branch>:<branch>`);
  the clone is then deleted. `main` is never checked out or committed to.
- The executor calls `opencode run --standalone` with **`PWD` set to the
  clone dir** in the environment. Without `--standalone` it reuses the
  caller session's daemon; without the `PWD` override it derives the
  project directory from the inherited `$PWD` and writes into the
  caller's home directory. Subprocess `cwd=` alone is not sufficient.
- The verify gate is mandatory in practice: no commit on the agent branch
  unless `verify_cmd` exits 0 in the clone. Raise `--timeout` above the
  900 s default for large/slow tasks.

## Disk operations (WSL vhdx on C:)

The Ubuntu `ext4.vhdx` lives on C: and grows with everything downloaded or
built inside WSL (models, Nix store, caches). When C: filled to ~1 GB
free, WSL failed catastrophically and repeatedly (VM restarts mid-command).
Keep headroom:

- Periodically: `uv cache clean`, `pip` cache purge,
  `home-manager expire-generations "-3 days"`, `nix-store --gc`
  (one pass freed ~21 GB of store paths; caches ~35 GB).
- Large files that do not need WSL-native speed (GGUF models) can live on
  D: — `~/models` is a symlink to `/mnt/d/models`. Note `ln -s` into an
  existing empty directory creates the link *inside* it; remove the
  directory first.
- Reclaim from Windows (PowerShell as Admin): `wsl --shutdown`, then
  diskpart `select vdisk file="…\LocalState\ext4.vhdx"` →
  `attach vdisk readonly` → `compact vdisk` → `detach vdisk`.
  Deletions inside WSL only return C: space after compaction.
  Alternative: move the whole distro to D: with
  `wsl --export/--unregister/--import`.
- Docker Desktop's `docker_data.vhdx` on C: does not shrink on its own;
  prune from Docker Desktop when actually used.

## Troubleshooting

- **`error: invalid argument: --no-mmap`** — b13171 removed the flag;
  use `--load-mode none` (serve.py `LLAMA_NO_MMAP=1` already maps to it).
- **Model loads (`/health` 200) but answers garbage / wrong language** —
  suspect file corruption first: SHA-256 the GGUF against the HF
  `x-linked-etag`. Also compare against another runtime (Ollama) with the
  same weights to isolate serving vs. weights.
- **`--list-devices` shows `(none)`** — binary launched through `ld.so`
  directly (backend scan uses `/proc/self/exe`); exec the real patched
  binary via the wrapper instead.
- **Loads/benches seem frozen for hours** — this machine suspends between
  sessions; wall-clock jumps in logs are suspend, not hangs. Prefer
  background runs and short health checks; expect suspends to inflate
  wall-clock tok/s measurements (use `timings` from an awake run).
- **WSL “catastrophic” restarts under load** — check C: free space first
  (`df -h /mnt/c`), then RAM pressure (`free -h`; a `--load-mode none`
  MoE server can hold ~9.6 GB RSS of an 11.7 GB VM).
