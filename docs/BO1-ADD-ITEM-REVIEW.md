# BO1 Add an Item: explicit review steps

## Cause

The scanner required two distinct actions: resolving uncertain values, then ticking the per-item review checkbox. Its progress indicator counted unknown optional attributes, while Confirm All Suggestions only handled uncertain proposals. Neither the progress display nor the disabled Add button clearly identified the remaining step. Sunglasses were also excluded from seasonal applicability.

## Behavior

- Category is marked **Required**. All other attributes are marked Optional or Not applicable.
- Each retained uncertain suggestion must be confirmed or corrected. Optional suggestions can instead be left Unknown. Unknown values never prevent adding an otherwise reviewed item.
- High-confidence suggestions can also be individually confirmed.
- Confirm All Suggestions explicitly confirms the named, present suggestions in the current item, including high-confidence suggestions. It does not fill, confirm or invent Unknown values; manually corrected values remain unchanged.
- Progress now counts provided values instead of treating missing optional details as outstanding requirements.
- A per-item **Next step** and footer **Why Add is disabled** identify missing Category, outstanding values by name, expired/failed analysis, or the final checkbox. In multi-item uploads this explanation follows the active item; any already-selected valid item can still be submitted.
- Bulk confirmation does not select an item or save anything. The final review checkbox and Add Reviewed Items click remain mandatory. Double-submission and expired-analysis checks remain intact.

For sunglasses, All Seasons is a category-use hint only when CLIP identifies sunglasses without abstention/ambiguity, a top score of at least 0.25 and a category margin of at least 0.05. These are conservative operational thresholds, not calibrated accuracy probabilities. The hint states that sunglasses may be used for sun protection in any season and asks for confirmation. It does not infer UV protection, construction or climate suitability from the photo. It carries `method:category_use_hint`, no invented CLIP season score, and `ambiguous:true`. Less-certain identification keeps the season Unknown. Other clothing retains the prior reviewed CLIP season policy.

## Actual verification

- Backend regression tests: **87 passed**. Tests include reliable sunglasses hinting, uncertain sunglasses abstention, seasonal metadata persistence, API ownership and local CLIP runtime contracts.
- Frontend regression tests: **51 passed**, covering optional Unknown fields, individual/manual corrections, real-value-only bulk confirmation, the final-checkbox gate, disabled reasons, expiry and existing scanner behavior.
- TypeScript and frontend production build passed. The existing large 3D chunk warning remains; the optional pytest-asyncio configuration warning remains.
- Visible Chrome used the actual current sunglasses upload through a real BO1 API on port 8762 with a separate database. Browser requests were forwarded to that real isolated API; success was not mocked. No original wardrobe entry was added or changed.
- Actual category scores: sunglasses 0.31499; hair_clip 0.21178; shoes 0.20794. These justified the reviewed category-use hint.
- Verified upload → analysis → individual Color confirmation → manual color correction → Confirm All Suggestions → final checkbox → Add → reload → Item Passport.
- Before the final checkbox/Add click, the save-request count remained zero. Add issued exactly one request.
- Reloaded metadata showed `category:sunglasses`, `color:black`, `season:all_seasons`, with confirmed provenance. Unknown Style and Pattern stayed null without invented provenance.
- Chrome reported no JavaScript page errors.

Evidence is in ignored `.cache/bo1-review/`, including screenshots, real API responses, test output and original-data fingerprints. The current upload photo was preserved locally. Restarting BO1 expires in-memory draft sessions by design; an old open review may need fresh analysis, while no saved wardrobe data is changed.

BO4/BO6, V9, generated GLBs and unrelated business logic were not modified. No commit or push was performed.
