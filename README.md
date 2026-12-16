# Train ticket assistant

A local command-line train-ticket agent built with LangGraph, LangChain RAG, and a Hugging Face chat model.

## What it does

- Searches train options through a ticket-platform adapter.
- Answers questions from the local FAQ using hosted Hugging Face embeddings and retrieval-augmented generation (RAG).
- Requires explicit confirmation before the booking adapter is called.
- Includes a mock ticket provider so the workflow can be explored before connecting a real platform.

The current provider is a demo: its trains, fares, and booking references are fictional. It does not connect to or purchase tickets from a real service.

## Setup

Use Python 3.10 or newer.

1. Install dependencies:

       pip install -r requirements.txt

2. Copy .env.example to .env:

       Copy-Item .env.example .env

3. For FAQ/RAG answers, set a Hugging Face token and a chat model in .env. The token must have permission to call Inference Providers. HF_MODEL_ID accepts a Hub model ID such as organization/model-name; append :provider to pin a provider. You can also set HF_PROVIDER separately.

   The default embedding model, Qwen/Qwen3-Embedding-8B, is called through Hugging Face's hosted embeddings API. Train search and mock booking work without a token or model configured.

4. Start the agent:

       python -m train_ticket_agent.cli

## Try it

Search with an ISO date:

    Find trains from Delhi to Mumbai on 2026-12-20 for 1 passenger

Select an option:

    book option 1

The graph pauses and shows the train and fare. Type CONFIRM to continue or CANCEL to stop. The current mock provider returns only a fictional demo booking reference.

Ask a FAQ question after configuring the Hugging Face token and model:

    How does confirmation work?

## Project layout

- train_ticket_agent/graph.py: LangGraph routing, RAG answer node, search, and approval-gated booking.
- train_ticket_agent/rag.py: Hugging Face hosted embeddings and LangChain in-memory vector retrieval.
- train_ticket_agent/platform.py: ticket-platform interface and demo implementation.
- train_ticket_agent/cli.py: command-line conversation loop.
- data/train_ticket_faq.md: demo retrieval corpus.

## Connect a real ticket platform

The platform adapter currently uses mock data. To connect a real service, implement TicketPlatform with its official search and booking APIs, then replace MockTicketPlatform in train_ticket_agent/cli.py. The graph keeps the explicit confirmation gate before calling book_ticket.

The real connector needs the platform's official API documentation, authentication method, train search/availability and fare endpoints, booking endpoint, required passenger fields, and a sandbox account or test environment. Keep API secrets in environment variables, not source files.
