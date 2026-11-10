# BO1 season review and multi-season support

Branch: `BO1_BO4_BO6`. Existing confirmed wardrobe rows and generated assets are not migrated or reclassified.

## Cause and changes

The previous CLIP vocabulary only compared Spring, Summer, Autumn and Winter. It could not propose All Seasons or transitional use, and automatic season suggestions excluded bags and accessories. The review UI then filled a season from the top match even when the backend abstained. Single-value validation also prevented saving combinations. Saved items had no dedicated season correction control, and the filter used “All Seasons” both for no filter and for actual year-round items.

- Added reviewed year-round and Spring + Autumn CLIP descriptions. Category-specific versatile candidates include jeans, basic shirts, shoes, handbags and selected accessories. Category alone never assigns All Seasons.
- Every photo-based season proposal remains ambiguous/review-required. Close scores remain Unknown rather than being forced to the top season. Explanations ask users to check actual fabric, lining, thickness, layering, climate and intended use. No material or insulation property is asserted from a photo.
- Existing seasonal values remain unchanged. New combinations use the same nullable string field, e.g. `spring+autumn`; all four seasons use the existing `all_seasons`. No schema migration or bulk rewrite is required. The contract accepts the 15 non-empty subsets of the four seasons, with All Seasons as the canonical full set.
- Review controls offer single seasons, pairs, triples, All Seasons and Unknown. The original category, color and other review controls are unchanged.
- Added an explicit **Confirm Seasons** control in the item passport. Only this structured, user-initiated request confirms or corrects an existing season. A timestamp check plus a transactional compare rejects stale edits. Foreign or deleted items cannot be edited. Clearing a season removes its provenance rather than claiming an unknown value is confirmed.
- An AI metadata-update tool cannot replace a confirmed season. The user can still change it through the passport review control. No wardrobe answer or garment classification is hardcoded.
- SQL filters, gallery views, current-turn gallery verification and insights now use season-set membership. All Seasons items match all four seasons. Unknown items are not seasonal matches. The unfiltered toolbar option is now **Any Season**, distinct from **All Seasons**.
- Labels display combinations such as **Spring + Autumn** and retain **All Seasons** in item details, reviews and insights. Aya is instructed to use saved season metadata and exact seasonal tools rather than guessing thermal properties.

## Validation actually performed

- Backend: **106 passed, 1 skipped**, covering existing API/agent/insights/persistence and local-runtime contracts plus 18 new season tests. The optional pytest-asyncio configuration warning remains.
- Tests cover year-round jeans/shirts/shoes/bags/accessories; summer and winter cues; transitional combinations; close-score abstention; newly uploaded multi-season items; manual corrections; stale-write rejection; cross-user isolation; AI overwrite protection; filtering/insights; and reopening the application with saved selections intact. Synthetic embedding tests establish decision rules, not measured CLIP accuracy.
- Frontend: **72 passed**, including season labels/matching, uncertain proposals, manual choices, scanner review, gallery grouping, passport and English customer-copy guards. TypeScript and production build pass; the existing large 3D bundle warning remains.
- Chrome inspected the actual saved jeans and its original Unknown season read-only.
- A separate real BO1 API on port 8762 used a new database and an isolated copy of that real garment photo. Browser requests were forwarded to this real validation API; no success response was mocked. The user's existing API remained on port 8761.
- Actual CLIP analysis of the jeans produced close scores: Spring 0.26739, Summer 0.26476, All Seasons 0.25804. It returned `predicted:null`, `ambiguous:true`, and a suitability-review explanation. This is the correct abstention for insufficient evidence, not proof of a particular season.
- In Chrome, explicitly selecting All Seasons in the isolated item survived reload and matched Spring, Summer, Autumn, Winter and the All Seasons filter.
- A real Aya/Groq request correctly listed the isolated item with its saved **All Seasons** label.
- Explicitly correcting the isolated item to Spring + Autumn survived reload and matched only the compatible seasonal filters. Clearing it remained Unknown after reload. No JavaScript page errors occurred.

Photo-only thermal suitability remains uncertain. No evaluation dataset or seasonal accuracy percentage is claimed. Local climate, construction and intended use must be reviewed by the user. Existing items are deliberately not reclassified; use their passport's season review control when an explicit correction is desired.

Evidence: ignored `.cache/bo1-seasons/` contains the real-photo analysis, Chrome report/screenshots and saved-data fingerprints. Tests used separate stores, never personal wardrobe fixtures. BO4, BO6 and 3D algorithms/files were not changed. No commit or push was performed.
