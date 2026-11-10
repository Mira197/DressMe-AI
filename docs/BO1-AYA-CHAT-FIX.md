# BO1 Aya chat language fix

Branch: `BO1_BO4_BO6`. No commit or push was performed.

## Reproduced cause

The actual API completed a wardrobe request using `list_wardrobe`, with the existing blue jeans in its verified gallery selection. Its reply had English prose but these French table headings:

```text
Vêtement / Description | Catégorie | Couleur | Style | Saison | Motif
```

Those headings and a French garment-description example were explicitly present in the higher-priority `SYSTEM_RULES` in `bo1_aya_agent.py`. Passport context was also constructed in French. The frontend's appended user-message instruction to answer in English did not consistently overcome that system context.

`customerText()` in `bo1_aya_englishCopy.ts` rejects foreign-language prose, including mixed-language tables. It therefore replaced a successful API reply with the English fallback. This was not a failed Groq key, an absent wardrobe tool, or an empty database masquerading as a language error.

The running service was checked after restart: it loads repository-root `.env`, uses `openai/gpt-oss-120b`, and its selected key equals the root `.env` key. Only presence/equality booleans were logged; no key value was printed. BO1's effective key also matched `.env`'s `GROQ_API_KEY`, as used by the standalone test.

## Changes

- Made English a server-owned system policy for answers, table headings and follow-ups, including conversations containing historical French messages.
- Replaced French examples and passport instruction text with English; kept original garment data, provenance, IDs for internal tool use, ownership checks and turn-scoped context semantics.
- Translated existing confirmation/freshness messages and Groq failure messages into English without changing their statuses or decisions.
- Kept distinct authentication, model, network, token-limit and rate-limit error codes; retained `max_retries=0`, step limits and no automatic tool replay.
- Removed the frontend's appended language instruction: the original user question now reaches the API unchanged.
- Kept the frontend language fallback and identifier sanitizer. The fallback no longer incorrectly blames the user for not asking in English.
- Added safe model-step/tool-name logging and startup configuration diagnostics, without logging credentials, tool arguments or user prompts.
- Added regression coverage for English system policy across tool results and historical French turns, and mixed-language versus English frontend table rendering.
- Repaired an existing Fashion test fixture that depended on an ignored original-PC PNG. Its fake-runtime tests now generate their own temporary image while still forbidding real store access and unexpected writes.

## Trace and state behavior

The UI sends `POST /api/bo1-aya/chat` with the session UUID and optional passport selection. The API revalidates the selected garment against the authenticated principal before constructing `AgentRequest`. The runner resumes the principal/session-scoped LangGraph checkpoint and resets turn counters and action logs; historical messages remain intact.

The graph invokes the configured model, dispatches validated tool calls, and feeds actual tool results back to the model. The runner selects the current turn's final answer, checks confirmation/freshness claims, removes technical identifiers and independently builds the gallery selection from successful owned-item reads. The frontend renders that response through its existing customer-copy guard.

No history was cleared, no response translator was added, no wardrobe answer was hardcoded, and no failed tool was presented as successful. Historical cached replies remain historical; new turns use the corrected policy.

## Actual validation

- Focused backend suite: **66 passed, 3 skipped**. Includes conversation persistence/isolation, ownership checks, confirmation gates, stale wardrobe reads, Fashion review gates, provider error classification and no tool replay after a rate limit. The existing optional `pytest-asyncio` configuration warning remains.
- Frontend language/copy suite: **4 passed**. TypeScript check and production build passed; the existing large 3D bundle warning remains.
- Real Groq/LangGraph API checks: **8 completed responses**, all HTTP 200, English, without identifier leakage:
  1. The original mixed-language conversation now returns an English wardrobe table.
  2. Its color follow-up correctly identifies blue jeans.
  3. A checked shirts query reports no shirts.
  4. Passport context reports the saved color and its confirmed provenance.
  5. A separate empty wardrobe returns no invented items.
  6. Its follow-up reports zero items and no colors.
  7. A separate populated fixture returns the two seeded test garments: white shirt and blue jeans.
  8. Its follow-up reports two items and the corresponding colors.
- Real agent logs for isolated cases show `list_wardrobe` and `get_wardrobe_insights`, each followed by an answer step. These fixture garments were never inserted into the user's wardrobe.
- Visible Chrome: **2 actual Ask My Stylist turns passed**, including the rendered English wardrobe table and color follow-up. The network requests contained the original questions unchanged; neither fallback appeared and there were no JavaScript page errors. The test used an isolated browser profile without clearing the user's cached history.
- An earlier unpaced sequence encountered the account's real temporary Groq rate limit. Production retry behavior was not changed. Successful checks were subsequently paced, and provider failures now have English messages rather than triggering the language fallback.
- BO1 restarted on **8761** using the same `.venv-bo1`, wardrobe storage, key/model and V9 CPU/material configuration.
- Logical saved-wardrobe database fingerprint unchanged. All **13 existing saved image/3D files checked** retained their hashes. Conversation checkpoints naturally gain the requested test turns.
- V9 readiness remains `available:true`, `loaded:true`, `missing:[]`; the existing generated GLB still returns HTTP 200 and SHA-256 `8a806bbd3fe405110539739442bd8714547a6b903ba14d98ed438f297effed44`.

Local evidence is under ignored `.cache/bo1-chat-fix/`: `before.json`, `after.json`, `isolated-agent.log`, storage fingerprints/backups, `3d-preserved.json` and browser reports/screenshots. No credentials are included in those reports. BO4/BO6 and pre-existing root dependency/model changes were left untouched.
