# Agentic 3-Node Architecture

## Overview

Intelligent agentic system with 3 specialized nodes:

1. **main_agent** - Conversational coordinator (routes and delivers)
2. **product_qa** - Autonomous product expert (searches + answers)
3. **cart** - Cart operations specialist

**Key Innovation:** product_qa autonomously decides when to search using the `search_products` tool, eliminating the need for a separate search node.

## Flow Diagram

### Example 1: Product Search
```
User: "I need airpods"
    ↓
┌─────────────────┐
│  main_agent     │ → Sees product intent → ROUTE:qa
└─────────────────┘
    ↓
┌─────────────────┐
│  product_qa     │ → No primary_product loaded
│                 │ → Autonomously calls search_products tool
│                 │ → Finds 5 results, sets primary_product = results[0]
│                 │ → Presents: "I found 3 products matching your request..."
└─────────────────┘
    ↓
┌─────────────────┐
│  main_agent     │ → Delivers product_qa response to user
└─────────────────┘
    ↓ END
```

### Example 2: Follow-up Question
```
User: "what colors?"
    ↓
┌─────────────────┐
│  main_agent     │ → Sees product question → ROUTE:qa
└─────────────────┘
    ↓
┌─────────────────┐
│  product_qa     │ → Has primary_product (airpods) loaded
│                 │ → Matches user's context
│                 │ → Answers directly from product data
│                 │ → No search needed
└─────────────────┘
    ↓
┌─────────────────┐
│  main_agent     │ → Delivers answer to user
└─────────────────┘
    ↓ END
```

### Example 3: New Product Request
```
User: "do you have shirts?"
    ↓
┌─────────────────┐
│  main_agent     │ → ROUTE:qa
└─────────────────┘
    ↓
┌─────────────────┐
│  product_qa     │ → Has primary_product (airpods) but doesn't match
│                 │ → Autonomously searches for "shirts"
│                 │ → Updates primary_product to shirt
│                 │ → Presents new results
└─────────────────┘
    ↓
┌─────────────────┐
│  main_agent     │ → Delivers response
└─────────────────┘
    ↓ END
```

**Key Innovation:** product_qa intelligently decides when to search vs when to answer from loaded data.

## Node Responsibilities

### 1. main_agent

**Location:** `chat_engine/nodes/agent.py`  
**Prompt:** `chat_engine/prompts/main_agent.py`

**Role:** Conversational coordinator and delivery layer

**Responsibilities:**
1. Greet customers and understand intent
2. Route to appropriate specialist
3. Receive specialist results and deliver to user
4. Handle simple greetings/farewells directly

**Rules:**
- NO product knowledge
- NO product search capability
- Uses routing commands: `ROUTE:qa`, `ROUTE:cart`
- Delivers specialist responses naturally

**Input:**
- User message
- Conversation history (last 10 messages)
- Specialist results (when returning from specialist)

**Output:**
- Routing decision via `current_agent` field
- Final response delivery to user

**Routing Logic:**
- Product questions/searches → `ROUTE:qa`
- Cart operations → `ROUTE:cart`
- Simple chat → respond directly

### 2. product_qa (Autonomous Product Expert) ⭐

**Location:** `chat_engine/nodes/product_qa.py`  
**Prompt:** `chat_engine/prompts/product_qa.py`  
**Tool:** `search_products` (from `chat_engine/tools/product_search.py`)

**Role:** Intelligent product specialist with autonomous search capability

**Responsibilities:**
1. Understand customer product requests
2. Decide when to search vs answer from loaded data
3. Execute searches autonomously using `search_products` tool
4. Present product information
5. Answer product questions
6. Update state with results

**Decision Logic:**
```python
if primary_product exists AND matches user request:
    answer_from_product_data()
else:
    autonomously_call_search_tool()
    update_primary_product(results[0])
    present_results()
```

**Tool Usage (Autonomous):**
- LLM decides when to call `search_products` tool
- No manual routing needed
- Tool binding via `llm.bind_tools([search_products])`

**Input:**
- User message
- `primary_product` (if loaded)
- `search_results` (if available)
- Elasticsearch indices

**Output:**
- `search_results` (top 5 products, if searched)
- `primary_product` (best match, if searched)
- `search_debug` (search metadata)
- `bot_response` (answer or product presentation)

**Key Features:**
- **Autonomous**: Decides when to search without being told
- **Stateful**: Maintains primary_product across turns
- **Intelligent**: Knows when current product matches vs needs new search
- **Clean**: No nested functions, direct tool usage

### 3. cart

**Location:** `chat_engine/nodes/cart.py`

**Role:** Cart operations specialist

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

**Graph:** `chat_engine/langgraph_build.py`

```python
START → main_agent

main_agent checks current_agent:
  - "product_qa" → product_qa → main_agent
  - "cart" → cart → main_agent
  - None → END

product_qa internally:
  - Uses search_products tool when needed (autonomous)
  - No separate routing for search
```

**Key Points:**
- 3 nodes only: main_agent, product_qa, cart
- All specialists return to main_agent
- product_qa autonomously uses search_products tool
- Clean loop: main → specialist → main → END
- No separate search node needed

## Benefits of Agentic Architecture

1. **Truly Agentic:** product_qa autonomously decides when to search
2. **Reduced Complexity:** 3 nodes instead of 4
3. **Intelligent Routing:** LLM tool calling for search decisions
4. **Stateful:** Maintains context across turns
5. **No Manual Coordination:** product_qa handles search + presentation
6. **Clean Code:** No nested functions, direct tool usage
7. **Easy Debugging:** Clear agent_trace shows flow
8. **Extensible:** Add new tools to product_qa without graph changes

## Testing Checklist

- [ ] Greeting: "hi" → main_agent responds directly
- [ ] Search: "need airpods" → product_qa autonomously searches, presents results
- [ ] Follow-up: "what colors?" → product_qa answers from primary_product
- [ ] New search: "show me jackets" → product_qa detects mismatch, searches autonomously
- [ ] Cart: "add to cart" → cart specialist handles operation
- [ ] No assumptions: main_agent never guesses product details
- [ ] Autonomous search: product_qa decides when to search without explicit routing
- [ ] State updates: primary_product and search_results properly updated

## Architecture Evolution

### Previous (4-Node System)
- Separate `product_search` node
- Manual routing: main → search → qa → main
- Fixed flow, not adaptive
- 4 nodes: main_agent, product_search, product_qa, cart

### Current (3-Node Agentic System)
- `product_qa` is autonomous product expert
- Uses `search_products` as a tool (not a node)
- Intelligent decision-making via LLM tool calling
- 3 nodes: main_agent, product_qa, cart
- Adaptive: searches only when needed

### Key Improvements
1. **Reduced nodes:** 4 → 3
2. **Autonomous search:** product_qa decides when to search
3. **Tool-based search:** `search_products` is a tool, not a node
4. **Intelligent routing:** LLM determines search necessity
5. **Cleaner flow:** Fewer hops, more direct

## Implementation Files

**Core Graph:**
- `chat_engine/langgraph_build.py` - 3-node graph definition

**Nodes:**
- `chat_engine/nodes/agent.py` - main_agent (coordinator)
- `chat_engine/nodes/product_qa.py` - product_qa (autonomous expert)
- `chat_engine/nodes/cart.py` - cart specialist

**Prompts:**
- `chat_engine/prompts/main_agent.py` - Coordinator instructions
- `chat_engine/prompts/product_qa.py` - Autonomous expert instructions

**Tools:**
- `chat_engine/tools/product_search.py` - search_products tool
- `chat_engine/utils/rrf_search.py` - RRF hybrid search implementation

**State:**
- `chat_engine/state.py` - AgentState definition
