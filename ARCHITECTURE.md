# Twiggy Genie architecture

One FastAPI process serves the browser and the official Python MCP SDK. Both paths use the same registered tools and server-side commerce rules. [Setup and test logins](README.md) · [API contract](API.md)

## Request diagram

```mermaid
flowchart TD
    Web["Browser"] -->|POST /api/eval/token or account login| Session["Session issuer"]
    External["External MCP client"] -->|POST /api/eval/token| Session
    Session --> DB[("SQLite")]
    Web -->|Bearer| Auth["Authentication and rate limits"]
    External -->|Bearer| Auth
    Auth -->|POST /api/stream or /api/chat| Turn["Turn router"]
    Turn -->|Meal request| Planner["Gemini function calling or local parser"]
    Turn -->|Order issue| Help["Local support"]
    Planner --> Executor["Validated plan and ranking"]
    Auth -->|/mcp| MCP["Streamable HTTP"]
    MCP --> Tools["Eight registered FastMCP tools"]
    Auth -->|POST /api/tools/name| Tools
    Executor --> Tools
    Help -->|track_order| Tools
    Help -->|Reports| DB
    Tools --> Rules["Catalogue, diet, budget and confirmation checks"]
    Menu["Read-only menu JSON"] --> Rules
    Rules --> DB
    DB --> Events["Authenticated /api/live"]
    Events -->|SSE| Web
```

The diagram shows the commerce path. The browser also uses authenticated profile, group and history routes. An agent call invokes a registered tool in-process. External clients initialize an MCP session at the exact path `/mcp` and present their bearer on every request. The evaluator always starts with a new user via `POST /api/eval/token`.

| Task | Exact tool names |
| --- | --- |
| Discover | `search_restaurants`, `get_menu` |
| Edit and inspect | `add_to_cart`, `view_cart` |
| Review and commit | `preview_order`, `place_order` |
| Follow up | `track_order`, `cancel_order` |

## Code map

| File | Responsibility |
| --- | --- |
| app.py | FastAPI lifespan, routes, validation errors, discovery, streaming and optional weather |
| auth.py | Account validation, password derivation, hashed sessions, rate limits and response headers |
| storage.py | Environment loading, schema, compatibility defaults and transaction scope |
| commerce.py | Eight typed official SDK tools and the order state machine |
| policy.py | Catalogue allowlist, indices, aliases, compatibility, cart totals and travel time |
| agent.py | Turn state, language rules, ranking, meal combinations and approval flow |
| support.py | Local complaint routing, order selection, verified tracking and per-order reports |
| support_topics.py | Ordered intent patterns and bilingual guidance. The same topic list supplies the browser picker and validates support requests |
| provider.py | Google Gen AI SDK, constrained function calls, retries and usage accounting |
| groups.py | Group membership, invitations, subtotals, validation and checkout |
| static/ui.js and static/main.js | Escaped components, browser state, keyboard actions, voice, REST, NDJSON and SSE |
| evaluate.py and static/report.js | Independent HTTP checks and protected local report |

## Data model

The three SQLite tables are defined in [storage.py](storage.py). The diagram shows logical relationships. Application code enforces membership and ownership. SQLite has no declared foreign keys in this schema.

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : authenticates
    USERS ||--o{ PARTIES : organizes
    USERS }o--o{ PARTIES : participates
    USERS {
        TEXT id PK
        TEXT email UK
        TEXT password
        TEXT state
    }
    SESSIONS {
        TEXT hash PK
        TEXT uid
        REAL expires
    }
    PARTIES {
        TEXT code PK
        TEXT owner
        REAL expires
        TEXT data
    }
```

| Record | Contents and relationships |
| --- | --- |
| `users` | Random user ID. Guest email and password are null. Registered users have a normalized email and a derived password hash. |
| `users.state` | JSON profile, restrictions, preferences, history, favourites, personal cart, current group reference and pending preview. The cart maps dish IDs to quantities. |
| Orders and reports | Nested in the owning user's state. Orders capture items, prices, totals, creation time and status. A report links to an order and issue, with a private reference and resolution status. |
| `sessions` | Token digest linked by `uid` to one user. Expiry uses Unix seconds. A user can hold several sessions. |
| `parties` | The code is the digest of the invitation. The JSON includes the invitation, a version and participant carts keyed by user ID. The owner alone can check out. Treat database backups as sensitive. |
| Catalogue | [Restaurants](data/restaurants.json) and [dishes](data/dishes.json) load into memory. Each dish references a restaurant by `restaurant_id`. Original IDs such as `R001` and `D0001` remain unchanged. |
| Evaluation | [Sample intents](data/intents.json) drive a separate HTTP test runner. Saved reports contain measured case outcomes. The agent does not route by intent ID. |

## Design trade-offs

| Decision | Benefit | Cost and next step |
| --- | --- | --- |
| One worker with SQLite and per-user JSON | Checkout and preview invalidation fit in one transaction. The app runs on a laptop. | Writes serialize and large histories cost more to update. Move orders to indexed tables and coordinate locks before scaling across workers. |
| Shared in-process tools plus HTTP MCP | The UI and agents use identical commerce checks without extra local network calls. | In-process tests alone miss transport failures. [test_mcp.py](test_mcp.py) exercises all eight tools over HTTP. |
| Constrained Gemini plans and verified response templates | Prices, IDs and availability come from the catalogue and user state. Deterministic mode remains available offline. | Unfamiliar phrasing can need clarification. Reranking adds a model call, latency and potential cost. |
| Accelerated delivery events | A short demo can show every order state. | Simulation time differs from the preparation and distance estimate. No courier is involved. |
| Free Docker hosting | A reviewer can open a public URL without installing Python. | On [Render Free](https://render.com/docs/free), sleep and restarts reset the SQLite file. Use persistent storage for durable accounts. |

## Identity, storage and concurrency

SQLite retains the existing users and sessions tables and adds parties. Each user owns a JSON state with a profile, personal basket, order snapshots, history, preferences and pending preview. Existing records receive defaults on read. Email and password fields stay outside returned state. PBKDF2-HMAC-SHA256 uses the random account ID as salt and 600,000 iterations. Password computation runs off the event loop. Sessions are random 32-byte bearer values stored only by digest server-side and expire after 24 hours. Logout revokes the current session. The UI keeps the bearer in tab session storage.

Middleware resolves the bearer before entering the MCP or application handlers. The request identity is a ContextVar. Reads of an order always use the authenticated user's own order map. A single Uvicorn worker owns one SQLite connection. Each mutation uses BEGIN IMMEDIATE, reads the latest state and writes it back before yielding control. Concurrent placement attempts must see either a valid preview or the consumed state. Agent turns use a per-user asyncio lock. A provider call never holds a database transaction.

## Asking, acting and grounding

Order complaints take a local path before meal planning. The router asks the user to select an order when several are plausible. It calls track_order with the selected ID and rechecks ownership and cancellation inside the report transaction. A separate map in the user's SQLite state holds one reference per order and issue. Reports never change the MCP order object. They persist through chat resets and are visible only to the order owner. The support turn disables pending chat approval so a follow-up cannot confirm an old basket. Support history stays out of Gemini's meal planning context.

Urgent wording takes priority over normal order lookup. The guidance uses [India’s emergency response number](https://mha.gov.in/index.php/nirbhayaerss-section) and [NHS warning signs of anaphylaxis](https://www.nhs.uk/conditions/anaphylaxis/). The app cannot contact responders. A user note is an unverified statement. Only order snapshots supply item names, quantities and prices in the receipt. Complaint details receive basic redaction and HTML escaping. Redaction cannot detect every secret. A repeated report with new details adds them to the same reference and reopens it. The most recent 1,500 characters of notes are retained per issue.

The local executor recognizes confirmation, cancellation and status commands. It asks for clarification on ambiguous quantities, unsupported restaurant references and vague requests. Suggestions can be selected by position. Individual meal requests can build a basket with a preview. An explicit swap identifies one target. Adding another dish never implicitly empties the basket. Multi-item changes pass one validated batch to add_to_cart. Reorders use saved identifiers and current catalogue prices.

With a configured key the official Google SDK receives a bounded plan_meal function schema, recent user turns and outcome summaries, constraints, selected profile fields, preferences and basket IDs. The executor combines accepted filters and invokes the registered search_restaurants tool. With optional reranking, a preliminary search supplies up to eight candidates by position and verified numeric or categorical attributes. A second model call may choose a candidate. The original SDK content is preserved for the function-response round trip. A proposal can influence the search and ranking. Server code still verifies matching, quantities and eligibility. Only server templates and validated tool values reach the response. The agent never executes arbitrary model text, approval flags or an invented order ID.

The planner runs one round by default. GEMINI_RERANK=true enables a second selection round. Each call has a 15-second SDK timeout, above the ten-second minimum observed in the live API. There is one retry for transient failures, no immediate retry on client errors, a 40-second outer deadline and a ten-call MCP ceiling per turn. On failure the local parser takes over and records a visible warning. SDK token metadata is split into prompt and remaining tokens. Optional INR rates per million provide an estimate. Partial metadata or a failed request makes cost unknown. The stream delivers real tool activity followed by incremental presentation of the verified response. Raw model generation and private reasoning are never streamed.

Descriptions are omitted by the catalogue allowlist, including malicious instructions present in the supplied data. Menu names are displayed as escaped text and excluded from model search results. Activity records include allowlisted inputs, elapsed time, success and counts or totals. Confirmation secrets and authorization headers are excluded. The input scrubber reduces accidental disclosure. Never type secrets into a conversation.

## Safety and consent

A model can misunderstand language or fail. Each commerce mutation therefore enforces the same rules even when a client calls MCP directly. User dietary rules and additional chat restrictions are intersected. Aliases such as groundnut and milk map to catalogue labels. Undeclared ingredients and cross-contact cannot be ruled out. Unrecognized allergy categories block ordering. Only dishes from one open local restaurant can share an order. The dataset's is_open flag is the simulator's availability source.

Travel minutes equal the ceiling of approximate geographic distance in kilometres multiplied by 2.5. Coordinates default to the mean restaurant location in the selected city. The cart ETA adds the maximum preparation time, assuming parallel cooking. The total is the sum of catalogue unit prices multiplied by quantities. There are no simulated taxes or fees. An explicit ceiling is enforced on mutation and review. For integer prices, “under 300” means at most ₹299. Above the default profile budget the preview warns about the extra spend and placement requires approval.

A preview generates a random identifier with a 300-second expiry. A digest binds it to the authenticated user, the reviewed items and amounts, profile, request constraints and any group version. Cart edits and profile changes invalidate previews. Placement recomputes eligibility and the digest, consumes the preview in the same transaction as the order and rejects stale or reused values. Above ₹2,000 the first approval records a challenge even if both flags were submitted. Another approval is required. The web challenge rotates its ID. External clients must show the preview and collect both human decisions. A bearer client can assert consent, so the service cannot independently prove a person clicked a button.

Orders progress through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED in 30-second steps. This accelerated two-minute simulation is independent of the food ETA. Cancellation before dispatch persists CANCELLED. SSE rechecks the session and reports changed order and group state at two-second intervals.

## Memory and groups

The server keeps the last 60 conversational turns per user, with a six-turn current-thread context window. New conversations preserve the basket, dietary and allergy restrictions. Temporary time, spice and spending limits reset for an empty basket. Settings can clear history, favourites, preferences and conversational limits while retaining profile restrictions and order records. The usual meal is derived from non-cancelled personal order frequency. Explicit settings influence ranking. Voice and theme choices are browser-local.

One-hour invitation secrets travel in URL fragments. A join operation requires a bearer and matching city. Each participant edits only their own quantities. All contributions must satisfy both personal restrictions and the organizer's filters. Only the organizer can preview and place a group order. Every member change increments a version, so stale previews fail. The personal cart stays separate. The organizer owns the resulting order.

## Failures found during verification

A Chennai recommendation initially found 83 eligible dishes, then removed all of them by treating conversational words as dish names. Search terms now use catalogue vocabulary. Vague urgency affects ranking, and numeric delivery limits remain binding. With default local ranking, the executor runs one combined catalogue search after applying the user's constraints. Chrome coverage checks the original sentence, three suggestions and an unchanged cart.

A live Gemini search repeated “dosa” as a cuisine. The resulting filter hid eligible dishes. The planner now exposes the actual cuisine list in its schema and validates that field against the catalogue. The regression suite checks that a dish name misplaced in the cuisine field does not block the matching vegetarian dishes.

An open-ended priced request for an absent smoothie initially selected an unrelated dish. The parser now checks unfamiliar food words before auto-adding. The regression test requires a blocked result and an empty basket. A separate two-browser test exposed an invalid GET body on the live stream. Sending no body restored group updates. The supplied Pune office request still fails because the city lacks the requested paneer biryani. The UI explains missing local listings and only proposes related alternatives when eligible. The evaluation continues to count that as a miss.
