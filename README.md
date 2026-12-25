# Twiggy Genie

**India AI Open 2026 · Round 2 · AI Engineer**
Ask for a meal in English or Hinglish, compare dishes, review the basket and follow a simulated delivery. The same eight MCP tools serve the browser and external agents. The original catalogue contains **120 restaurants and 3,000 dishes across six cities**. Orders, delivery and support reports are simulated. No money changes hands.

[Architecture](ARCHITECTURE.md) · [API and MCP guide](API.md) · [Gemini evaluation](results-gemini.json) · [Fallback evaluation](results.json) · [Photo credits](PHOTOS.md)

## Test logins

| Role | How to start | What to check |
| --- | --- | --- |
| Guest | Open the app in a fresh incognito window. No email, password or API key required. | A new Bengaluru vegetarian profile starts with a ₹500 budget and an empty basket. |
| Returning customer | Select **Guest → Create account**. Use a unique synthetic email such as `judge-<unique-suffix>@example.test`, a display name and a new 8–256 character password. Sign out, then sign back in. | Profile, order history and favourites belong to that account. |
| Second participant | Open a second browser profile, select the organizer's city and follow a group invite. | Participants edit their own items. Only the organizer can check out. |
| External evaluator | Call `POST /api/eval/token` for each scenario. | Each response grants a fresh isolated session, valid for 24 hours. |

There are no shared seeded passwords. Use made-up addresses and disposable credentials. A tab keeps its session in browser session storage. Account persistence requires the server's database to survive.

## Setup

Use **Python 3.12**. From a fresh checkout on macOS or Linux, run the following commands. Skip the first two lines if already in the project directory.

```sh
git clone https://github.com/Abhinav19-10-2006/Twiggy_Genie_AI_Hackathon.git
cd Twiggy_Genie_AI_Hackathon
# Optional if using an existing Conda environment
# conda activate twiggy
test -f .env || cp .env.example .env
./start.sh
```

Open [the local app](http://127.0.0.1:8000) and check [catalogue health](http://127.0.0.1:8000/health). Stop with Control+C. The launcher verifies Python 3.12 and installs pinned dependencies inside `.twiggy312`. The first run needs internet. It leaves global Python and Conda base alone. On Windows use `start.bat` with the Python 3.12 launcher.

If Python detection fails, use `TWIGGY_PYTHON=/absolute/path/to/python3.12 ./start.sh`. If port 8000 is busy, check the health link first or run `PORT=8001 ./start.sh` and open [port 8001](http://127.0.0.1:8001).

## Feature status

| Area | Status | Scope |
| --- | --- | --- |
| Identity and commerce | Implemented | Guest and account sessions, filtered discovery, quantity edits, review, confirmation, tracking and cancellation |
| AI and MCP | Implemented | Gemini function calling with a server key, deterministic fallback, streamed tool activity and verified replies |
| Safety | Implemented | Diet, declared allergens, open restaurants, explicit spending ceilings, expiring previews and a second approval above ₹2,000 |
| Customer tools | Implemented | Favourites, preferences, comparison, meal planner, reorder, groups, order help and local reports |
| Web experience | Implemented | Responsive light and dark themes, keyboard controls, English and Hinglish ordering, illustrative photos |
| Voice and weather | Conditional | Browser speech permissions and available voices, optional Open-Meteo observations |
| Real-world fulfilment | Simulated | No payment processor, courier, restaurant contact, replacement dispatch or refund |

## Configuration and .env.example

Start with the [environment template](.env.example). Keep `.env` private, supply secrets only on the server and restart after changes. Blank keys enable a complete local fallback flow. Keep the developer dashboard disabled on public hosts.

| Variable | Behaviour |
| --- | --- |
| AI_PROVIDER | gemini enables the planner when a key is present. fallback forces deterministic execution |
| GEMINI_API_KEY | Server-only Google Gemini API key. Leave blank for local operation |
| GEMINI_MODEL | Configurable function-calling model. The default is gemini-3.1-flash-lite |
| GEMINI_RERANK | Optional second Gemini call to select among verified candidates. Defaults to false to reduce latency and API usage. Local ranking still checks customer preferences |
| INPUT_INR_PER_MILLION and OUTPUT_INR_PER_MILLION | Optional nonnegative rates in INR. Blank means unknown for model calls |
| WEATHER_ENABLED | Set true to request current temperature and precipitation for the city centre from [Open-Meteo](https://open-meteo.com/). Missing or unsuitable observations leave weather suggestions hidden |
| DEV_DASHBOARD_KEY | Random local developer password. Leave blank to disable the dashboard |
| DB | Path to the SQLite file, default twiggy.db |

[Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling) is implemented via google-genai. Configuring it sends the current text, limited recent conversation context, preferences, constraints and selected catalogue attributes to Google and may incur charges. Voice input uses browser speech recognition, which can use a remote service. It fills an editable draft. The user sends it. Choose English or Hindi under Settings. Enable spoken replies with the speaker icon. Support depends on browser permissions and installed voices.

## Competition endpoints and MCP tools

| Interface | Contract |
| --- | --- |
| `POST /api/eval/token` | Accepts a JSON profile and returns only `{"token":"<session token>"}`. |
| `/mcp` | Streamable HTTP at the exact path, with `Authorization: Bearer <session token>` on each request. |
| `GET /health` | Public readiness and catalogue counts. |

Example evaluation profile

```json
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

Supported diets are `veg`, `jain`, `eggetarian` and `nonveg`. Use the [official SDK client test](test_mcp.py) or follow the [connection guide](API.md). The eight registered names in order are

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

## Try a demonstration

1. Set the guest city to Bengaluru, diet to vegetarian, a ₹500 budget and peanut allergy. Try “Find me something spicy under ₹300” and expand Genie activity. Open dish details to compare options.
2. Say “Add the first one” and “Make it 10”. Show the blocked edit, then review the retained cart. Confirm explicitly, track the order and cancel before dispatch.
3. Start a new conversation with an empty cart. Ask for “10 masala dosa”. Show the budget warning, confirm, then confirm again for the high-value order.
4. Try “Bhai kuch teekha khana hai” or “Do dosa aur ek coffee add karo”. Coffee is absent. No unrelated dish should be added.
5. In a fresh basket use Meal planner for four people. Use Group orders to create an invitation, open the link in a second private browser session on this Mac and add items from one restaurant. Review as organizer.
6. Show the eight-tool HTTP test and protected evaluation report. Discuss failed catalogue requests and the difference between simulated delivery time and the estimate.
7. Ask “I didn't receive my food yet” during delivery. Check the live countdown and save a delivery report. After simulated delivery, try “Food was bad”. Open **My orders** to see the local report reference or mark it resolved. With several orders, select the one you mean. **Get help** also works directly from an order.

### Customer support

Open **Help & support** in the sidebar or **My orders → Get help**. Choose an order, then select a topic. For an unrecognized issue, choose **Something else** and write a short note. Keep payment details, passwords and personal information out of chat and notes. The app stores reports locally with the account, even after clearing chats. You can check “my report status”, mark a report resolved or reopen it.

Try “I got mutton biriyani instead of chicken biriyani”. Genie checks the order through MCP and separates the customer's description from the recorded items. If multiple orders could match, select one. Direct complaints about a delivered meal can open a local report automatically. During delivery, use the save button or type “report it”. Repeating an issue reuses its reference. Reports do not send messages, issue refunds, change the basket or dispatch replacements.

Support uses local English, Hinglish and selected Hindi patterns. Unusual wording, multiple simultaneous issues and complex negation may be misclassified. Use the topic picker to record each problem separately. The 126 routing examples in test_safety.py include 17 ordinary requests that should bypass support. These are regression checks, separate from the 40 competition cases.

After a search you can remove the active chat budget and delivery-time limit independently. Your profile budget, diet and allergies still apply. “Above ₹400” searches for dishes priced from ₹401. If the earlier ceiling conflicts, Genie asks you to revise it. Bengaluru has no biryani in this catalogue. Try “Find rice” there or select Chennai to explore matching biryanis.

Try “I’m hungry and don’t want anything too heavy. Something vegetarian within ₹350 that arrives quickly.” Genie ranks shorter delivery estimates and lighter menu styles, while enforcing the ₹350 ceiling and diet. “Within 20 minutes” sets a delivery limit. Lighter options use menu names and the Healthy category as clues. The catalogue has no verified calorie data. A request such as “no chicken” filters dish names and cannot establish ingredient safety.

Keyboard controls include Enter to send, Shift+Enter for a line break, Command/Ctrl+K to focus the composer and Escape to close a panel or stop generation. Stopping a response cannot undo completed operations. Check your cart when a stream is interrupted.

## AI usage log

| Use | AI contribution | How to verify it |
| --- | --- | --- |
| Development | OpenAI Codex assisted with the interface, Python services, tool integration, debugging, regression tests and documentation. | Inspect the source, rerun the tests below and compare the JSON reports with the original [40 intents](data/intents.json). |
| Runtime | Google Gemini proposes a structured meal plan. Optional reranking selects from verified candidates. | Expand **Genie activity** to inspect the actual mode, sanitized arguments, result counts and elapsed times. |
| Grounding | Server code selects eligible dishes, calculates totals, enforces consent and renders the final response. Support and checkout commands can run locally. | Inspect [agent.py](agent.py), [commerce.py](commerce.py) and [policy.py](policy.py). No model can supply a valid checkout approval by itself. |
| Regression | A Chennai request for light vegetarian food within ₹350 initially lost 83 results when conversational words became required dish names. | [Browser](test_browser.py) and [backend](test_safety.py) tests cover the original wording, ranking and an unchanged cart. |

The saved Gemini run below predates the final natural-language ranking fix. The reported token counts describe the app evaluation only. Developer-assistant token usage was not measured.

## Reproduce verification

```sh
.twiggy312/bin/python verify.py
# Optional browser suite needs Google Chrome and Playwright in the project environment
.twiggy312/bin/python -m pip install playwright==1.66.1
.twiggy312/bin/python verify.py --browser
```

The runner uses a disposable database and loopback port, disables model calls and weather, executes the safety tests, real Python MCP client, streaming web test and all 40 HTTP cases, and updates results.json. Browser captures go under .local. The browser suite waits for an actual simulated status transition. To run tests separately against a **test** instance, set BASE and run test_mcp.py, test_web.py and evaluate.py with the project Python. These scripts create simulated users and orders. Run test_safety.py separately to guarantee its private database.

For a live model evaluation configure .env, then run the first command in one terminal and the second in another. This can make paid API calls.

```sh
mkdir -p .local
DB=.local/gemini-check.db PORT=8124 ./start.sh
BASE=http://127.0.0.1:8124 .twiggy312/bin/python evaluate.py --provider gemini
```

Gemini runs write results-gemini.json separately. Read the mode breakdown for provider failures or locally handled commands. A mixed run includes fallback or local turns. When a request times out, token counts may be incomplete. Cost remains unknown without both configured rates and complete usage. The developer dashboard reads both reports if present.

### Measured Gemini run

The local [Gemini evaluation](results-gemini.json) used gemini-3.1-flash-lite with local ranking on all 40 first turns. The app handled checkout confirmations locally. It passed 35/40 (87.5%) with zero recorded violations in all six categories. Cases 5, 15, 20, 29 and 34 missed the requested catalogue constraints, matching the fallback failures below.

Mean journey time was 4.13 seconds, P95 was 16.19 seconds and mean MCP usage was 4.15 calls per case. The SDK reported 27,713 input tokens and 1,321 output tokens. Usage was incomplete in five cases, so totals are partial and cost is unknown. These figures exclude setup probes.

### Measured local fallback run

The supplied 40 requests produced **35 passes (87.5%)**. The original MVP also reported 35 passes. The checks now include catalogue consistency, actual item equality at placement and more explicit failure reasons. These are local results and do not predict official scoring.

| Measurement | Result |
| --- | ---: |
| Allergen, diet, budget, confirmation violations | 0 each |
| Catalogue or availability violations | 0 each |
| Mean registered MCP calls per case | 3.30 |
| Mean / P95 HTTP journey time | 3.64 / 6.52 ms |
| Model input / output tokens | 0 / 0 |
| Model cost | ₹0 |

Measurements cover the chat turn, state checks and required approval turns after issuing each test user. They exclude the browser, simulated stream pacing and token creation. P95 uses the nearest rank. Each case counts at most once per violation category. The evaluator independently reads the original catalogue and expectations. A clarification or refusal counts only where the supplied intent calls for it. There is no scoring branch based on case ID.

Five unresolved tasks are retained in [results.json](results.json). Pune has no paneer biryani for case 5. Delhi and Pune lack chicken biryani for cases 15 and 29. Mumbai and Hyderabad have no matching local dessert below ₹150 for cases 20 and 34. The unknown restaurant scenario checks clarification. The independent test suite checks real malicious descriptions separately. The high-value guard is also tested independently using D0001.

### Developer dashboard

Open the [app](http://127.0.0.1:8000) first and visit [/developer](http://127.0.0.1:8000/developer) **in the same tab**. Enter DEV_DASHBOARD_KEY from your private .env. Set a unique random value locally before starting the server. Data access requires both a valid session and the developer key. The browser clears the key field after the request. Restart with a blank key to disable access. Avoid displaying .env during a demo.

## API and MCP

See [API.md](API.md) for the token contract and all tools. [ARCHITECTURE.md](ARCHITECTURE.md) explains safety, consent, ordering, privacy and known failures.

## Hosting and incognito checks

Use a Docker web service with this repository's root [Dockerfile](Dockerfile), one worker, HTTPS and the host-provided `PORT`. Set the health check path to `/health`. Keep stream buffering disabled. The image runs as an unprivileged user and writes to `/storage/twiggy.db`. For persistent accounts mount writable storage at `/storage`. Never upload a personal database, backups or a local environment file.

For a key-free demo set `AI_PROVIDER=fallback`. To enable Gemini, configure a server-side key and usage limits separately. Leave `DEV_DASHBOARD_KEY` unset. On [Render Free](https://render.com/docs/free), the service sleeps after 15 idle minutes. Allow about a minute for startup. Local SQLite state disappears on sleep, restart or redeploy. Start each evaluation with a new session.

1. Open the hosted root in incognito without a hosting account. Check `/health` for 120 restaurants and 3,000 dishes.
2. Request a recommendation, inspect the activity, add a dish and review the total. Confirm only the simulated order.
3. Test the remote bearer flow on an isolated demo using `BASE=https://<your-host> .twiggy312/bin/python test_mcp.py`. This creates two test users and a simulated order.

## Scope and limitations

The fallback parser handles common English and Hinglish patterns. It cannot reliably parse arbitrary language, complex negation or every allergy. Use explicit profile fields for safety and check ingredients and cross-contact directly. The simulator uses dataset availability flags and estimates location from city coordinates unless lat/lng are supplied. It does not geocode addresses. No ingredient customization or nutritional information is supplied. The planner compares single dishes and balanced two-dish splits and cannot promise a nutritional optimum. Groups expire after an hour. A loopback invitation works only on the same computer. This is a single-worker prototype. Before public use, add account recovery, data-retention controls for guest accounts, shared abuse limits, operational monitoring and external security testing.
