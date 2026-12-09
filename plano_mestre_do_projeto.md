# Plano Mestre do Projeto: NetDiag Agent (`net-diag-agent`)

> **Documento de Referência Técnica**  
> **Objetivo:** Construir um Agente Autônomo de Diagnóstico de Rede e Conectividade em Python com *Tool Calling* (Function Calling), saídas estruturadas e geração de laudos técnicos.  
> **Foco de Portfólio:** Engenharia de IA Aplicada, Automação de Operações de TI (NetOps) e Suporte Técnico Inteligente (Service Desk N1/N2).

---

## 1. Visão Geral e Problema Resolvido

### Contexto
No dia a dia de suporte técnico (Service Desk N1/N2) e operação de redes, diagnósticos iniciais costumam ser manuais, repetitivos e fragmentados entre vários comandos (`ping`, `nslookup`, testes de porta, rotas). Além disso, o escalonamento de chamados entre N1 e N2 frequentemente carece de evidências técnicas organizadas.

### Solução
O **NetDiag Agent** recebe uma solicitação em linguagem natural (ex.: *"O sistema interno não abre, verifique DNS, latência e porta 443 do host X"*), decide autonomamente quais ferramentas de diagnóstico executar, coleta os resultados reais do sistema operacional, interpreta as métricas e gera um **laudo técnico estruturado** com hipóteses de causa raiz e próximos passos.

### Evolução Planejada (Roadmap em Fases)
- **Fase 1 (MVP — Atual):** Agente CLI com *Tool Calling* real de rede, validação Pydantic e relatórios em Markdown/JSON.
- **Fase 2 (Expansão RAG):** Integração com base de conhecimento técnica (manuais ITIL, procedimentos de VPN/LAN/WAN) e interface web em Streamlit.
- **Fase 3 (Qualidade & CI/CD):** Suíte de testes automatizados (`pytest`) e avaliação de confiabilidade do agente (*LLM-as-a-Judge*).

---

## 2. Arquitetura e Fluxo de Execução

```text
[Usuário (CLI)]
      │  "Verifique conectividade e latência para X"
      ▼
[Agent Loop (agent.py)] ◄───► [LLM API (Tool Calling)]
      │
      ├──► Validação de Argumentos (Pydantic / schemas.py)
      │
      ├──► Execução Segura de Ferramentas (tools/)
      │       ├── check_dns(host)
      │       ├── ping_host(host, count)
      │       ├── check_tcp_port(host, port)
      │       └── trace_route(host)
      │
      ▼
[Laudo Estruturado (DiagnosisReport)]
      │
      ├──► Exibição formatada no terminal (Rich)
      └──► Exportação automática (reports/*.md e *.json)
```

### Princípios Arquiteturais
1. **Determinismo nas Ferramentas:** O LLM nunca gera comandos shell livres. Ele escolhe funções Python pré-definidas com parâmetros estritamente validados.
2. **Zero Alucinação de Métricas:** O modelo é instruído a basear conclusões exclusivamente nos retornos reais das ferramentas. Se um teste falhar ou der *timeout*, isso deve constar explicitamente no laudo.
3. **Observabilidade:** Cada chamada de ferramenta (*tool call*) e seu respectivo retorno são registrados e exibidos ao usuário durante a execução.

---

## 3. Stack Tecnológica

- **Linguagem:** Python 3.11+
- **Validação e Contratos de Dados:** `pydantic` (v2)
- **Orquestração / LLM SDK:** `google-genai` (Gemini) ou `openai` (compatível com *Function Calling* nativo)
- **Interface de Terminal (CLI):** `rich`
- **Configuração:** `python-dotenv`
- **Testes:** `pytest`
- **Empacotamento (opcional na Fase 1):** `Docker`

---

## 4. Estrutura de Diretórios

```text
net-diag-agent/
├── .env                    # Chaves de API (NÃO versionar)
├── .env.example            # Modelo de variáveis de ambiente
├── .gitignore              # Ignora .venv, .env, __pycache__, reports/*.json
├── PROJECT_PLAN.md         # Este documento de referência
├── README.md               # Apresentação do projeto para o GitHub
├── requirements.txt        # Dependências fixadas
├── src/
│   └── net_diag_agent/
│       ├── __init__.py
│       ├── config.py       # Configurações globais, timeouts e limites
│       ├── schemas.py      # Modelos Pydantic (inputs das tools e laudo final)
│       ├── agent.py        # System prompt, registro de tools e loop do agente
│       ├── cli.py          # Ponto de entrada via terminal e exportação
│       └── tools/
│           ├── __init__.py
│           ├── network.py      # Ping (latência/perda) e resolução DNS
│           └── connectivity.py # Teste de porta TCP/TLS e traceroute
├── reports/                # Laudos gerados automaticamente (.md / .json)
└── tests/                  # Testes unitários das ferramentas e validações
    └── test_tools.py
```

---

## 5. Especificação das Ferramentas (Tools)

| Função | Módulo | Parâmetros | Retorno Esperado | Objetivo no Diagnóstico |
| :--- | :--- | :--- | :--- | :--- |
| `check_dns` | `tools/network.py` | `host: str` | `resolved_ips`, `latency_ms`, `success`, `error` | Isolar falhas de resolução de nomes vs. queda de rede. |
| `ping_host` | `tools/network.py` | `host: str`, `count: int = 4` | `packet_loss_pct`, `min_ms`, `avg_ms`, `max_ms`, `success` | Medir alcançabilidade, latência e estabilidade do link. |
| `check_tcp_port` | `tools/connectivity.py` | `host: str`, `port: int` | `is_open: bool`, `latency_ms`, `error` | Verificar se o serviço/aplicação está escutando (ex: 80, 443, 22, 3389). |
| `trace_route` | `tools/connectivity.py` | `host: str`, `max_hops: int = 15` | `hops: list[dict]`, `completed: bool` | Identificar em qual salto o pacote para ou sofre alta latência. |

---

## 6. Regras de Segurança e Limites Operacionais

- **Sanitização de Entrada:** Validar formatos de domínio e IPv4/IPv6 antes de executar qualquer chamada de rede ou subprocesso (`subprocess.run` sempre com `shell=False` e lista de argumentos).
- **Timeouts Rígidos:**
  - DNS e Porta TCP: máximo `3.0s`
  - Ping: máximo `1.5s` por pacote (limite de `1` a `10` pacotes)
  - Traceroute: máximo `15s` no total
- **Limite de Iterações do Agente:** Máximo de `8` passos de *tool calling* por consulta para evitar loops infinitos e controle de custo de API.

---

## 7. Checklist de Execução (Fase 1 — MVP)

- [ ] **Etapa 1 — Setup:** Criar estrutura de pastas, ambiente virtual (`.venv`), `.gitignore`, `.env.example` e `requirements.txt`.
- [ ] **Etapa 2 — Config & Schemas:** Implementar `config.py` e `schemas.py` com Pydantic.
- [ ] **Etapa 3 — Tools Puras:** Implementar e testar isoladamente `network.py` e `connectivity.py` (garantir compatibilidade Windows/Linux).
- [ ] **Etapa 4 — Core do Agente:** Construir `agent.py` com *system prompt* técnico, registro de ferramentas e loop de execução.
- [ ] **Etapa 5 — CLI & Relatórios:** Criar `cli.py` com visualização limpa no terminal (`rich`) e exportação para `reports/`.
- [ ] **Etapa 6 — Testes & Validação:** Criar testes unitários básicos em `tests/` e validar cenários reais (host válido, DNS inválido, porta fechada, timeout).
- [ ] **Etapa 7 — Documentação Final:** Escrever `README.md` com arquitetura, exemplos de uso e publicar no GitHub.

---

## 8. Critérios de Pronto (Definition of Done)

O MVP da Fase 1 será considerado concluído quando:
1. O usuário puder rodar um comando no terminal descrevendo um sintoma de rede em português.
2. O agente selecionar e executar pelo menos 2 ferramentas reais em sequência lógica (ex.: DNS → Ping → Porta).
3. O sistema lidar sem travar com erros esperados (host inexistente, porta fechada, falta de resposta).
4. Um arquivo de relatório legível em Markdown for salvo automaticamente na pasta `reports/`.