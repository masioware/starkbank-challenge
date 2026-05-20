# Stark Bank Challenge

Integração assíncrona com a API do Stark Bank. A aplicação emite invoices periodicamente, recebe callbacks de pagamento via webhook e executa transferências automaticamente.

---

## Sumário

- [Visão Geral](#visão-geral)
- [Fluxo Principal](#fluxo-principal)
- [Rodando Localmente](#rodando-localmente)
- [Variáveis de Ambiente](#variáveis-de-ambiente)
- [Testes](#testes)
- [Arquitetura](#arquitetura)
- [Banco de Dados](#banco-de-dados)
- [Decisões de Design](#decisões-de-design)

---

## Visão Geral

| | |
|---|---|
| **Runtime** | Python 3.14 |
| **Framework** | FastAPI + FastStream |
| **Banco de dados** | PostgreSQL (SQLModel + asyncpg + Alembic) |
| **Broker** | Redis Streams |
| **Autenticação** | ECDSA (chave privada via env var) |
| **Deploy** | Docker (multi-stage build) |

---

## Fluxo Principal

```
┌─────────────────────────────────────────────────────────┐
│                     Stark Bank API                      │
└─────────┬─────────────────────────────┬─────────────────┘
          │ 1. cria Invoices             │ 3. POST /webhook
          │    (a cada 3h, 8 ciclos)     │    (invoice paga)
          │                  ┌───────────▼──────────────────┐
          │                  │      POST /webhook           │
          │                  │                              │
          │                  │  1. valida assinatura ECDSA  │
          │                  │  2. publica no Redis Stream  │
          │                  │  3. marca event_id no DB     │
          │                  │  4. responde HTTP 200        │
          │                  └───────────┬──────────────────┘
          │                              │ 4. invoice:credited
          │                              │    (Redis Stream)
          │                  ┌───────────▼───────────────────┐
asyncio   │                  │     Stream Consumer           │
Task      │                  │                               │
(lifespan)│                  │  1. fee guard (amount > fee)  │
          │                  │  2. idempotência por event_id │
          │                  │  3. 3 tentativas + DLQ        │
          └─────────────────>│  4. cria Transfer via SDK     │
                             │  5. salva registro no DB      │
                             └───────────────────────────────┘
```

---

## Rodando Localmente

**Pré-requisitos**: Docker, Python 3.14, Poetry.

### 1. Infraestrutura

```bash
docker compose -f .docker/docker-compose.yml up -d postgres redis
```

### 2. Dependências

```bash
poetry install
```

### 3. Variáveis de ambiente

```bash
cp .env.example .env
# edite .env com suas credenciais do Stark Bank
```

### 4. Migrations

```bash
alembic upgrade head
```

### 5. Aplicação

```bash
uvicorn app:create_app --factory --reload
```

A API estará disponível em `http://localhost:8000`.

### Via Docker (stack completa)

```bash
docker compose -f .docker/docker-compose.yml up --build
```

---

## Variáveis de Ambiente

| Variável | Obrigatória | Descrição |
|---|---|---|
| `STARK_PROJECT_ID` | Sim | ID do projeto no painel Stark Bank |
| `STARK_PRIVATE_KEY_BASE64` | Sim | Chave privada ECDSA em base64 (`base64 -w0 private-key.pem`) |
| `STARK_ENVIRONMENT` | Não | `sandbox` (padrão) ou `production` |
| `DATABASE_URL` | Sim | URL asyncpg do PostgreSQL |
| `REDIS_URL` | Sim | URL do Redis |
| `LOG_DEV` | Não | `true` (padrão) para logs coloridos, `false` para texto estruturado |

`pydantic-settings` valida todas as variáveis no startup — qualquer variável obrigatória ausente causa falha imediata com mensagem clara.

---

## Testes

```bash
# Unitários — não requerem infraestrutura
pytest tests/

# Integração — requerem PostgreSQL rodando
pytest tests/integration/

# Suite completa
pytest
```

Os testes de integração fazem skip automaticamente se o Postgres não estiver disponível. Uma base dedicada (`starktest`) é criada automaticamente.

| Suite | Testes | Infraestrutura |
|---|---|---|
| Unitários | 28 | Nenhuma (tudo mockado) |
| Integração | 17 | PostgreSQL real, SDK mockado |

---

## Arquitetura

### Estrutura de Diretórios

```
app/
├── __init__.py               ← create_app(): monta routers e lifespan
├── lifespan.py               ← startup/shutdown: Starkbank, Redis, scheduler
├── adapters/
│   ├── database.py           ← engine, async_session (SQLModel), get_session
│   ├── queue.py              ← FastStream RedisRouter, constantes STREAM/DLQ/GROUP
│   └── starkbank.py          ← init_starkbank(): autentica com project + chave ECDSA
├── controllers/
│   ├── health.py             ← GET /health
│   ├── webhook.py            ← POST /webhook
│   └── consumer.py           ← subscriber do Redis Stream (FastStream)
├── models/
│   ├── invoice.py            ← InvoiceRecord (tabela invoices)
│   ├── processed_event.py    ← ProcessedEvent (tabela processed_events)
│   └── transfer.py           ← TransferRecord (tabela transfers)
├── repositories/
│   ├── invoice.py            ← save_invoices, get_completed_cycles, get_last_cycle_time
│   └── transfer.py           ← find_by_event_id, save
├── schemas/
│   ├── health.py             ← HealthResponse, RedisStatus, SchedulerStatus
│   ├── invoice.py            ← Invoice, CreditedInvoice
│   └── recipient.py          ← Recipient
├── services/
│   ├── events.py             ← process(): valida, publica, deduplica
│   ├── scheduler.py          ← run_cycle(): geração e emissão de invoices
│   └── transfer.py           ← execute(): cria starkbank.Transfer
└── utils/
    ├── environment.py        ← Settings (pydantic-settings)
    └── logging.py            ← configure_logging(), intercept handler
```

### Scheduler de Invoices

Emite 8–12 invoices a cada 3 horas durante 8 ciclos (24 horas), implementado como `asyncio.Task` no lifespan do FastAPI.

**Persistência entre reinicios**: ao iniciar, consulta `MAX(cycle)` na tabela `invoices` para determinar quantos ciclos já foram concluídos. Se houver ciclos anteriores, calcula o tempo do último `created_at` e aguarda o intervalo restante antes de continuar — nunca re-executa ciclos já registrados.

```
startup
  └─ get_completed_cycles() → N ciclos no DB
       ├─ N >= 8 → encerra (ciclos completos)
       ├─ N > 0  → aguarda intervalo restante (last_time + 3h - now)
       └─ continua a partir do ciclo N+1
```

| Parâmetro | Valor |
|---|---|
| Ciclos totais | 8 (24h) |
| Intervalo entre ciclos | 3 horas |
| Invoices por ciclo | 8 a 12 |
| Valor mínimo | R$ 10,00 |
| Valor máximo | R$ 1.000,00 |

Destinatários gerados com `Faker("pt_BR")`: nome completo aleatório + CPF válido formatado.

### Webhook Handler

Recebe callbacks do Stark Bank, valida autenticidade e enfileira para processamento assíncrono.

**Sequência**:

1. `starkbank.event.parse(body, signature)` via `asyncio.to_thread` — assinatura ECDSA inválida → HTTP 400
2. Filtra: apenas `subscription == "invoice"` e `log.type == "credited"`
3. **Publica** `CreditedInvoice` no Redis Stream
4. **Marca** `event_id` em `processed_events` — `IntegrityError` indica duplicata; consumer é idempotente

> **Por que publicar antes de marcar?** Se a publicação falhar, o evento não é marcado — o Stark Bank pode retentar. Na ordem inversa (marcar → publicar), uma falha na publicação perderia o evento silenciosamente.

### Transfer Consumer

Consome eventos do stream e executa a transferência para a conta destino.

**Sequência**:

1. **Fee guard** — `net_amount = amount - fee`. Se `≤ 0`, descarta sem registrar.
2. **Idempotência** — busca `TransferRecord` por `event_id`. Se existe, encerra.
3. **Retry loop** (até 3 tentativas):
   - Sucesso → `TransferRecord(status="created")`, retorna `None`
   - `StarkInputError` (erro permanente) → para imediatamente
   - Outra exceção → tenta novamente
4. **Falha total** → `TransferRecord(status="error")` + publica no DLQ

**Destino fixo** (Stark Bank S.A. — Banco de Investimento, CNPJ 20.018.183/0001-80).

### Health Endpoint

```
GET /health
```

```json
{
  "status": "ok",
  "redis": { "connected": true },
  "scheduler": {
    "running": true,
    "cycles_completed": 3,
    "cycles_remaining": 5
  }
}
```

`status` é `"degraded"` se o Redis não responder ao ping. Reutiliza a conexão existente do broker FastStream (sem abrir nova conexão).

### SDK Starkbank — Chamadas Síncronas

O SDK oficial é bloqueante. Todas as chamadas usam `asyncio.to_thread` para não bloquear o event loop:

```python
event  = await asyncio.to_thread(starkbank.event.parse, body, signature)
raw    = await asyncio.to_thread(starkbank.invoice.create, drafts)
result = await asyncio.to_thread(starkbank.transfer.create, [transfer])
```

---

## Banco de Dados

PostgreSQL com três tabelas:

| Tabela | Modelo | Responsabilidade |
|---|---|---|
| `invoices` | `InvoiceRecord` | Auditoria dos ciclos; fonte de verdade do scheduler |
| `processed_events` | `ProcessedEvent` | Idempotência dos webhooks |
| `transfers` | `TransferRecord` | Registro de transferências; idempotência do consumer |

**Constraints**:

- `invoices.stark_id UNIQUE` — sem duplicatas na emissão
- `processed_events.event_id UNIQUE` — idempotência do webhook
- `transfers.event_id UNIQUE` — idempotência do consumer (double-spend prevention)
- `invoices.status CHECK IN ('created')`
- `transfers.status CHECK IN ('created', 'error')`

Migrations gerenciadas com Alembic, executadas automaticamente no startup do container.

---

## Serviços Docker

| Serviço | Porta | Descrição |
|---|---|---|
| `starkbank-app` | 8000 | Aplicação FastAPI |
| `starkbank-postgres` | 5432 | PostgreSQL |
| `starkbank-redis` | 6379 | Redis |
| `starkbank-redis-commander` | 8081 | UI web para o Redis |

**Webhook em desenvolvimento**: use ngrok ou Cloudflare Tunnel apontando para `localhost:8000/webhook`.

---

## Decisões de Design

| Decisão | Escolha | Alternativa | Motivo |
|---|---|---|---|
| Arquitetura | Monolito em camadas | Microsserviços | Menor complexidade operacional |
| Async webhook | Redis Streams | Chamada síncrona direta | Responde 200 imediatamente; retry independente |
| Broker | Redis Streams + FastStream | RabbitMQ, Celery | Redis já na stack; consumer groups nativos |
| Banco de dados | PostgreSQL | SQLite, MongoDB | ACID; constraints UNIQUE para idempotência |
| Scheduler | `asyncio.Task` no lifespan | APScheduler, Celery Beat | Sem dependência extra; persistência via DB |
| Configuração | pydantic-settings | python-dotenv | Validação de tipos e falha rápida no startup |
