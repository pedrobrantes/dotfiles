# Local LLM Inference & 24/7 Agentic Stack

[Versao em Portugues (PT-BR)](./LOCAL_LLM_AGENTIC.pt-BR.md)

## Architecture

This setup turns the 8GB VRAM RTX 3060 Ti desktop (`x86_64.wsl.desktop` and `x86_64.linux.desktop`) into a private, OpenAI-compatible inference server (`llama-server`) used by both local 24/7 tasks and remote clients like the 20GB RAM notebook (`x86_64.wsl.notebook`) over Tailscale.

```mermaid
flowchart LR
    subgraph NB["Notebook (20GB RAM, WSL2)"]
        NB_OC["opencode client"] --> TUN["llm-tunnel (SSH -L 8080)"]
    end

    subgraph DESK["Desktop PC (RTX 3060 Ti 8GB + 16GB RAM)"]
        TS["llm-expose (tailscale serve)"] --> SRV["llama-server.service (127.0.0.1:8080)"]
        TMR["agent-task-runner.timer (5m)"] --> RUN["task_runner.py"]
        RUN --> WT["opencode run (git worktree)"]
        WT --> SRV
    end

    subgraph CLOUD_GRP["Cloud"]
        CLOUD["Google AI Pro / Gemini API"]
    end

    TUN --> TS
    NB_OC -. "complex tasks" .-> CLOUD
    WT -. "optional fallback" .-> CLOUD
```

```mermaid
flowchart TB
    BENCH["llm-bench (auto-tuner)"] --> ENV["~/.config/llama-server/model.env"]

    subgraph VRAM["RTX 3060 Ti (8GB VRAM)"]
        ATTN["Attention + Shared Layers"]
        KV["Quantized KV Cache (q8_0, -fa on, 16k ctx)"]
        GPU_EXP["GPU MoE Experts"]
    end

    subgraph RAM["System RAM (WSL2 12GB / Arch 16GB)"]
        CPU_EXP["Offloaded MoE Experts (--n-cpu-moe N)"]
    end

    ENV --> GPU_EXP
    ENV --> CPU_EXP
```

- **Inference Server (`programs/llama-server.nix` + `~/.agents/local-llm/serve.py`):**
  - Binds strictly to `127.0.0.1:8080` (compatible with Tailscale `--tun=userspace-networking`).
  - Uses `-fa on`, `--cache-type-k q8_0 --cache-type-v q8_0`, `--cache-reuse 256`, `--jinja` tool calling, `--parallel 1`, and MoE CPU-expert offloading (`--n-cpu-moe`).
  - Installs cached `pkgs.llama-cpp` from nixpkgs by default so CI remains fast and never compiles CUDA from source. On the GPU desktop, install a prebuilt CUDA `llama-server` release into `~/.local/bin/` (which `serve.py` and `bench.py` automatically prefer over `PATH`).
- **Auto-Tuner (`~/.agents/local-llm/bench.py`, alias `llm-bench`):**
  - Checks WSL2 exposed RAM (warns if below 11 GB) and sweeps `--n-cpu-moe` to write `~/.config/llama-server/model.env`.
- **Hybrid `opencode` Profiles (`programs/opencode.nix`):**
  - Exposes `llama-local/local-coder` and `llama-local/local-fast` alongside `google/...` cloud models.
- **24/7 Worktree Task Runner (`~/.agents/local-llm/task_runner.py`, alias `agent-task`):**
  - Driven every 5 minutes by `agent-task-runner.timer` (`systemd --user`) on the desktop.
  - Executes queued jobs inside disposable Git worktrees on `agent-task/<id>` branches, gates commits behind `--verify`, and never touches `main` or pushes remotely.

## Desktop GPU Setup (WSL2 & Arch Linux)

### 1. WSL2 Memory Configuration (16GB PC)

WSL2 caps VM memory at ~50% (8GB) by default, which is too small for a 30B MoE Q4 GGUF alongside the OS. On Windows, create `C:\Users\<user>\.wslconfig`:

```ini
[wsl2]
memory=12GB
swap=8GB
```

Then restart WSL from PowerShell (`wsl --shutdown`) and verify with `llm-bench`.

### 2. Install Prebuilt CUDA `llama.cpp` Binary

Download the latest Linux x64 CUDA release from `ggml-org/llama.cpp` (or install `llama.cpp-cuda` on Arch Linux) and place `llama-server` and `llama-bench` inside `~/.local/bin/` (plus CUDA runtime libs if needed). `serve.py` and `bench.py` automatically prepend `/usr/lib/wsl/lib` to `LD_LIBRARY_PATH` when running inside WSL2.

### 3. Download a GGUF Model & Auto-Tune

Download a MoE coder model (such as `Qwen3-Coder-30B-A3B` in `IQ4_XS` / `Q4_K_M`, or a dense `7B-14B` `Q4_K_M` model) into `~/models/` and run:

```bash
llm-bench --model ~/models/Qwen3-Coder-30B-A3B-IQ4_XS.gguf --write-env
systemctl --user restart llama-server.service
systemctl --user status llama-server.service
```

### 4. Expose Privately to Notebook via Tailscale

On the desktop:

```bash
llm-expose
```

On the notebook (20GB RAM client), open a local tunnel when working remotely:

```bash
llm-tunnel
```

Then use local or cloud models transparently in `opencode`:

```bash
opencode -m llama-local/local-coder
opencode -m google/gemini-3.8-flash
```

## 24/7 Autonomous Task Queue

```mermaid
stateDiagram-v2
    [*] --> Inbox
    Inbox --> HealthCheck : agent-task-runner.timer (flock)
    HealthCheck --> Inbox : Local down and no fallback (deferred)
    HealthCheck --> Running : Local healthy or cloud fallback
    Running --> VerifyGate : opencode run in git worktree
    VerifyGate --> Committed : verify_cmd passed
    VerifyGate --> CleanupFailed : verify_cmd failed
    Committed --> Done : commit on agent-task/id and remove worktree
    CleanupFailed --> Failed : remove worktree and keep main clean
    Done --> [*]
    Failed --> [*]
```

Enqueue background tasks with a mandatory verification command:

```bash
agent-task add \
  --repo ~/projects/my-app \
  --prompt "Add unit tests for parser.py" \
  --verify "pytest -q" \
  --allow-fallback \
  --fallback-model google/gemini-3.8-flash
```

Inspect queue status and review completed branches:

```bash
agent-task status
git -C ~/projects/my-app diff main..agent-task/<id>
```
