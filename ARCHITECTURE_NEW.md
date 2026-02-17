# New 4-Node Architecture

## Overview

Clean separation of concerns with 4 specialized nodes:

1. **main_agent** - Greeter and router (NO product knowledge)
2. **product_search** - Finds ~3 products, sets primary_product
3. **product_qa** - Answers questions using primary_product ONLY
4. **cart** - Handles cart operations

## Flow Diagram

```
User: "I need airpods"
    ↓
┌─────────────────┐
│  main_agent     │ → Sees product intent → ROUTE:search
└─────────────────┘
    ↓
┌─────────────────┐
│ product_search  │ → Searches, returns 3 results, sets primary_product = results[0]
└─────────────────┘
    ↓
┌─────────────────┐
│  main_agent     │ → Presents results to user
└─────────────────┘
    ↓
User: "what colors?"
    ↓
┌─────────────────┐
│  main_agent     │ → Sees follow-up question → ROUTE:qa
└─────────────────┘
    ↓
┌─────────────────┐
│  product_qa     │ → Extracts from primary_product, answers
└─────────────────┘
    ↓
┌─────────────────┐
│  main_agent     │ → Presents answer to user
└─────────────────┘
```

## Node Responsibilities

### 1. main_agent

**Location:** `chat_engine/nodes/main_agent.py`  
**Prompt:** `chat_engine/prompts/main_agent.py`

**Single Responsibility:** Route customer requests to specialists

**Rules:**
- NO product knowledge
- NO assumptions about products
- Only greets and routes
- Uses routing commands: `ROUTE:search`, `ROUTE:qa`, `ROUTE:cart`

**Input:**
- User message
- Conversation history (last 10 messages)

**Output:**
- Routing decision via `current_agent` field
- Optional greeting/acknowledgment message

### 2. product_search

**Location:** `chat_engine/nodes/new_product_search.py`

**Single Responsibility:** Find products and set primary_product

**Rules:**
- Execute hybrid search (text + similarity + RRF)
- Return top 3 results
- Auto-set `primary_product = results[0]`
- NO interpretation, just search

**Input:**
- User's search query (from `user_message`)
- Elasticsearch indices

**Output:**
- `search_results` (list of ~3 products)
- `primary_product` (top result)
- `search_debug` (search metadata)

### 3. product_qa

**Location:** `chat_engine/nodes/product_qa.py`  
**Prompt:** `chat_engine/prompts/product_qa.py`

**Single Responsibility:** Answer questions about primary_product

**Rules:**
- ONLY use data from `primary_product`
- NO assumptions or guesses
- If data missing → say so explicitly
- If asked about other products → suggest new search

**Input:**
- `primary_product` (full product object)
- User's question

**Output:**
- Factual answer extracted from primary_product
- Message to user

### 4. cart

**Location:** `chat_engine/nodes/new_cart.py`

**Single Responsibility:** Execute cart operations

**Rules:**
- Add, remove, update quantities
- Use product IDs from search results or primary_product
- Return updated cart state

**Input:**
- User's cart request
- Current cart
- Available products (search_results, primary_product)

**Output:**
- Updated cart
- Confirmation message

## State Schema

**Key Fields:**

```python
{
    "messages": [...],              # LangChain messages
    "user_message": "...",          # Latest user input
    "bot_response": "...",          # Latest bot output
    
    "current_agent": "...",         # Routing target (or None)
    "agent_trace": [...],           # Node execution history
    
    "search_results": [...],        # Top 3 products
    "primary_product": {...},       # Top result (auto-set)
    
    "cart": [...],                  # Cart items
    "conversation_history": [...]   # Full history
}
```

## Routing Logic

**Graph:** `chat_engine/langgraph_build_new.py`

```python
START → main_agent

main_agent checks current_agent:
  - "product_search" → product_search → main_agent
  - "product_qa" → product_qa → main_agent
  - "cart" → cart → main_agent
  - None → END
```

**Key Points:**
- All specialists return to main_agent
- main_agent presents results to user
- Clean loop: main → specialist → main → END

## Benefits of New Architecture

1. **Clear Separation:** Each node has ONE job
2. **No Assumptions:** main_agent can't guess about products
3. **Automatic Primary:** No manual set_primary_product tool
4. **Simple Routing:** String-based commands, no tool complexity
5. **Easy Debugging:** Trace shows exact flow
6. **Extensible:** Add new specialists without touching main_agent

## Testing Checklist

- [ ] Greeting: "hi" → warm welcome
- [ ] Search: "need airpods" → finds products, sets primary
- [ ] Follow-up: "what colors?" → answers from primary_product
- [ ] New search: "show me jackets" → new search, new primary
- [ ] Cart: "add to cart" → adds primary_product to cart
- [ ] No assumptions: main_agent never guesses product details

## Migration Notes

**Old System:**
- `agent.py` (Manager with tools)
- `tools.py` (Tool execution node)
- Manual `set_primary_product` tool
- Complex recursion guards

**New System:**
- `main_agent.py` (Simple router)
- `new_product_search.py` (Auto-sets primary)
- `product_qa.py` (QA specialist)
- `new_cart.py` (Cart specialist)
- String-based routing (no tools in main_agent)

**To Activate:**
- Workflow already updated to use `langgraph_build_new.py`
- All new nodes created and exported
- Just restart the Streamlit app
