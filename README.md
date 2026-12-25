<p align="center">
  <img src="assets/hero.svg" alt="LangGraph: learn stateful AI agents, one graph at a time. By Hardik Yerne" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-F5B83D?style=flat-square&labelColor=10192B" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/LangGraph-1.2%2B-3FCF8E?style=flat-square&labelColor=10192B" alt="LangGraph 1.2 or newer">
  <img src="https://img.shields.io/badge/LangChain-1.2%2B-6FB7F2?style=flat-square&labelColor=10192B" alt="LangChain 1.2 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-F3EFE4?style=flat-square&labelColor=10192B" alt="Apache 2.0 license"></a>
</p>

# Learn LangGraph visually

LangGraph is a Python library for building AI workflows and agents as **graphs**. This repository teaches it in three ways: animated 3D diagrams, ten small notebooks, and two complete projects: a train ticket agent and a personal chatbot.

Every animation uses the same picture:

| In the animation | In LangGraph | What it does |
|---|---|---|
| Train | **State** | Carries your data through the graph |
| Station | **Node** | A Python function that reads the state and returns an update |
| Track | **Edge** | Decides which node runs next |
| Green platform | Running node | The step that is working right now |
| Bottom line | State or call | What the data or code looks like at that moment |

## Contents

| Basics | Agents and memory | Advanced |
|---|---|---|
| [1. State, nodes, edges](#1-state-nodes-and-edges) | [7. Tools and agents](#7-tools-and-agents) | [12. Streaming](#12-streaming) |
| [2. Sequential](#2-sequential-workflow) | [8. Persistence](#8-persistence-and-fault-tolerance) | [13. Subgraphs](#13-subgraphs) |
| [3. Parallel](#3-parallel-workflow) | [9. Human-in-the-loop](#9-human-in-the-loop) | [14. Send (map-reduce)](#14-send-map-reduce) |
| [4. Conditional](#4-conditional-workflow) | [10. Time travel](#10-time-travel) | [15. More tools to know](#15-more-tools-to-know) |
| [5. Loops](#5-loops) | [11. Long-term memory](#11-long-term-memory) | |
| [6. Reducers](#6-reducers) | | |

**Using this repository:** [Quick start](#quick-start) · [Notebooks](#notebooks) · [Train ticket agent](#project-train-ticket-agent) · [Personal chatbot](#project-personal-chatbot) · [AI automation platform](ai_automation_platform/README.md) · [Author](#author)

## Quick start

```bash
git clone https://github.com/HardikYerne/LangGraph.git
cd LangGraph
python -m venv venv
venv\Scripts\activate            # macOS / Linux: source venv/bin/activate
pip install -r requirements.txt
pip install notebook             # only needed for the .ipynb files
```

Start with [1_bmi_workflow.ipynb](1_bmi_workflow.ipynb). It needs no API key.

---

# Basics

## 1. State, nodes and edges

<img src="assets/01-state-nodes-edges.svg" alt="A train carrying the state runs from START through calculate_bmi to END" width="100%">

Every graph follows the same steps: define the state, add nodes, connect them with edges, `compile()`, then `invoke()`. A node returns only the keys it wants to change. LangGraph merges them into the state.

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

class BMIState(TypedDict):
    weight_kg: float
    height_m: float
    bmi: float

def calculate_bmi(state: BMIState) -> dict:
    return {"bmi": round(state["weight_kg"] / state["height_m"] ** 2, 2)}

graph = StateGraph(BMIState)
graph.add_node("calculate_bmi", calculate_bmi)
graph.add_edge(START, "calculate_bmi")
graph.add_edge("calculate_bmi", END)

workflow = graph.compile()
workflow.invoke({"weight_kg": 70, "height_m": 1.75})
# {'weight_kg': 70, 'height_m': 1.75, 'bmi': 22.86}
```

Notebook: [1_bmi_workflow.ipynb](1_bmi_workflow.ipynb)

## 2. Sequential workflow

<img src="assets/02-sequential.svg" alt="The make_outline node runs first, then write_blog uses its result" width="100%">

Nodes run one after another, and each one can use what the earlier ones wrote. With LLM calls this is called **prompt chaining**: a big task becomes several small, reliable prompts.

```python
graph.add_edge(START, "make_outline")
graph.add_edge("make_outline", "write_blog")
graph.add_edge("write_blog", END)
```

Notebooks: [2_simple_llm_workflow.ipynb](2_simple_llm_workflow.ipynb), [3_prompt_chaining.ipynb](3_prompt_chaining.ipynb)

## 3. Parallel workflow

<img src="assets/03-parallel.svg" alt="calculate_sr and calculate_bpb run at the same time, and summary waits for both" width="100%">

Draw several edges from one node and the targets run in the same step. A node with several incoming branches, like `summary` here, runs once after all of them finish.

```python
graph.add_edge(START, "calculate_sr")
graph.add_edge(START, "calculate_bpb")
graph.add_edge(["calculate_sr", "calculate_bpb"], "summary")   # wait for both
graph.add_edge("summary", END)
```

> [!IMPORTANT]
> Parallel nodes should return only the keys they change. If two of them write the same key, that key needs a [reducer](#6-reducers).

Notebooks: [4_batsman_workflow.ipynb](4_batsman_workflow.ipynb), [5_UPSC_eassy_workflw.ipynb](5_UPSC_eassy_workflw.ipynb)

## 4. Conditional workflow

<img src="assets/04-conditional.svg" alt="A router sends each equation to real_roots, repeated_roots or no_real_roots" width="100%">

A **router** is a function that looks at the state and returns the name of the next node. Only the chosen branch runs.

```python
from typing import Literal

def check_condition(state) -> Literal["real_roots", "repeated_roots", "no_real_roots"]:
    if state["discriminant"] > 0:
        return "real_roots"
    if state["discriminant"] == 0:
        return "repeated_roots"
    return "no_real_roots"

graph.add_conditional_edges("calculate_discriminant", check_condition)
```

Notebook: [6_quadratic_quation.ipynb](6_quadratic_quation.ipynb)

## 5. Loops

<img src="assets/05-loop.svg" alt="The evaluator sends a weak draft to the optimizer, then approves the second draft" width="100%">

An edge can point back to an earlier node. Here one LLM writes, a second one reviews, and a third one improves the draft until it is approved. This is the **evaluator-optimizer** pattern.

```python
def route_evaluation(state):
    if state["evaluation"] == "approved" or state["iteration"] >= state["max_iterations"]:
        return "approved"
    return "needs_improvement"

graph.add_conditional_edges(
    "evaluate_post",
    route_evaluation,
    {"approved": END, "needs_improvement": "optimizer_post"},
)
graph.add_edge("optimizer_post", "evaluate_post")   # the way back
```

> [!TIP]
> Always give a loop a limit, like `max_iterations` above. You can also pass `config={"recursion_limit": 11}` to `invoke()` as a safety net.

Notebook: [7_post_generater.ipynb](7_post_generater.ipynb)

## 6. Reducers

<img src="assets/06-reducers.svg" alt="Without a reducer each new score replaces the old one. With operator.add the scores pile up" width="100%">

A reducer tells LangGraph how to combine an old value with a new one. Without a reducer, the new value replaces the old one.

```python
import operator
from typing import Annotated, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class ReviewState(TypedDict):
    feedback: str                                          # replace
    individual_scores: Annotated[list[int], operator.add]  # join lists
    messages: Annotated[list[BaseMessage], add_messages]   # add chat messages
```

`add_messages` also updates a message when the new one has the same ID. `MessagesState` is a ready-made state with this `messages` key.

Notebooks: [5_UPSC_eassy_workflw.ipynb](5_UPSC_eassy_workflw.ipynb), [8_chatbot_workflow.ipynb](8_chatbot_workflow.ipynb)

---

# Agents and memory

## 7. Tools and agents

<img src="assets/07-agent-tools.svg" alt="The model asks for a tool, reads its result, then answers and goes to END" width="100%">

An agent is a loop between a model and its tools. The **model** decides whether to call a tool. If it does, `ToolNode` runs the tool and sends the result back. If it does not, the graph ends.

```python
from langchain_core.tools import tool
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.prebuilt import ToolNode, tools_condition

@tool
def multiply(a: int, b: int) -> int:
    """Multiply two numbers."""
    return a * b

def model(state: MessagesState):
    return {"messages": [llm.bind_tools([multiply]).invoke(state["messages"])]}

graph = StateGraph(MessagesState)
graph.add_node("model", model)
graph.add_node("tools", ToolNode([multiply]))
graph.add_edge(START, "model")
graph.add_conditional_edges("model", tools_condition)   # "tools" or END
graph.add_edge("tools", "model")

agent = graph.compile()
agent.invoke({"messages": [("user", "What is 6 times 7?")]})
```

Here `llm` is any chat model that supports tool calling, such as `ChatOpenAI(model="gpt-4o-mini")`. For a standard agent, LangChain builds this same loop in one line:

```python
from langchain.agents import create_agent

agent = create_agent(llm, tools=[multiply])
```

## 8. Persistence and fault tolerance

<img src="assets/08-persistence.svg" alt="step_2 crashes, then the graph resumes from the saved checkpoint without repeating step_1" width="100%">

A **checkpointer** saves the state after every step. Each conversation or job has its own `thread_id`. Use the same ID to continue, or a new ID to start fresh. After a crash, invoke with `None` to continue from the last saved step.

```python
from typing import TypedDict
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END

class JobState(TypedDict):
    input: str
    step1: str
    step2: str

server_down = True

def step_1(state):
    return {"step1": "done"}

def step_2(state):
    if server_down:
        raise RuntimeError("server is down")
    return {"step2": "done"}

graph = StateGraph(JobState)
graph.add_node("step_1", step_1)
graph.add_node("step_2", step_2)
graph.add_edge(START, "step_1")
graph.add_edge("step_1", "step_2")
graph.add_edge("step_2", END)

workflow = graph.compile(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "job-1"}}

try:
    workflow.invoke({"input": "start"}, config)
except RuntimeError:
    print(workflow.get_state(config).next)   # ('step_2',)

server_down = False
workflow.invoke(None, config)                # step_1 does not run again
```

| Checkpointer | Keeps data after a restart | Good for |
|---|---|---|
| `InMemorySaver` | No | Learning and tests |
| `SqliteSaver` | Yes, in a file | Local apps |
| `PostgresSaver` | Yes, in a database | Production |

SQLite and Postgres need extra packages: `langgraph-checkpoint-sqlite` and `langgraph-checkpoint-postgres`.

Notebooks: [8_chatbot_workflow.ipynb](8_chatbot_workflow.ipynb), [9_presistance.ipynb](9_presistance.ipynb)

## 9. Human-in-the-loop

<img src="assets/09-human-in-the-loop.svg" alt="The train waits at human_review with a red signal until a person answers yes" width="100%">

`interrupt()` pauses the graph and shows a question to a person. `Command(resume=...)` sends the answer back, and the graph continues. This needs a checkpointer, because the state has to be saved while the graph waits.

```python
from typing import TypedDict
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.types import Command, interrupt

class PostState(TypedDict):
    post: str
    status: str

def human_review(state: PostState):
    answer = interrupt({"question": "Publish this post?", "post": state["post"]})
    return {"status": "published" if answer == "yes" else "rejected"}

graph = StateGraph(PostState)
graph.add_node("human_review", human_review)
graph.add_edge(START, "human_review")
graph.add_edge("human_review", END)
workflow = graph.compile(checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": "post-1"}}
workflow.invoke({"post": "Learning LangGraph!"}, config)   # pauses
workflow.invoke(Command(resume="yes"), config)             # status: 'published'
```

> [!WARNING]
> On resume, the node runs again from its first line. Do not send emails or take payments before `interrupt()` in the same node.

Notebook: [9_presistance.ipynb](9_presistance.ipynb). The [train ticket agent](#project-train-ticket-agent) uses the same idea to confirm a booking.

## 10. Time travel

<img src="assets/10-time-travel.svg" alt="The graph goes back to an old checkpoint and runs a new branch with a different topic" width="100%">

Every checkpoint stays in the history. You can go back to one and **replay** it, or change the state there and **fork** a new branch. The old run is kept.

```python
history = list(workflow.get_state_history(config))        # newest first
old = next(s for s in history if s.next == ("human_review",))

fork = workflow.update_state(old.config, {"post": "A better post"})
workflow.invoke(None, fork)            # runs from there, and pauses for review again
```

Notebook: [9_presistance.ipynb](9_presistance.ipynb)

## 11. Long-term memory

<img src="assets/11-memory-store.svg" alt="Thread 1 saves a fact in the store, and thread 2 reads it later" width="100%">

A checkpointer remembers **one thread**. A **store** is shared by all threads, so it can remember facts about a user across different chats.

```python
from langgraph.graph import StateGraph, MessagesState, START
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore

def chat_node(state: MessagesState, runtime: Runtime):
    item = runtime.store.get(("users", "rahul"), "diet")
    return {"messages": [("ai", f"I remember: {item.value['value']}")]}

store = InMemoryStore()
store.put(("users", "rahul"), "diet", {"value": "vegetarian"})

graph = StateGraph(MessagesState)
graph.add_node("chat_node", chat_node)
graph.add_edge(START, "chat_node")

chatbot = graph.compile(store=store)
chatbot.invoke({"messages": [("user", "Suggest a dinner")]})
```

| | Short-term memory | Long-term memory |
|---|---|---|
| Tool | Checkpointer | Store |
| Remembers | One thread | All threads |
| Example | Earlier messages in this chat | The user's name and preferences |

---

# Advanced

## 12. Streaming

<img src="assets/12-streaming.svg" alt="Tokens leave chat_node one by one while the node is still running" width="100%">

`invoke()` waits for the final result. `stream()` sends you progress while the graph is running, which makes an app feel fast.

```python
question = {"messages": [("user", "Suggest a dinner")]}

for update in chatbot.stream(question, stream_mode="updates"):
    print(update)
```

| `stream_mode` | What you receive |
|---|---|
| `"values"` | The full state after each step |
| `"updates"` | Only what each node changed |
| `"messages"` | LLM tokens, one piece at a time |
| `"custom"` | Your own data, sent with `get_stream_writer()` |

## 13. Subgraphs

<img src="assets/13-subgraph.svg" alt="The research node contains its own graph with search and summarize nodes" width="100%">

A compiled graph can be a node in another graph. This keeps large projects tidy, and lets each agent in a multi-agent system be its own graph.

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START

class ResearchState(TypedDict):
    topic: str
    notes: str
    summary: str

research = StateGraph(ResearchState)
research.add_node("search", lambda s: {"notes": f"facts about {s['topic']}"})
research.add_node("summarize", lambda s: {"summary": s["notes"].upper()})
research.add_edge(START, "search")
research.add_edge("search", "summarize")

parent = StateGraph(ResearchState)
parent.add_node("research", research.compile())   # a graph used as a node
parent.add_edge(START, "research")
parent.compile().invoke({"topic": "trains"})
```

If the parent and the subgraph share no state keys, call the subgraph inside a normal node and convert the data yourself.

## 14. Send (map-reduce)

<img src="assets/14-send-map-reduce.svg" alt="plan starts three copies of write_joke, and combine joins their results" width="100%">

Use `Send` when you do not know how many parallel tasks you need until the graph runs. Each `Send` starts one copy of a node with its own input. A reducer joins the results.

```python
import operator
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

class JokeState(TypedDict):
    subjects: list[str]
    jokes: Annotated[list[str], operator.add]

def start_workers(state: JokeState):
    return [Send("write_joke", {"subject": s}) for s in state["subjects"]]

graph = StateGraph(JokeState)
graph.add_node("write_joke", lambda s: {"jokes": [f"A joke about {s['subject']}"]})
graph.add_node("combine", lambda s: {})
graph.add_conditional_edges(START, start_workers, ["write_joke"])
graph.add_edge("write_joke", "combine")
graph.add_edge("combine", END)

graph.compile().invoke({"subjects": ["cats", "trains", "pizza"]})
```

## 15. More tools to know

| Feature | Use it when you want to |
|---|---|
| `Command(update=..., goto=...)` | Update the state and choose the next node in one return value |
| `RetryPolicy` | Try a node again after a temporary error |
| `CachePolicy` | Skip a node when it already ran with the same input |
| `context_schema` | Pass fixed run settings, such as a user ID, without putting them in the state |
| `with_structured_output()` | Make an LLM return data in a fixed shape (a LangChain feature) |
| `@entrypoint` and `@task` | Use persistence and streaming with ordinary Python functions instead of a graph |
| `get_graph().draw_mermaid()` | Draw your graph |

```python
from typing import Literal
from langgraph.types import Command, RetryPolicy

def triage(state) -> Command[Literal["billing", "support"]]:
    team = "billing" if "refund" in state["question"] else "support"
    return Command(update={"team": team}, goto=team)

graph.add_node("triage", triage, retry_policy=RetryPolicy(max_attempts=3))
```

The [official LangGraph documentation](https://docs.langchain.com/oss/python/langgraph/overview) covers each feature in full.

---

# Notebooks

| Notebook | You learn | API key in `.env` |
|---|---|---|
| [0_test_installation](0_test_installation.ipynb) | Check that LangGraph works | None |
| [1_bmi_workflow](1_bmi_workflow.ipynb) | State, node, edge, input checks | None |
| [2_simple_llm_workflow](2_simple_llm_workflow.ipynb) | One LLM call inside a graph | `HUGGINGFACEHUB_API_TOKEN`, `HF_MODEL_ID` |
| [3_prompt_chaining](3_prompt_chaining.ipynb) | Prompt chaining (setup only so far) | `OPENAI_API_KEY` |
| [4_batsman_workflow](4_batsman_workflow.ipynb) | Parallel nodes | None |
| [5_UPSC_eassy_workflw](5_UPSC_eassy_workflw.ipynb) | Parallel LLM reviews, structured output, reducers | `OPENAI_API_KEY` |
| [6_quadratic_quation](6_quadratic_quation.ipynb) | Conditional edges | None |
| [7_post_generater](7_post_generater.ipynb) | Evaluator-optimizer loop, rate limits | `GEMINI_API_KEY` |
| [8_chatbot_workflow](8_chatbot_workflow.ipynb) | Chatbot with memory, streaming, a web API. The finished version is the [personal chatbot](#project-personal-chatbot) | `GEMINI_API_KEY` |
| [9_presistance](9_presistance.ipynb) | Threads, crash recovery, human review, time travel | `GEMINI_API_KEY` |

# Project: train ticket agent

A command-line agent that uses these ideas together. It searches trains, answers questions from a local FAQ using retrieval-augmented generation (RAG), and asks for your confirmation before it books.

> [!NOTE]
> This is a demo. The trains, fares and booking references are fictional, and no real ticket is bought.

```mermaid
flowchart LR
    S([START]) --> R{route_request}
    R -->|search| T[search_trains]
    R -->|select| K{select_ticket}
    R -->|question| F[answer_faq]
    R -->|invalid request| E([END])
    K -->|valid option| A{{request_booking_approval}}
    K -->|invalid option| E
    A -->|CONFIRM| B[book_ticket]
    A -->|CANCEL| C[cancel_booking]
    T --> E
    F --> E
    B --> E
    C --> E
```

### Run it

1. Copy the settings file:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Start the agent:

   ```bash
   python -m train_ticket_agent.cli
   ```

Search and demo booking work without any key. For FAQ answers, set these values in `.env`:

| Setting | Meaning |
|---|---|
| `HUGGINGFACEHUB_API_TOKEN` (or `HF_TOKEN`) | Hugging Face token with permission to call Inference Providers |
| `HF_MODEL_ID` | Chat model, such as `organization/model-name`. Add `:provider` to pin a provider |
| `HF_PROVIDER` | Optional. Another way to set the provider |
| `HF_EMBEDDING_MODEL` | Optional. The default is `Qwen/Qwen3-Embedding-8B` |

### Try it

| Type this | What happens |
|---|---|
| `Find trains from Delhi to Mumbai on YYYY-MM-DD for 1 passenger` | Lists demo trains. Use today's date or a later one |
| `book option 1` | Pauses and shows the train and fare |
| `CONFIRM` or `CANCEL` | Books the demo ticket or stops |
| `How does confirmation work?` | Answers from the FAQ (needs the Hugging Face settings) |

### Code map

| File | Purpose |
|---|---|
| [graph.py](train_ticket_agent/graph.py) | The graph: routing, search, FAQ and booking approval |
| [rag.py](train_ticket_agent/rag.py) | Hosted embeddings and in-memory vector search |
| [platform.py](train_ticket_agent/platform.py) | Ticket platform interface and demo provider |
| [types.py](train_ticket_agent/types.py) | State and data types |
| [config.py](train_ticket_agent/config.py) | Settings from `.env` |
| [cli.py](train_ticket_agent/cli.py) | Command-line chat loop |
| [train_ticket_faq.md](data/train_ticket_faq.md) | The text that FAQ answers come from |

### Connect a real ticket platform

Implement `TicketPlatform` with the platform's official search and booking APIs, then replace `MockTicketPlatform` in [cli.py](train_ticket_agent/cli.py). The graph still asks for confirmation before it calls `book_ticket`.

You will need the platform's API documentation, its authentication method, the search, fare and booking endpoints, the required passenger fields, and a test account. Keep API secrets in environment variables, not in source files.

# Project: personal chatbot

A web chatbot that answers questions about Hardik Yerne: projects, skills, studies and competitions. It replies in English, Hindi or Hinglish, using only the facts in one JSON file.

```mermaid
flowchart LR
    P[Web page] -->|question| A[FastAPI]
    A --> N[chat_node]
    N --> Q{Answer saved?}
    Q -->|yes| R[Saved answer]
    Q -->|no| G[Gemini]
    G -.->|fails or hangs| B[Backup Gemini model]
    R --> W[Answer shown on the page]
    G --> W
    B --> W
```

### Run it

1. Do the [quick start](#quick-start), then add your Gemini key to a `.env` file in the main folder:

   ```
   GEMINI_API_KEY=your-key
   ```

2. Start the backend. It also serves the page:

   ```bash
   python chatbot_backend.py
   ```

3. Open http://127.0.0.1:8000. Press `Ctrl+C` in the terminal to stop.

If you see `only one usage of each socket address`, port 8000 is already in use. Stop the other program (often notebook 8), or change `PORT` in [chatbot_backend.py](chatbot_backend.py).

### How it works

| Feature | How it is done |
|---|---|
| Memory | `MemorySaver` keeps each conversation under its `thread_id`. Refreshing the page keeps the chat; restarting the backend clears it |
| Streaming | `chatbot.stream(..., stream_mode="messages")` sends the answer as it is written |
| Facts only | The whole profile is in the system prompt, with rules to say when something is unknown and to decline other topics |
| Speed | Answers to the suggested questions are prepared at the first start and sent instantly. New questions usually take 1.5 to 3 seconds |
| Reliability | If the main model fails or sends nothing for 6 seconds, a second model answers |

### Make it yours

1. Replace the contents of [hardik_yerne_profile.json](data/hardik_yerne_profile.json) with your own facts. You can choose your own fields, because the model reads the file as text.
2. In [chatbot_backend.py](chatbot_backend.py), change the name and GitHub link in `SYSTEM_PROMPT`, and the questions in `SUGGESTED`.
3. In [index.html](chatbot_ui/index.html), change the name and link, and put the same questions in `QUESTIONS`. The colours are at the top of the file.

### Code map

| File | Purpose |
|---|---|
| [chatbot_backend.py](chatbot_backend.py) | The graph, saved answers and web API |
| [index.html](chatbot_ui/index.html) | The chat page, with no build step |
| [hardik_yerne_profile.json](data/hardik_yerne_profile.json) | The facts the chatbot can use |
| [8_chatbot_workflow.ipynb](8_chatbot_workflow.ipynb) | An earlier notebook version of the backend, without the speed and backup features |

> [!NOTE]
> The backend only accepts connections from your own computer. Before you put it online, add a limit on how many questions each visitor can ask, so nobody uses up your Gemini quota.

# Edit the animations

The diagrams are generated by [assets/build_svgs.py](assets/build_svgs.py), which uses only the Python standard library. Change a scene, then run:

```bash
python assets/build_svgs.py
```

# Author

**Hardik Yerne** · [github.com/HardikYerne](https://github.com/HardikYerne)

If this helped you learn LangGraph, please give the repository a star.

Licensed under the [Apache License 2.0](LICENSE).
