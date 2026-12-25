# Local API reference

The origin is http://127.0.0.1:8000. Use application/json for request bodies. Authenticated requests carry an Authorization header containing Bearer followed by a space and the session token. Keep tokens, confirmations and invitation links private.

## Competition token and identity

POST /api/eval/token creates a fresh isolated guest every time. The response has only a token field. Example request body

```json
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

Accepted diets are veg, jain, eggetarian and nonveg. Cities are Bengaluru, Mumbai, Pune, Delhi, Hyderabad and Chennai. Optional profile fields include name, address, lat and lng. Defaults are Bengaluru, veg, no declared restrictions and ₹500. Both coordinates are needed to override the city centre. Supported allergen categories are peanut, tree_nut, shellfish, dairy, egg, gluten and soy.

| Method and path | Access and purpose |
| --- | --- |
| GET /health | Public catalogue counts and readiness |
| POST /api/signup | Profile plus email and password of 8–256 characters. Returns a bearer token |
| POST /api/login | Email and password. Returns a new 24-hour session |
| POST /api/logout | Revokes the supplied session |
| GET /api/me | Profile, personal cart, orders, local reports, history, limits, preferences and current group |
| POST /api/reports/{reference}/resolve | Mark a local report resolved. Only the report owner's session can do this. Returns the updated report or HTTP 404 |
| POST /api/reports/{reference}/reopen | Reopen the same local reference. Ownership checks match resolution |
| POST /api/profile | Replace the complete profile. Retain desired restrictions and optional coordinates in the body |
| GET /openapi.json | Authenticated machine-readable FastAPI schema |

## MCP connection

Use an official Streamable HTTP client and the exact URL **http://127.0.0.1:8000/mcp**. In MCP Inspector select Streamable HTTP, add the bearer header and initialize. List tools to inspect input and output schemas. The transport is stateless and every request needs the header. The Python example in test_mcp.py obtains its own disposable credentials and exercises all eight calls without printing tokens. Run it against a test database.

| Tool | Arguments and behaviour |
| --- | --- |
| search_restaurants | Optional query, dish_query, cuisine, city, restaurant_id, veg, diet, allergens, min_rating, min_price, max_price, min_spice, max_spice, max_prep and max_eta. Rating is the restaurant rating. Price bounds are inclusive per unit in INR. Use dish_query for dish words only. The listed_in_city flag reports menu presence before availability and user filters. Times are minutes. Returns restaurants with nested dishes and a total dish count |
| get_menu | restaurant_id such as R001. Inspect is_open before recommending. Returns compatible local dishes |
| add_to_cart | dish_id such as D0001, quantity from 0 through 100, mode add, set, swap, replace or clear. Set zero to remove. A swap needs remove_id. Additional lines use an additional array of dish_id and quantity objects. Clear still requires a valid dish_id. Only use replace or clear on an explicit request |
| view_cart | No parameters. Returns items, quantities, total, delivery estimate and budget flags |
| preview_order | Optional group boolean. Creates a five-minute confirmation tied to that user and exact reviewed state |
| place_order | Requires confirmation_id. Set accept_over_budget only with specific permission. A response with again requires another separate approval and confirm_high_value=true on the retry |
| track_order | Optional order_id, defaults to the latest personal or organized order |
| cancel_order | Optional order_id. Requires a cancellation request. Cancellation ends at dispatch |

Show the full preview, budget warning and total before asking for approval. Stop if the user declines. Re-preview after any change. Do not prefill a second approval. A successful placement returns a server-generated order_id. Tool business errors have a string error field. Check that field before reading any other values. Schema errors follow the MCP SDK error protocol. POST /api/tools/{name} accepts the same JSON tool arguments and returns structured results directly. Invalid REST arguments yield HTTP 422.

## Chat and discovery

Both chat endpoints handle order complaints before meal planning. A response with kind `support` includes an issue and may include choices, order_id, offer_report or a saved reference in the support object. To choose an order, send text and an optional support object containing order_id and issue. GET /api/me returns `support_topics` keyed by accepted issue codes with group and label pairs, and `cancelled_topics` for cancelled orders. The additional code `help` opens the topic picker.

Set `report` to true only for an explicit request to save a report. Use `other` with a short `note` of up to 300 characters for an unlisted order issue. The `receipt` action shows verified totals without filing anything. Direct statements of delivered meal problems can save a report automatically. Reports are local, deduplicated by order and issue within the authenticated user, and never trigger cancellation or reimbursement. The eight MCP schemas are unchanged.

| Method and path | Request or response |
| --- | --- |
| POST /api/chat | Required text of 1–500 characters. Optional language auto, en-IN or hi-IN, reorder_id, review_group and approval. Returns kind, reply, mode, tools, trace, cards, usage, warning and a transient approval when applicable |
| POST /api/stream | Same body. Read newline-delimited JSON events for planning, tool start, activity, words and final result. Use a streaming decoder |
| GET /api/live | Authenticated SSE stream of order, report and group snapshots. Use fetch with the bearer header. Reconnect on completion |
| GET /api/discover | Current eligible dishes, time-of-day picks, restaurants and favourites |
| GET /api/weather | Optional weather suggestion, empty object when disabled or unavailable |
| POST /api/new | Start a fresh conversation. Retains allergy and diet restrictions |
| POST /api/preferences | Replace ranking preferences with optional cuisine, spice from 0 to 5 and fast boolean |
| POST /api/favourite/{dish_id} | Toggle a saved dish |
| POST /api/reset | Clear conversation history, chat limits, ranking preferences and favourites. Keeps account, orders, cart and profile restrictions |
| POST /api/groups/create | Create an organizer-owned invitation valid for one hour |
| POST /api/groups/join | Body carries invite from the fragment. Requires same city |
| POST /api/groups/items | Body carries dish_id and delta of 1 or -1 for the caller's contribution |
| POST /api/groups/leave | Participant leaves or organizer ends the group |
| GET /api/dev/results | Requires bearer and X-Dev-Key matching DEV_DASHBOARD_KEY. Reads local reports only |

For routes with no input send an empty JSON object on POST. HTTP 401 means a missing or expired session, 403 means denied developer access, 409 signals a conflicting operation and 429 means retry after the one-minute rate window. An absent developer key disables the report.
