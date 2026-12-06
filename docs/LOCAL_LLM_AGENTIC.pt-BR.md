# Inferencia LLM Local e Stack Agentica 24/7

[English version](./LOCAL_LLM_AGENTIC.md)

## Arquitetura

Esta configuracao transforma o PC desktop com RTX 3060 Ti (8GB VRAM) (`x86_64.wsl.desktop` e `x86_64.linux.desktop`) em um servidor privado OpenAI-compatible (`llama-server`) usado tanto por tarefas locais 24/7 quanto pelo notebook de 20GB RAM (`x86_64.wsl.notebook`) via Tailscale.

```mermaid
flowchart LR
    subgraph NB["Notebook (20GB RAM, WSL2)"]
        NB_OC["cliente opencode"] --> TUN["llm-tunnel (SSH -L 8080)"]
    end

    subgraph DESK["PC Desktop (RTX 3060 Ti 8GB + 16GB RAM)"]
        TS["llm-expose (tailscale serve)"] --> SRV["llama-server.service (127.0.0.1:8080)"]
        TMR["agent-task-runner.timer (5m)"] --> RUN["task_runner.py"]
        RUN --> WT["opencode run (git worktree)"]
        WT --> SRV
    end

    subgraph CLOUD_GRP["Nuvem"]
        CLOUD["Google AI Pro / Gemini API"]
    end

    TUN --> TS
    NB_OC -. "tarefas complexas" .-> CLOUD
    WT -. "fallback opcional" .-> CLOUD
```

```mermaid
flowchart TB
    BENCH["llm-bench (auto-tuner)"] --> ENV["~/.config/llama-server/model.env"]

    subgraph VRAM["RTX 3060 Ti (8GB VRAM)"]
        ATTN["Atencao + Camadas Compartilhadas"]
        KV["KV Cache Quantizado (q8_0, -fa on, 16k ctx)"]
        GPU_EXP["Experts MoE na GPU"]
    end

    subgraph RAM["RAM do Sistema (WSL2 12GB / Arch 16GB)"]
        CPU_EXP["Experts MoE na RAM (--n-cpu-moe N)"]
    end

    ENV --> GPU_EXP
    ENV --> CPU_EXP
```

- **Servidor de Inferencia (`programs/llama-server.nix` + `~/.agents/local-llm/serve.py`):**
  - Escuta apenas em `127.0.0.1:8080` (compativel com Tailscale `--tun=userspace-networking`).
  - Usa `-fa on`, KV cache quantizado (`--cache-type-k q8_0 --cache-type-v q8_0`), `--cache-reuse 256`, `--jinja` para tool calling, `--parallel 1` e offload parcial de experts MoE (`--n-cpu-moe`).
  - Instala `pkgs.llama-cpp` cacheado por padrao para manter o CI rapido sem compilar CUDA do zero. No desktop com GPU, instale um release pre-compilado com CUDA de `llama-server` em `~/.local/bin/` (que `serve.py` e `bench.py` priorizam automaticamente sobre o `PATH`).
- **Auto-Tuner (`~/.agents/local-llm/bench.py`, alias `llm-bench`):**
  - Verifica a RAM exposta no WSL2 (alerta se menor que 11 GB) e testa valores de `--n-cpu-moe` para gravar `~/.config/llama-server/model.env`.
- **Perfis Hibridos no `opencode` (`programs/opencode.nix`):**
  - Expoe `llama-local/local-coder` e `llama-local/local-fast` ao lado dos modelos em nuvem `google/...`.
- **Executor 24/7 em Worktrees (`~/.agents/local-llm/task_runner.py`, alias `agent-task`):**
  - Acionado a cada 5 minutos pelo `agent-task-runner.timer` (`systemd --user`) no desktop.
  - Executa tarefas em Git worktrees descartaveis na branch `agent-task/<id>`, exige passagem no `--verify` antes de commitar e nunca altera `main` nem faz push.

## Configuracao no Desktop com GPU (WSL2 e Arch Linux)

### 1. Memoria do WSL2 (PC de 16GB)

Por padrao o WSL2 limita a VM a ~50% da RAM (8GB), o que nao comporta um modelo MoE 30B Q4. No Windows, crie `C:\Users\<usuario>\.wslconfig`:

```ini
[wsl2]
memory=12GB
swap=8GB
```

Reinicie o WSL no PowerShell (`wsl --shutdown`) e confirme com `llm-bench`.

### 2. Instalar Binario `llama.cpp` com CUDA

Baixe o release pre-compilado Linux x64 CUDA do `ggml-org/llama.cpp` (ou instale `llama.cpp-cuda` no Arch Linux) e coloque `llama-server` e `llama-bench` em `~/.local/bin/`. O `serve.py` e o `bench.py` adicionam `/usr/lib/wsl/lib` ao `LD_LIBRARY_PATH` automaticamente no WSL2.

### 3. Baixar Modelo GGUF e Calibrar

Baixe um modelo MoE coder (ex.: `Qwen3-Coder-30B-A3B` em `IQ4_XS` / `Q4_K_M`, ou um modelo denso `7B-14B` `Q4_K_M`) em `~/models/` e execute:

```bash
llm-bench --model ~/models/Qwen3-Coder-30B-A3B-IQ4_XS.gguf --write-env
systemctl --user restart llama-server.service
systemctl --user status llama-server.service
```

### 4. Expor com Privacidade para o Notebook via Tailscale

No desktop:

```bash
llm-expose
```

No notebook (cliente de 20GB RAM), abra o tunel local quando for usar remotamente:

```bash
llm-tunnel
```

Depois escolha entre local e nuvem no `opencode`:

```bash
opencode -m llama-local/local-coder
opencode -m google/gemini-3.8-flash
```

## Fila Autonoma de Tarefas 24/7

```mermaid
stateDiagram-v2
    [*] --> Inbox
    Inbox --> HealthCheck : agent-task-runner.timer (flock)
    HealthCheck --> Inbox : Servidor local offline e sem fallback (adiada)
    HealthCheck --> Running : Servidor local saudavel ou fallback na nuvem
    Running --> VerifyGate : opencode run em git worktree
    VerifyGate --> Committed : verify_cmd passou
    VerifyGate --> CleanupFailed : verify_cmd falhou
    Committed --> Done : commit em agent-task/id e remove worktree
    CleanupFailed --> Failed : remove worktree mantendo main limpa
    Done --> [*]
    Failed --> [*]
```

Enfileire tarefas com comando obrigatorio de verificacao:

```bash
agent-task add \
  --repo ~/projects/meu-app \
  --prompt "Add unit tests for parser.py" \
  --verify "pytest -q" \
  --allow-fallback \
  --fallback-model google/gemini-3.8-flash
```

Acompanhe a fila e revise as branches geradas:

```bash
agent-task status
git -C ~/projects/meu-app diff main..agent-task/<id>
```
