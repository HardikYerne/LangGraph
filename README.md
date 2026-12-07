# Train ticket assistant

A local command-line train-ticket agent built with LangGraph, LangChain RAG, and a Hugging Face chat model.

## What it does

- Searches train options through a ticket-platform adapter.
- Answers questions from the local FAQ using Hugging Face embeddings and retrieval-augmented generation (RAG).
- Requires an explicit confirmation before the booking adapter is called.
- Includes a mock ticket provider so the workflow can be explored before connecting a real platform.

The current provider is a demo: its trains, fares, and booking references are fictional. It does not connect to or purchase tickets from a real service. The live platform adapter can be added once its API details are available.

## Setup

Use Python 3.10 or newer.

1. Create and activate a virtual environment.
2. Install dependencies:

       pip install -r requirements.txt

3. Copy .env.example to .env and set your Hugging Face access token and a text-generation model available to your account:

       Copy-Item .env.example .env

   Set HUGGINGFACEHUB_API_TOKEN (or HF_TOKEN) and HF_MODEL_ID in .env. You can set HF_PROVIDER if your model requires a particular Inference Provider. The LLM uses Hugging Face Inference Providers through LangChain. The FAQ embedding model runs locally and is downloaded the first time the app starts.

4. Start the agent:

       python -m train_ticket_agent.cli

## Try it

Search with an ISO date:

    Find trains from Delhi to Mumbai on 2026-12-20 for 1 passenger

Select one of the returned options:

    book option 1

The graph pauses and asks for approval. Type CONFIRM to call the provider's booking method or CANCEL to stop. In the current demo, confirmation creates only a fictional demo booking.

Ask a question such as:

    How does confirmation work?

The answer is generated from data/train_ticket_faq.md. Replace this demo FAQ with the real platform's policies when those are available.

## Project layout

- train_ticket_agent/graph.py: LangGraph routing, RAG answer node, search, and approval-gated booking.
- train_ticket_agent/rag.py: local Hugging Face embeddings and LangChain in-memory vector retrieval.
- train_ticket_agent/platform.py: ticket-platform interface and demo implementation.
- train_ticket_agent/cli.py: command-line conversation loop.
- data/train_ticket_faq.md: small demo retrieval corpus.

## Connect a real ticket platform

The platform adapter currently uses mock data. To connect a real service, implement TicketPlatform with its official search and booking APIs, then replace MockTicketPlatform in train_ticket_agent/cli.py. The graph keeps the explicit confirmation gate before calling book_ticket.

The real connector needs the platform's official API documentation, authentication method, train search/availability and fare endpoints, booking endpoint, required passenger fields, and a sandbox account or test environment. Do not put API secrets in source files; keep them in environment variables.
