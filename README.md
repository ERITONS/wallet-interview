# Wallet Interview Challenge

Projeto técnico de entrevista. Construa uma **Carteira Digital** em Python com:

- API REST (FastAPI + PostgreSQL)
- Integração com gateway de pagamento (Stripe ou Mercado Pago)
- Agente de IA para consultas em linguagem natural (Anthropic Claude com tool use)

---

## Leia antes de começar

| Documento | Conteúdo |
|---|---|
| [docs/BUSINESS_SPEC.md](docs/BUSINESS_SPEC.md) | O que construir — regras de domínio, requisitos funcionais, especificação do agente |
| [docs/TECHNICAL_SPEC.md](docs/TECHNICAL_SPEC.md) | Stack sugerida, estrutura de projeto, padrões de design |

---

## Como começar

```bash
cp .env.example .env        # preencha suas chaves de API
docker compose up --build   # sobe a API + PostgreSQL
```

A API estará disponível em `http://localhost:8000`.  
Documentação interativa em `http://localhost:8000/docs`.

---

## O que já está aqui

O repositório inclui:

- `src/` — skeleton com modelos, schemas e rotas. **Toda a lógica de negócio é `raise NotImplementedError`** — sua missão é implementá-la.
- `tests/` — estrutura de testes com casos nomeados para guiar a cobertura.
- `pyproject.toml`, `Dockerfile`, `docker-compose.yml` — prontos para uso.

---

## Entregáveis

1. **Implementação funcional** que sobe com `docker compose up`
2. **Testes** — unitários para a lógica de domínio (sem DB) e ao menos um teste de integração ponta a ponta
3. **Seção no README** explicando as escolhas de design feitas (gateway escolhido, decisões de arquitetura, trade-offs)

---

## Prazo estimado

4–8 horas. Priorize correção e clareza em vez de completude. Uma implementação parcial bem projetada vale mais do que uma implementação completa e apressada.

---

## Restrições

- Python 3.11+
- Deve rodar via Docker — sem dependências no host
- Use LangChain para o agente — o provider de LLM deve ser trocável via configuração
- Sem frontend — apenas a API

---

## Decisões de Design

- O gateway implementado é um adaptador local compatível com a interface `PaymentGateway`. Ele gera referências de depósito/saque e valida webhooks com HMAC SHA-256 usando `STRIPE_WEBHOOK_SECRET`, evitando chamadas externas em desenvolvimento e testes.
- A autenticação usa JWT HS256 com `python-jose`; o registro cria automaticamente uma carteira ativa por usuário.
- As mutações de saldo ficam em `WalletService`; as rotas apenas autenticam, chamam o serviço e traduzem erros de domínio para HTTP.
- Depósitos começam como transações `PENDING` e só alteram saldo no webhook confirmado. Webhooks são idempotentes para transações já terminais.
- Saques debitam o saldo imediatamente como reserva; se o gateway/webhook falhar, o valor é devolvido.
- Transferências internas criam duas transações `TRANSFER_DEBIT` e `TRANSFER_CREDIT` vinculadas por `counterpart_transaction_id`.
- O agente usa LangChain e ferramentas fechadas sobre `user_id`, garantindo que consultas de saldo, histórico, agregações e detalhes sejam sempre escopadas ao usuário autenticado.
- O provider do agente é escolhido por `LLM_PROVIDER`. A implementação suporta `anthropic`, `openai` e `gemini` via adapters oficiais do LangChain.
- Para simplificar a entrega, o schema é criado no startup via SQLAlchemy `create_all`; em produção eu substituiria isso por Alembic.

## Configuração do Agente

Anthropic:

```env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-6
LLM_API_KEY=sk-ant-sua-chave
```

OpenAI:

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-sua-chave-openai
```

Gemini:

```env
LLM_PROVIDER=gemini
LLM_MODEL=gemini-1.5-flash
LLM_API_KEY=sua-chave-google-ai-studio
```
