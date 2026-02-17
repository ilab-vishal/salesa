# Salesa — AI Sales Assistant

> **One sentence:** Salesa is a chatbot that helps customers find and buy products, built with LangGraph and Elasticsearch.

---

## 1. What Is Salesa?

Salesa is a **sales chatbot**. A customer talks to it, describes what they want, and Salesa finds the right products, shows them, and helps the customer add items to a cart.

It is **not** a normal document Q&A bot. It searches a **product database** (Elasticsearch), not PDFs or web pages.

### Think of it like a clothing store

| Real life | Salesa equivalent |
|---|---|
| Customer walks in and says "I need a red dress for a wedding" | User sends a chat message |
| Salesperson listens and understands what the customer wants | **Manager Agent** reads the message |
| Salesperson asks the stock room to find matching dresses | Manager delegates to **Product Search Agent** |
| Stock room searches shelves, finds 3 red dresses, brings them out | Product Search queries Elasticsearch, returns results |
| Salesperson shows the dresses to the customer | Manager presents the products to the user |
| Customer picks one: "I'll take the medium in silk" | User confirms a product + variant |
| Salesperson packs it and rings up the bill | Manager delegates to **Cart Agent**, which adds the item |

This is the entire flow. Three roles, clear responsibilities, one conversation.

---

## 2. The Three Agents

**Important:** Each agent is a **LangChain agentic node**. This means:
- Each agent has its own **LLM instance** (it can reason and make decisions)
- Each agent has its own **prompt** (system instructions that define its role)
- Each agent has access to **tools** (functions it can call to do work)
- Each agent is **not** a simple function — it's an autonomous reasoning agent

### 2.1 Manager Agent

The Manager is the **only agent that talks to the customer**. It:

- Greets the customer
- Understands what they want from the conversation
- Decides what to do next: search for products, manage the cart, or respond directly
- Presents results to the customer in a friendly, sales-oriented tone

The Manager **never searches Elasticsearch directly**. It delegates that work.

**Manager's tools:**
- `rewrite_product_query` — generates a precise search query from the conversation
- `delegate_to_product_search` — signals to route to Product Search agent
- `delegate_to_cart` — signals to route to Cart agent

### 2.2 Product Search Agent

The Product Search Agent is the **product expert**. It:

- Receives a search task from the Manager
- Knows the exact structure of product data (from `schemas/product.json`)
- Searches Elasticsearch using **hybrid search** (explained in Section 5)
- May search **multiple times** to refine results until it finds the right product and the right variant
- Returns only precise, accurate product + variant information back to the Manager

The Product Search Agent **never talks to the customer**. It only talks to the Manager.

**Product Search's tools:**
- `load_product_schema` — loads the product JSON structure from `schemas/product.json`
- `search_products` — performs iterative hybrid search (text + similarity + RRF)
- `get_product_details` — fetches full details of a specific product by ID

### 2.3 Cart Agent

The Cart Agent is the **cart expert**. It:

- Adds products to the cart
- Removes products from the cart
- Updates quantities
- Returns the current cart state (items, prices, totals)

The Cart Agent **never talks to the customer**. It only talks to the Manager.

**Cart's tools:**
- `add_to_cart` — adds a product + variant to the cart
- `remove_from_cart` — removes an item from the cart
- `update_cart_quantity` — changes the quantity of an existing cart item
- `view_cart` — returns the current cart with totals

---

## 3. How They Work Together (The Ledger Pattern)

### The Problem

If all three agents share the same state, they might accidentally overwrite each other's data. If they have completely separate states, they can't coordinate.

### The Solution: One Ledger, Scoped Access

Think of a **shared notebook** (the "ledger") sitting on a desk:

- The **Manager** can read and write **every page** of the notebook.
- The **Product Search Agent** can only read and write the **"Product Search" pages**.
- The **Cart Agent** can only read and write the **"Cart" pages**.

After every task, the Manager opens the notebook, reads what the sub-agent wrote, and decides what to do next.

### What is in the ledger (the state)?

| Field | Type | Who reads it | Who writes it | What it is |
|---|---|---|---|---|
| `messages` | list | Manager | Manager | The last 20 messages from the current chat session (conversation history window) |
| `chat_session_id` | str (UUID) | Workflow | Set once at start | The ID of the current chat session (used to load/save messages) |
| `catalog_index_name` | str | Manager, Product Search | Set once at start | Name of the Elasticsearch product catalog index |
| `description_index_name` | str | Manager, Product Search | Set once at start | Name of the Elasticsearch product description index |
| `rewritten_query` | str or None | Product Search | Manager | A cleaned-up search query the Manager creates from the conversation (see Section 4) |
| `product_schema` | dict or None | Product Search | Loaded from `schemas/product.json` | The JSON structure of a product document |
| `search_results` | list of dicts | Manager, Cart | Product Search | The latest product search results |
| `search_debug` | list of dicts | Manager (for display) | Product Search | Log of search iterations (what was tried, what was refined) |
| `cart` | list of dicts | Manager, Cart | Cart | Current cart contents |
| `agent_trace` | list of strings | Manager (for display) | All agents | Ordered list of which agents ran, e.g. `["manager", "product_search", "manager"]` |
| `current_agent` | str | All | Manager | Which agent is currently active |
| `needs_human_review` | bool | Manager | Any agent | Flag if something needs human attention |

### The loop, step by step

```
1. User sends a message
2. Manager reads the full ledger + the new message
3. Manager decides: "I need to search for products"
4. Manager writes a rewritten_query to the ledger
5. Manager hands control to Product Search (with only its scoped fields)
6. Product Search reads: rewritten_query, catalog_index_name, description_index_name, product_schema
7. Product Search runs hybrid search (possibly multiple times)
8. Product Search writes: search_results, search_debug
9. Control returns to Manager
10. Manager reads the updated ledger
11. Manager decides: "These results look good, I'll present them to the customer"
12. Manager writes a response message
13. User sees the response
```

---

## 4. Query Rewriting (Why the Manager Rewrites the Query)

Customers are bad at describing what they want. They say things like:

> "something nice for my sister's birthday, she likes blue"

This is not a good Elasticsearch query. So **before** delegating to Product Search, the Manager must:

1. Read the **last 20 messages** (the conversation history loaded from the session — not just the last message)
2. Produce a **`rewritten_query`** — a precise, search-optimized string

**Example:**

| Conversation so far | Rewritten query |
|---|---|
| "I need something for a wedding" → "What kind of clothing?" → "A dress, something elegant" | `elegant dress formal wedding` |
| "my sister likes blue, it's her birthday" → "What age?" → "she's 25" | `blue dress women age 25 birthday gift` |

The `rewritten_query` is what Product Search actually uses to search Elasticsearch.

---

## 5. How Product Search Works (Hybrid Search)

### 5.1 Two Elasticsearch Indices

Products are stored in **two separate indices**:

**Index 1 — Product Catalog** (for text search)
- Contains the full product JSON: title, description, variants, price, options, images, etc.
- The JSON structure is defined in `schemas/product.json`
- Mapping is defined in `schemas/elastic_search_mappings.py` → `mapping_catalog`

**Index 2 — Product Description** (for similarity search)
- Contains the product description text + a 1536-dimensional embedding vector
- Mapping is defined in `schemas/elastic_search_mappings.py` → `mapping_product_description`

### 5.2 What is Hybrid Search?

Neither text search nor similarity search alone is good enough:

| Search type | Good at | Bad at |
|---|---|---|
| **Text search** | Exact matches ("red silk dress size M") | Understanding intent ("something elegant for a wedding") |
| **Similarity search** | Understanding intent and meaning | Exact attribute matching (specific size, color, SKU) |

**Hybrid search = both combined.** We:

1. Run a **text search** against the Product Catalog Index
2. Run a **similarity search** against the Product Description Index
3. Merge the two result lists using **custom Reciprocal Rank Fusion (RRF)**

**RRF formula:** `score(product) = sum of 1/(k + rank_in_list)` for each list the product appears in. This gives a single ranked list that balances both search types.

### 5.3 Schema Awareness

Product Search must understand how products are stored. The schema is in `schemas/product.json`:

```json
{
  "id": 0,
  "title": "",
  "description": "",
  "vendor": "",
  "product_type": "",
  "tags": "",
  "product_variants": [""],
  "product_url": "",
  "status": "",
  "options": [{"Size": ["S", "M", "L"], "weight": ["10", "20"]}],
  "image": [],
  "currency": "",
  "variants": [
    {
      "id": 0,
      "product_id": 0,
      "sku": null,
      "title": "",
      "price": "0",
      "inventory_policy": "",
      "taxable": true,
      "inventory_quantity": 0,
      "old_inventory_quantity": 0,
      "image_src": [],
      "variant_url": ""
    }
  ]
}
```

Product Search uses this schema to:
- Know which fields to search (e.g. `title`, `description`, `tags`, `product_type`)
- Know which fields to return (e.g. `title`, `price`, `variants`, `options`)
- Understand that a product has **variants** (e.g. same shirt in 3 sizes) and **options** (e.g. Size: S/M/L)

### 5.4 Iterative Refinement

Product Search does **not** stop after one search. It can loop:

```
Iteration 1: Search for "blue dress" → gets 10 results, none are dresses (they're blue jeans)
Iteration 2: Refine to "blue dress women formal" → gets 5 results, 3 are dresses
Iteration 3: Filter by variant availability → 2 dresses have size M in stock
→ Return these 2 products with their matching variants to the Manager
```

The goal: **return only products and variants that match what the customer actually wants**, even if the customer couldn't explain it clearly. The Manager should always receive precise, useful results.

### 5.5 Both Index Names Come from Streamlit

The tester enters both index names on the Streamlit settings page:
- **Product Catalog Index name** (e.g. `product_catalog_c7cfa79e-...`)
- **Product Description Index name** (e.g. `product_catalog_description_c7cfa79e-...`)

This allows testing against different clients/datasets without changing code.

---

## 6. Chat Sessions & Message History

Every conversation happens inside a **chat session**. Think of it like a phone call — you start a call (create a session), talk back and forth (messages), and eventually hang up. If you call again later, that's a new session.

### Two Database Models

**`ChatSession`** (`models/chat_sessions.py`)

| Column | Type | What it is |
|---|---|---|
| `id` | UUID | Unique session identifier |
| `datetime` | DateTime | When the session was created |
| `messages` | relationship | All `ChatMessage` rows belonging to this session |
| `is_deleted` | bool | Soft-delete flag (session is hidden but not destroyed) |

**`ChatMessage`** (`models/chat_messages.py`)

| Column | Type | What it is |
|---|---|---|
| `id` | UUID | Unique message identifier |
| `chat_session_id` | UUID (FK) | Which session this message belongs to |
| `message` | Text | The message content |
| `role` | String | Who sent it: `"user"`, `"assistant"`, `"system"` |
| `needs_human_review` | bool | Flag for human-in-the-loop escalation |
| `datetime` | DateTime | When the message was created |
| `image_path` | String or None | Optional path to an attached image |
| `is_deleted` | bool | Soft-delete flag |

When a session is deleted, all its messages are **cascade-deleted** automatically (`ondelete="CASCADE"`).

### How Messages Flow During a Conversation

```
1. User opens the Streamlit chat page
2. User creates a new session (or selects an existing one)
3. User sends a message
4. The system loads the LAST 20 MESSAGES from that session as conversation history
5. These 20 messages become the `messages` field in the agent state (the ledger)
6. The agent graph runs (Manager → sub-agents → Manager)
7. The Manager produces a response
8. BOTH the user message AND the assistant response are appended to the
   chat_messages table under that session's chat_session_id
9. The user sees the response
10. Next turn: repeat from step 3 (load last 20 again, which now includes the new messages)
```

### Why Only the Last 20 Messages?

LLMs have a limited context window. Sending the entire conversation history (which could be hundreds of messages) would:
- Exceed token limits
- Slow down responses
- Cost more money

**20 messages is the sliding window.** The full history is always safe in the database — we just feed the LLM the most recent 20 so it has enough context to continue the conversation without wasting tokens on old, irrelevant messages.

### Session Lifecycle

| Action | What happens |
|---|---|
| **Create session** | A new `ChatSession` row is inserted. The Streamlit UI switches to this session. |
| **Send message** | Message is saved to `chat_messages` with the session's `chat_session_id`. |
| **Load history** | Query the last 20 `ChatMessage` rows for this session, ordered by `datetime`. |
| **Delete session** | `is_deleted = True` on the session. Messages are cascade-deleted. Session disappears from the UI. |

---

## 7. Data References

| File | What it contains |
|---|---|
| `schemas/product.json` | The JSON structure of a product (what fields exist, what variants look like) |
| `schemas/elastic_search_mappings.py` | Elasticsearch index mappings (`mapping_catalog`, `mapping_product_description`) |
| `test_elasticsearch_list.py` | A test script to fetch and print real data from Elasticsearch (set `INDEX_NAME`, `DOCUMENT_NAME`, `DESCRIPTION_INDEX_NAME`, `DESCRIPTION_DOCUMENT_NAME` at the top) |

---

## 8. Streamlit App (Testing Interface)

### Code Organization

- **`app.py`** is the Streamlit **entry point only**. It sets up the page config, navigation, and routing — nothing else.
- **All Streamlit page logic lives in `src/`**. Each page or reusable component is a separate module inside `src/`.

Think of it like a restaurant menu: `app.py` is the menu cover (title, layout), and each file in `src/` is a page of the menu (settings page, chat page, etc.).

The app has **2 pages**:

### Page 1 — Settings

- Input field: **Product Catalog Index name**
- Input field: **Product Description Index name**
- These are saved in session state and used by Page 2

### Page 2 — Chat

- **Session management**: create a new chat session, select an existing session, or delete a session
- A chat interface where the tester talks to Salesa within the selected session
- Conversation history is loaded from the **last 20 messages** of the current session
- After every agent response, there is an **expandable "Agent State" panel** that shows:
  - `agent_trace` — which agents ran and in what order (e.g. Manager → Product Search → Manager)
  - `rewritten_query` — what the Manager rewrote the user's query into
  - `search_results` — what products were found
  - `search_debug` — the iteration log (what searches were tried, what was refined)
  - `cart` — current cart contents
- Every user message and assistant response is **persisted** to the `chat_messages` table under the current session's `chat_session_id`

---

## 9. Tech Stack & Setup

| Component | Technology |
|---|---|
| Agent framework | LangGraph |
| LLM | OpenAI (GPT-4.1-mini, GPT-5-nano) via LangChain |
| Embeddings | OpenAI Embeddings (1536-dim) |
| Product database | Elasticsearch |
| Chat persistence | PostgreSQL via SQLAlchemy |
| Dependency management | uv |
| Testing UI | Streamlit |

### Setup

```bash
uv sync
```

Environment variables are in `.env`:
- `OPENAI_API_KEY`
- `ELASTIC_HOST`, `ELASTIC_USER`, `ELASTIC_PASS`
- `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`

---

## 10. Project Structure

```
salesa/
├── .env
├── pyproject.toml
├── requirements.txt
├── uv.lock
├── app.py
├── README.md
├── chat_engine/
│   ├── graph/                        ← Graph visualization folder (images only)
│   │   ├── salesa_graph.png          ← Auto-generated graph image
│   │   └── salesa.py                 ← Script to generate the graph image
│   ├── nodes/
│   │   ├── __init__.py
│   │   ├── manager.py
│   │   ├── product_search.py
│   │   └── cart.py
│   ├── prompts/
│   │   ├── __init__.py
│   │   ├── manager.py
│   │   ├── product_search.py
│   │   └── cart.py
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── product_search.py
│   │   └── cart.py
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── manager.py
│   │   ├── product_search.py
│   │   └── cart.py
│   ├── langgraph.py
│   └── workflow.py
├── config/
│   ├── __init__.py
│   ├── config.py
│   └── llm_client.py
├── connections/
│   ├── database_creation.py
│   ├── sync_database_connection.py
│   └── sync_elastic_connection.py
├── models/
│   ├── __init__.py
│   ├── chat_messages.py
│   └── chat_sessions.py
├── schemas/
│   ├── __init__.py
│   ├── elastic_search_mappings.py
│   └── product.json
└── src/                          ← All Streamlit page modules live here
    ├── agent_chat.py             ← Chat page logic (Page 2)
    └── lookup_index.py           ← Settings / index selection logic (Page 1)
```

This structure is a **starting point**. You have full freedom to add, remove, or reorganize files and folders as needed. The goal is clean, well-organized, well-documented code.

---

## 11. Agent Flow Diagrams

### Mermaid

```mermaid
flowchart TD
    U[User] --> M[Manager]
    M --> PS[Product Search Agent]
    M --> CA[Cart Agent]
    PS --> PST[Product Search Tools]
    CA --> CAT[Cart Tools]
    PS --> M
    CA --> M
    M --> R[Response to User]
```

### ASCII (Layered View)

```
LEVEL 1 — User talks to Manager, Manager responds
+--------+        +----------+        +----------+
|  User  | -----> | Manager  | -----> | Response |
+--------+        +----------+        +----------+

LEVEL 2 — Manager delegates to sub-agents
                   +-----------------------+     +--------------+
                   | Product Search Agent  |     |  Cart Agent  |
                   +-----------------------+     +--------------+
                             ^                            ^
                             |                            |
                             +------------+---------------+
                                          |
                                      +----------+
                                      | Manager  |
                                      +----------+

LEVEL 3 — Each sub-agent has its own tools (nT = multiple tools)
                   +-----------+                +-----------+
                   |     nT    |                |     nT    |
                   +-----------+                +-----------+
                         ^                              ^
                         |                              |
           +-----------------------+      +-----------------------+
           | Product Search Agent  |      |      Cart Agent       |
           +-----------------------+      +-----------------------+
```

---

## 12. What You Need to Build

- **Fully develop this system end-to-end.** Everything described above must work.
- **Write modular, testable code.** Create unit tests for individual tools, nodes, and the full graph.
- **Document everything.** Every module, class, and public function needs a docstring.
- **The folder structure is a guide, not a constraint.** Add or remove files as you see fit.
- **The Streamlit app is the primary testing interface.** It must show the agent state after every response so we can see exactly how the agent reasoned.

See `TODO.md` for the detailed task breakdown with acceptance criteria.
