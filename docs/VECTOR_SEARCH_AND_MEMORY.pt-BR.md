# Busca Vetorial e Memoria Semantica para Agentes de IA

[English version](./VECTOR_SEARCH_AND_MEMORY.md)

## Visao Geral

Para minimizar o consumo de tokens/quota no Antigravity (`agy`), `opencode` e futuros agentes compativeis com MCP, este ambiente configura uma stack vetorial local em duas camadas, sem custos de API e sem containers Docker:

1. **`cocoindex-code` (Busca Semantica de Codigo com AST):**
   - Divide o codigo-fonte por fronteiras sintaticas (funcoes, classes, modulos) via Tree-sitter e indexa incrementalmente em `.cocoindex_code/` (ignorado globalmente pelo Git em `programs/git.nix`).
   - Retorna caminhos e intervalos de linhas exatos para que os agentes leiam trechos de 20 linhas em vez de arquivos inteiros.
2. **`qdrant-memory` (`pkgs.qdrant` + `mcp-server-qdrant`):**
   - Armazena e recupera decisoes arquiteturais entre projetos, causas-raiz de bugs e convencoes de ambiente usando FastEmbed ONNX local (`BAAI/bge-small-en-v1.5`).

## Arquitetura e Future-Proofing

```mermaid
flowchart LR
    CLIENTS["agy + opencode"] --> NIX["programs/mcp.nix (LD_LIBRARY_PATH: libstdc++, zlib)"]

    NIX --> COCO["~/.agents/mcp/cocoindex_mcp.py"]
    COCO --> GIT_CHK{"Dentro de Repo Git (nao $HOME)?"}
    GIT_CHK -->|Sim| COCO_SRV["cocoindex-code serve (Tree-sitter AST)"]
    COCO_SRV --> IDX[".cocoindex_code/ (ignorado globalmente no Git)"]
    GIT_CHK -->|"Nao ($HOME)"| IDLE["Fallback Ocioso JSON-RPC (sem indexar)"]

    NIX --> QWRAP["~/.agents/mcp/qdrant_mcp.py"]
    QWRAP --> TCP_CHK{"127.0.0.1:6333 acessivel?"}
    TCP_CHK -->|Sim| QSVC["qdrant.service (daemon Rust, multi-sessao)"]
    TCP_CHK -->|Nao| QEMB["Fallback embedded (~/.local/share/qdrant-mcp-embedded)"]
    QSVC --> FASTEMB["FastEmbed ONNX (BAAI/bge-small-en-v1.5)"]
    QEMB --> FASTEMB
```

Os dois servidores seguem o padrao **Thin Wrapper + Nix Declarativo** usado em `~/.agents/hooks`:

- **Wrappers agnosticos de agente (`~/.agents/mcp/`):**
  - `cocoindex_mcp.py`: detecta a raiz do repositorio Git atual, recusa indexar `$HOME` (respondendo em modo ocioso JSON-RPC quando aberto fora de um projeto), adiciona suporte a `.nix` automaticamente e inicia o `cocoindex-code` via `uvx`.
  - `qdrant_mcp.py`: conecta ao servico `systemd --user` nativo do `qdrant` em Rust (`http://127.0.0.1:6333`), permitindo multiplas sessoes simultaneas (`agy`, `opencode`, subagentes) sem conflito de lock em disco, com fallback automatico para `~/.local/share/qdrant-mcp-embedded` se o servico nao estiver ativo.
- **Compatibilidade de wheels no Nix (`programs/mcp.nix`):**
  - Injeta `LD_LIBRARY_PATH` com `stdenv.cc.cc.lib` (`libstdc++.so.6`) e `zlib` (`libz.so.1`) apenas no escopo dos processos MCP (sem poluir o ambiente global do shell).
  - Desativa automaticamente os servidores vetoriais locais em alvos `android` (Termux).

## Operacao e Verificacao

Verificar status do servico Qdrant local:

```bash
systemctl --user status qdrant.service
```

Executar testes unitarios dos wrappers MCP:

```bash
uv run --with pytest pytest ~/.agents/mcp/tests -v
```

Pre-indexar manualmente um repositorio grande (opcional — o `cocoindex-code` tambem indexa incrementalmente em background):

```bash
COCOINDEX_CODE_EXTRA_EXTENSIONS=nix uvx --prerelease=allow --from "cocoindex-code[embeddings-local]" cocoindex-code index
```
