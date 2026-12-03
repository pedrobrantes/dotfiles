# Inferencia LLM Local e Stack Agentica 24/7

[English version](./LOCAL_LLM_AGENTIC.md)

## Arquitetura

Esta configuracao transforma o PC desktop com RTX 3060 Ti (8GB VRAM) (`x86_64.wsl.desktop` e `x86_64.linux.desktop`) em um servidor privado OpenAI-compatible (`llama-server`) usado tanto por tarefas locais 24/7 quanto pelo notebook de 20GB RAM (`x86_64.wsl.notebook`) via Tailscale.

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
