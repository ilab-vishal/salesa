# Salesa — Development TODO

> Read `README.md` first. This file breaks every piece of that README into exact tasks with exact inputs, outputs, and "done" criteria.

---

## What Already Exists (Do NOT Rebuild These)

| File | What it does | Status |
|---|---|---|
| `config/config.py` | Parses `.env` → OpenAI key, ES host/user/pass, Postgres connection | **Done** |
| `config/llm_client.py` | Creates singleton LLM (large + small) and embedding model | **Done** |
| `connections/sync_elastic_connection.py` | `init_sync_elasticsearch_client()`, `get_sync_elasticsearch_client()`, `close_sync_elasticsearch_client()` | **Done** |
| `connections/sync_database_connection.py` | `init_sync_database()`, `get_sync_session()`, `close_sync_database()`, `create_sync_tables()` | **Done** |
| `connections/database_creation.py` | SQLAlchemy `Base` declarative base | **Done** |
| `models/chat_sessions.py` | `ChatSession` model — `id` (UUID), `datetime`, `messages` (relationship), `is_deleted` | **Done** |
| `models/chat_messages.py` | `ChatMessage` model — `id` (UUID), `chat_session_id` (FK), `message`, `role`, `needs_human_review`, `datetime`, `image_path`, `is_deleted` | **Done** |
| `models/__init__.py` | Re-exports `Base`, `ChatMessage`, `ChatSession` | **Done** |
| `schemas/elastic_search_mappings.py` | `mapping_catalog` and `mapping_product_description` ES index mappings | **Done** |
| `schemas/product.json` | JSON structure of a product document (fields, variants, options) | **Done** |
| `.env` | All credentials (OpenAI, Elasticsearch, PostgreSQL) | **Done** |
| `pyproject.toml` | Dependencies declared (langgraph, langchain, elasticsearch, sqlalchemy, streamlit, etc.) | **Done** |
| `test_elasticsearch_list.py` | Fetches real data from both ES indices, redacts embeddings, prints JSON | **Done** |

### What Exists But Is Empty (You Need to Fill These)

| File | What it should become |
|---|---|
| `chat_engine/langgraph.py` | Agent state definition + graph construction (Tasks 1 & 5) |
| `chat_engine/workflow.py` | High-level entry point that runs the graph and persists messages (Task 6) |
| `chat_engine/nodes/__init__.py` | Re-export node functions |
| `chat_engine/prompts/__init__.py` | Re-export prompts |
| `chat_engine/utils/__init__.py` | Re-export utility functions |
| `chat_engine/graph/` | Empty directory — will hold graph visualization images |
| `src/agent_chat.py` | Streamlit chat page module (Task 8) |
| `src/lookup_index.py` | Streamlit settings page module (Task 8) |
| `app.py` | Streamlit entry point — routing only (Task 9) |

### What Does NOT Exist Yet (You Need to Create These)

| File | What it should be |
|---|---|
| `chat_engine/tools/` | Directory with `__init__.py`, `manager.py`, `product_search.py`, `cart.py` |
| `chat_engine/prompts/manager.py` | Manager agent prompt |
| `chat_engine/prompts/product_search.py` | Product Search agent prompt |
| `chat_engine/prompts/cart.py` | Cart agent prompt |
| `chat_engine/nodes/manager.py` | Manager node function |
| `chat_engine/nodes/product_search.py` | Product Search node function |
| `chat_engine/nodes/cart.py` | Cart node function |
| `chat_engine/utils/product_search.py` | Hybrid search helpers, RRF, query builders |
| `chat_engine/utils/cart.py` | Cart manipulation helpers |
| `chat_engine/graph/salesa.py` | Script to generate the graph visualization image |
| `chat_engine/graph/salesa_graph.png` | Auto-generated PNG image of the LangGraph workflow |

---

## Task 1 — Define the Agent State

**File:** `chat_engine/langgraph.py`

The state is a Python `TypedDict` called `AgentState`. It is the **ledger** from README Section 3 — one big dictionary that holds everything about the current conversation turn.

### Exact fields to define

```python
from typing import TypedDict

class AgentState(TypedDict):
    messages: list              # Last 20 LangChain message objects from the current session
    chat_session_id: str        # UUID of the current chat session
    catalog_index_name: str     # ES product catalog index name (text search)
    description_index_name: str # ES product description index name (similarity search)
    rewritten_query: str | None # Manager-generated search query (see README Section 4)
    product_schema: dict | None # Parsed schemas/product.json
    search_results: list[dict]  # Latest hybrid search results
    search_debug: list[dict]    # Log of search iterations [{query, results_count, reason_for_refinement}]
    cart: list[dict]            # Cart items [{product_id, title, variant_title, quantity, price, currency}]
    current_agent: str          # "manager" | "product_search" | "cart"
    agent_trace: list[str]      # ["manager", "product_search", "manager"] — who ran in what order
    needs_human_review: bool    # Escalation flag
```

### Scoped state slices

Each sub-agent must NOT see the full state. Write two helper functions:

**`get_product_search_state(state: AgentState) -> dict`**
- Input: full `AgentState`
- Output: dict with ONLY these keys:
  - `messages` (just the last Manager instruction, not all 20)
  - `catalog_index_name`
  - `description_index_name`
  - `rewritten_query`
  - `product_schema`

**`get_cart_state(state: AgentState) -> dict`**
- Input: full `AgentState`
- Output: dict with ONLY these keys:
  - `messages` (just the last Manager instruction)
  - `cart`
  - `search_results` (so it knows which products exist)

### Done when

- `AgentState` is importable from `chat_engine.langgraph`
- Both helper functions exist and are tested
- Running `from chat_engine.langgraph import AgentState, get_product_search_state, get_cart_state` works

---

## Task 2 — Write the Prompts

**Directory:** `chat_engine/prompts/`

Each file exports a prompt string or `ChatPromptTemplate`. The prompt tells the LLM *who it is* and *what to do*.

### 2.1 `chat_engine/prompts/manager.py`

The Manager prompt must tell the LLM:

1. **Who you are:** "You are a sales assistant called Salesa. You talk to customers and help them find and buy products."
2. **Tone:** Friendly, helpful, sales-oriented. Not robotic.
3. **What you can do:**
   - Talk to the customer directly
   - Delegate to Product Search (to find products)
   - Delegate to Cart (to add/remove/update items)
4. **Query rewriting rule:** "Before delegating to Product Search, you MUST generate a `rewritten_query` — a precise search string based on the last 20 messages of conversation. Do NOT just forward the user's raw text."
5. **Ledger rule:** "You can see the full state: conversation history, search results, cart, and agent trace. Sub-agents cannot. You decide what information each sub-agent needs."

### 2.2 `chat_engine/prompts/product_search.py`

The Product Search prompt must tell the LLM:

1. **Who you are:** "You are a product search specialist. You find products in Elasticsearch."
2. **What you receive:** A `rewritten_query`, two index names, and a product schema
3. **What you do:** Run hybrid search (text + similarity), possibly multiple times, until you find the best matching products and variants
4. **What you return:** A list of products with variant details, formatted according to `schemas/product.json`
5. **What you do NOT do:** You never talk to the customer. You never modify the cart.

### 2.3 `chat_engine/prompts/cart.py`

The Cart prompt must tell the LLM:

1. **Who you are:** "You are a cart manager. You add, remove, and update items in the shopping cart."
2. **What you receive:** A Manager instruction, the current cart, and search results (for product reference)
3. **What you do:** Execute the cart action (add/remove/update) and return the updated cart
4. **What you do NOT do:** You never talk to the customer. You never search for products.

### 2.4 `chat_engine/prompts/__init__.py`

Re-export all three prompts.

### Done when

- Each prompt file exports a usable prompt
- `from chat_engine.prompts import manager_prompt, product_search_prompt, cart_prompt` works

---

## Task 3 — Build the Tools

**Directory:** `chat_engine/tools/`

Each tool is a function decorated with `@tool` (LangChain tool decorator). Tools are what agents *call* to do work.

### 3.1 `chat_engine/tools/product_search.py`

**Tool: `load_product_schema`**
- Input: nothing
- Action: reads `schemas/product.json` and parses it
- Output: the parsed dict
- Why: so Product Search knows which fields exist in a product document

**Tool: `search_products`**
- Input: `rewritten_query` (str), `catalog_index_name` (str), `description_index_name` (str), `product_schema` (dict)
- Action: calls `iterative_hybrid_search()` from `chat_engine/utils/product_search.py`
- Output: `{ "results": [...ranked product dicts...], "debug": [...iteration log...] }`
- Why: this is the main search tool — it does the full hybrid search pipeline

**Tool: `get_product_details`**
- Input: `product_id` (str), `catalog_index_name` (str)
- Action: fetches one product document from ES by ID
- Output: the full product dict
- Why: when the Manager or customer wants to see full details of a specific product

### 3.2 `chat_engine/tools/cart.py`

**Tool: `add_to_cart`**
- Input: `product_id`, `title`, `variant_title`, `quantity`, `price`, `currency`
- Output: updated cart list

**Tool: `remove_from_cart`**
- Input: `product_id`, `variant_title`
- Output: updated cart list

**Tool: `update_cart_quantity`**
- Input: `product_id`, `variant_title`, `new_quantity`
- Output: updated cart list

**Tool: `view_cart`**
- Input: nothing (reads from state)
- Output: current cart contents with item totals and grand total

### 3.3 `chat_engine/tools/manager.py`

**Tool: `rewrite_product_query`**
- Input: `messages` (list of last 20 messages)
- Action: uses LLM to produce a concise, search-optimized query string from the conversation
- Output: the `rewritten_query` string
- Example: conversation about "blue dress for sister's birthday, she's 25" → output: `"blue dress women age 25 birthday gift"`

**Tool: `delegate_to_product_search`**
- Input: `rewritten_query` (str)
- Action: signals that control should pass to the Product Search node
- Output: routing signal (used by graph conditional edges)

**Tool: `delegate_to_cart`**
- Input: cart action description (str)
- Action: signals that control should pass to the Cart node
- Output: routing signal

### 3.4 `chat_engine/tools/__init__.py`

Re-export all tools.

### Done when

- Every tool is implemented and handles errors (e.g. product not found, empty cart)
- `from chat_engine.tools import search_products, add_to_cart, rewrite_product_query` works

---

## Task 4 — Build the Nodes

**Directory:** `chat_engine/nodes/`

A node is a function that:
- Takes `AgentState` as input
- Does some work (uses prompt + LLM + tools)
- Returns a **partial dict** with only the fields it changed

### 4.1 `chat_engine/nodes/manager.py`

```python
def manager_node(state: AgentState) -> dict:
```

- **Reads:** everything in the state (full ledger access)
- **Does:**
  1. Combines the Manager prompt + last 20 messages + current search_results + cart
  2. Calls the LLM with Manager tools bound
  3. The LLM decides: respond to user, delegate to product search, or delegate to cart
  4. If delegating to product search: first calls `rewrite_product_query` tool to generate `rewritten_query`
- **Returns:** partial dict, e.g. `{"messages": [...updated...], "rewritten_query": "...", "current_agent": "product_search", "agent_trace": [...updated...]}`

### 4.2 `chat_engine/nodes/product_search.py`

```python
def product_search_node(state: AgentState) -> dict:
```

- **Reads:** ONLY its scoped slice (from `get_product_search_state()`)
  - The last Manager instruction (from `messages`)
  - `catalog_index_name`, `description_index_name`
  - `rewritten_query`
  - `product_schema`
- **Does:**
  1. Combines the Product Search prompt + the scoped state
  2. Calls the LLM with Product Search tools bound
  3. Runs `search_products` tool → iterative hybrid search
  4. Uses `product_schema` to pick correct fields and interpret variants
- **Returns:** `{"search_results": [...], "search_debug": [...], "agent_trace": [...updated...]}`
- **Does NOT return:** `messages`, `cart`, or any field outside its scope

### 4.3 `chat_engine/nodes/cart.py`

```python
def cart_node(state: AgentState) -> dict:
```

- **Reads:** ONLY its scoped slice (from `get_cart_state()`)
  - The last Manager instruction (from `messages`)
  - `cart`
  - `search_results` (to reference products)
- **Does:**
  1. Combines the Cart prompt + the scoped state
  2. Calls the LLM with Cart tools bound
  3. Executes the cart action (add/remove/update)
- **Returns:** `{"cart": [...updated...], "agent_trace": [...updated...]}`
- **Does NOT return:** `messages`, `search_results`, or any field outside its scope

### 4.4 `chat_engine/nodes/__init__.py`

Re-export: `manager_node`, `product_search_node`, `cart_node`

### Done when

- Each node function works in isolation with a mock state
- Each node only reads its scoped slice and only writes its allowed fields

---

## Task 5 — Build the Graph

**File:** `chat_engine/langgraph.py` (same file as Task 1)

**Important:** The graph itself lives in `chat_engine/langgraph.py` via the `build_graph()` function. The `chat_engine/graph/` folder only holds visualization images, not the graph code.

### 5.1 Construct the StateGraph

```python
from langgraph.graph import StateGraph, START, END

graph = StateGraph(AgentState)

# Add nodes
graph.add_node("manager", manager_node)
graph.add_node("product_search", product_search_node)
graph.add_node("cart", cart_node)

# Entry point
graph.add_edge(START, "manager")

# Manager decides where to go next
graph.add_conditional_edges("manager", route_manager)
# route_manager returns:
#   "product_search" → go to product_search node
#   "cart"           → go to cart node
#   "end"            → go to END (respond to user)

# Sub-agents always return to Manager
graph.add_edge("product_search", "manager")
graph.add_edge("cart", "manager")

salesa_graph = graph.compile()
```

### 5.2 The routing function

```python
def route_manager(state: AgentState) -> str:
    # Look at current_agent or the last tool call to decide
    if state["current_agent"] == "product_search":
        return "product_search"
    elif state["current_agent"] == "cart":
        return "cart"
    else:
        return "end"
```

### 5.3 Generate visual

The `chat_engine/graph/salesa.py` script generates the visualization:

```python
# Run this to generate the image:
python -m chat_engine.graph.salesa
```

This imports `build_graph()` from `langgraph.py`, compiles it, and saves the PNG to `chat_engine/graph/salesa_graph.png`.

**Do NOT store the graph in `chat_engine/graph/`.** The graph lives in `langgraph.py`. The `graph/` folder only holds the PNG image.

### Done when

- `build_graph()` from `chat_engine/langgraph` can be invoked and routes correctly through Manager → sub-agent → Manager → response
- Running `python -m chat_engine.graph.salesa` generates `chat_engine/graph/salesa_graph.png` showing the correct flow

---

## Task 6 — Build the Workflow

**File:** `chat_engine/workflow.py`

The `Workflow` class is the **bridge between Streamlit and the graph**. It handles session-based message loading, graph invocation, and message persistence.

### Exact interface

```python
class Workflow:
    def run(self, user_message: str, chat_session_id: str,
            catalog_index_name: str, description_index_name: str) -> dict:
        """
        Input:
            user_message        — what the user just typed
            chat_session_id     — UUID of the current chat session
            catalog_index_name  — ES index for text search
            description_index_name — ES index for similarity search

        Steps:
            1. Load the LAST 20 ChatMessage rows for this chat_session_id,
               ordered by datetime ascending
            2. Convert them to LangChain message objects (HumanMessage / AIMessage)
            3. Append the new user_message as a HumanMessage
            4. Load product_schema from schemas/product.json
            5. Build the initial AgentState:
               {
                   "messages": [the 20 + new message],
                   "chat_session_id": chat_session_id,
                   "catalog_index_name": catalog_index_name,
                   "description_index_name": description_index_name,
                   "rewritten_query": None,
                   "product_schema": product_schema,
                   "search_results": [],
                   "search_debug": [],
                   "cart": [load from previous state or empty],
                   "current_agent": "manager",
                   "agent_trace": [],
                   "needs_human_review": False,
               }
            6. Invoke the compiled graph: result = salesa_graph.invoke(initial_state)
            7. Extract the assistant response from result["messages"]
            8. Save TWO new ChatMessage rows to the database:
               - user message  (role="user",      chat_session_id=chat_session_id)
               - assistant reply (role="assistant", chat_session_id=chat_session_id)
            9. Return result dict with at least:
               {
                   "response": "the assistant's text response",
                   "agent_trace": [...],
                   "search_results": [...],
                   "search_debug": [...],
                   "cart": [...],
                   "rewritten_query": "..." or None,
               }

        Output:
            dict with response text + full agent state for the Streamlit state viewer
        """
```

### Done when

- `Workflow().run("I need a red dress", session_id, catalog_idx, desc_idx)` returns a response dict
- Both messages (user + assistant) appear in the `chat_messages` table under the correct session
- The response dict contains all fields needed by the Streamlit state viewer

---

## Task 7 — Build the Utility Helpers

**Directory:** `chat_engine/utils/`

These are **pure functions** (no LLM calls, no state management) used by the tools.

### 7.1 `chat_engine/utils/product_search.py`

**Function: `build_text_query(query_str: str, product_schema: dict) -> dict`**
- Input: a search string + the product schema
- Output: an Elasticsearch query dict for the Product Catalog Index
- Uses the schema to know which fields to search (title, description, tags, product_type, etc.)
- Example output: `{"query": {"multi_match": {"query": "blue dress", "fields": ["product.title", "product.description", "product.tags"]}}}`

**Function: `build_similarity_query(query_embedding: list[float], k: int = 10) -> dict`**
- Input: a 1536-dim embedding vector + number of results
- Output: an Elasticsearch kNN query dict for the Product Description Index

**Function: `custom_rrf(text_hits: list, similarity_hits: list, k: int = 60) -> list`**
- Input: two ranked result lists from ES
- Output: one merged, ranked list
- Formula: `score(product) = sum of 1/(k + rank_in_list)` for each list the product appears in
- Products appearing in both lists get higher scores

**Function: `format_product(es_hit: dict, product_schema: dict) -> dict`**
- Input: a raw ES `_source` dict
- Output: a clean product dict matching the shape in `schemas/product.json`

**Function: `hybrid_search(es_client, catalog_index: str, description_index: str, query_str: str, embedding_model, product_schema: dict, top_n: int = 10) -> list[dict]`**
- This is the **single hybrid search pipeline** (one pass):
  1. Generate embedding for `query_str` using `embedding_model`
  2. Run `build_text_query()` against `catalog_index`
  3. Run `build_similarity_query()` against `description_index`
  4. Merge with `custom_rrf()`
  5. Format each result with `format_product()`
  6. Filter out `is_deleted: True` products
  7. Return top N results

**Function: `iterative_hybrid_search(es_client, catalog_index: str, description_index: str, query_str: str, embedding_model, product_schema: dict, top_n: int = 5, max_iterations: int = 3) -> dict`**
- This calls `hybrid_search()` in a loop:
  1. Run `hybrid_search()` with current query
  2. Check if results are precise enough (has the right product + variant)
  3. If not, refine the query (add terms, change field targeting) and go back to step 1
  4. Stop after `max_iterations` or when results are good enough
- Output: `{"results": [...final ranked products...], "debug": [{iteration: 1, query: "...", result_count: 10, refinement_reason: "..."}, ...]}`

### 7.2 `chat_engine/utils/cart.py`

**Function: `add_item(cart: list[dict], item: dict) -> list[dict]`**
- If item already in cart (same product_id + variant_title), increase quantity
- Otherwise append new item

**Function: `remove_item(cart: list[dict], product_id: str, variant_title: str) -> list[dict]`**
- Remove the matching item. Return cart unchanged if not found.

**Function: `update_quantity(cart: list[dict], product_id: str, variant_title: str, new_quantity: int) -> list[dict]`**
- If new_quantity <= 0, remove the item
- Otherwise update the quantity

**Function: `calculate_totals(cart: list[dict]) -> dict`**
- Output: `{"items": [...cart items with line totals...], "grand_total": 123.45, "currency": "USD"}`

### 7.3 `chat_engine/utils/__init__.py`

Re-export all utility functions.

### Done when

- Every function is implemented, handles edge cases, and has a docstring
- Cart functions are pure (no DB, no ES, no LLM — just list manipulation)
- `hybrid_search` and `iterative_hybrid_search` work against a real ES instance

---

## Task 8 — Build the Streamlit Page Modules

**Directory:** `src/`

These are the modular code files that power the Streamlit pages. `app.py` imports from here — it does NOT contain page logic itself.

### 8.1 `src/lookup_index.py`

This module powers **Page 1 (Settings)**.

**Function: `list_elasticsearch_indices(es_client) -> list[str]`**
- Returns a list of available ES index names (so the tester can pick from a dropdown or validate input)

**Function: `render_settings_page()`**
- Renders the Streamlit settings UI:
  - Input for Product Catalog Index name
  - Input for Product Description Index name
  - Saves both to `st.session_state`

### 8.2 `src/agent_chat.py`

This module powers **Page 2 (Chat)**.

**Function: `get_or_create_session() -> str`**
- Renders a session selector (dropdown of existing sessions + "New Session" button)
- Returns the selected `chat_session_id`
- Handles session creation and deletion

**Function: `load_session_messages(chat_session_id: str) -> list[dict]`**
- Queries the last 20 `ChatMessage` rows for this session, ordered by `datetime` ascending
- Returns them as a list of `{"role": "user"/"assistant", "message": "..."}`

**Function: `render_chat_page()`**
- Renders the full chat UI:
  1. Session selector (calls `get_or_create_session()`)
  2. Chat message history (loads and displays previous messages)
  3. Input box for new messages
  4. On submit: calls `Workflow().run(message, session_id, catalog_idx, desc_idx)`
  5. Displays the assistant response
  6. Shows an expandable **"Agent State"** panel with:
     - `agent_trace` — e.g. Manager → Product Search → Manager
     - `rewritten_query`
     - `search_results`
     - `search_debug`
     - `cart`

### Done when

- `from src.lookup_index import render_settings_page` works
- `from src.agent_chat import render_chat_page` works
- Both render correctly when called from `app.py`

---

## Task 9 — Build the Streamlit Entry Point

**File:** `app.py`

This file is **only the entry point**. All logic lives in `src/`.

```python
import streamlit as st
from src.lookup_index import render_settings_page
from src.agent_chat import render_chat_page

st.set_page_config(page_title="Salesa", layout="wide")

page = st.sidebar.selectbox("Page", ["Settings", "Chat"])

if page == "Settings":
    render_settings_page()
elif page == "Chat":
    render_chat_page()
```

That's it. This file should be ~15 lines.

### Done when

- `streamlit run app.py` launches a working 2-page app
- Settings page saves index names
- Chat page loads sessions, sends messages, shows responses, shows agent state

---

## Task 10 — Database Initialization

### 10.1 Table creation on startup

On app startup (in `app.py` or a shared init module), call:

```python
from connections.sync_database_connection import init_sync_database, create_sync_tables
init_sync_database()
create_sync_tables()
```

This ensures the `chat_sessions` and `chat_messages` tables exist before anything else runs.

### 10.2 The models are already done

The following are **already implemented** — do NOT modify them unless you need to add a field:

- `models/chat_sessions.py` → `ChatSession` (id, datetime, messages relationship, is_deleted)
- `models/chat_messages.py` → `ChatMessage` (id, chat_session_id FK, message, role, needs_human_review, datetime, image_path, is_deleted)
- Cascade delete is configured: deleting a session deletes its messages

### Done when

- App starts without DB errors
- Tables are created automatically on first run
- Messages can be inserted and queried by `chat_session_id`

---

## Task 11 — Testing

### 11.1 Create a `tests/` directory

| Test file | What it tests |
|---|---|
| `tests/test_utils_product_search.py` | `build_text_query`, `build_similarity_query`, `custom_rrf`, `format_product` — unit tests with mock data |
| `tests/test_utils_cart.py` | `add_item`, `remove_item`, `update_quantity`, `calculate_totals` — pure function tests |
| `tests/test_tools.py` | Each tool with mocked ES client and LLM |
| `tests/test_nodes.py` | Each node function with a mock `AgentState` |
| `tests/test_graph.py` | Full graph invocation: user message → Manager → Product Search → Manager → response |
| `tests/test_workflow.py` | `Workflow.run()` end-to-end with a real DB and ES |

### 11.2 Manual testing

- `test_elasticsearch_list.py` — verify ES data access and inspect product structure
- Streamlit app — interactive agent testing with the state viewer

### Done when

- All tests pass
- Each component can be verified independently
- `pytest tests/` runs clean

---

## Task 12 — Documentation & Cleanup

- Every module, class, and public function has a docstring
- Update the project structure tree in `README.md` if you added/removed files
- Remove any unused stub files or empty `__init__.py` files that serve no purpose
- Ensure `.env` is in `.gitignore`
- Ensure `test_elasticsearch_list.py` still works

---

## Build Order (Do Tasks in This Exact Sequence)

| Step | Task | Why this order |
|---|---|---|
| 1 | **Task 1 — Agent State** | Everything depends on the state definition |
| 2 | **Task 2 — Prompts** | Agents need prompts before they can reason |
| 3 | **Task 7 — Utils** | Tools call utility functions, so utils must exist first |
| 4 | **Task 3 — Tools** | Nodes use tools, so tools must exist first |
| 5 | **Task 4 — Nodes** | The graph is made of nodes, so nodes must exist first |
| 6 | **Task 5 — Graph** | The workflow invokes the graph, so the graph must exist first |
| 7 | **Task 6 — Workflow** | Streamlit calls the workflow, so the workflow must exist first |
| 8 | **Task 10 — Database** | Streamlit needs DB tables on startup |
| 9 | **Task 8 — Src Modules** | Streamlit pages use these modules |
| 10 | **Task 9 — Streamlit** | The testing interface — last because it depends on everything |
| 11 | **Task 11 — Testing** | Verify everything works |
| 12 | **Task 12 — Docs** | Final polish |
