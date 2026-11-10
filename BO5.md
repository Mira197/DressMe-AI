# Visual Fashion Discovery

> Integrated branch note: BO5 runs in `.venv-bo5` as `backend.app.bo5_main:app` on port 8765. The frontend proxy sends `/api/discovery` there. Saved BO5 outfits are isolated in Discover and do not appear in BO1 wardrobe. Use the integrated setup in `README.md`; the standalone commands and historical validation below describe the original BO5 branch.

Discover Looks now queries a local product catalogue using FashionCLIP image/text embeddings and cosine vector search in persistent local Qdrant. No remote Qdrant credential or PostgreSQL configuration is needed for these routes. The existing PostgreSQL health route loads its connection only when called.

## Run

From the project root, with Python 3.11/3.12:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-bo5.txt
.\.venv\Scripts\python.exe -m scripts.prepare_fashionclip
.\.venv\Scripts\python.exe -m scripts.prepare_outfit_detector
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 8443
```

Open http://127.0.0.1:8443/discover. Vite forwards `/api` to port 8000. These are local development endpoints without authentication; keep the servers bound to localhost.

Choose 200, 1,000 or 5,000 dataset products (default 5,000), then import, or add a named garment with a category and a photo. The initial import loads FashionCLIP and retrieves a sample of `ashraq/fashion-product-images-small` through the public Hugging Face dataset rows API. Progress is shown while downloading and indexing; completion is confirmed in the interface. The preparation script caches the pinned model in `models/fashionclip`; otherwise the encoder uses Hugging Face's regular model downloader. Photos and vector storage remain local under `data/processed/discovery_images` and `qdrant_storage/bo5`. Import IDs are deterministic, so importing the same sample again skips already indexed records without removing uploaded garments. Temporary download errors are retried up to five times, and restarting an import resumes by skipping stored source IDs. The selected size is the number of dataset products to process, not an additional count. The sample is the first eligible products, not a balanced benchmark.

Search by image, English text, or both. A mixed query is a normalized weighted sum in the same FashionCLIP space. Category filtering happens in Qdrant before top-k. Scores are cosine similarities, not probabilities. The catalogue is independent of the demo wardrobe in My Wardrobe; only imported or uploaded products appear in discovery results.

Uploading an inspiration image now starts local multi-garment analysis. Grounding DINO locates visible garments, including layered outerwear and inner tops. FashionCLIP proposes a color for each crop. A dark-neutral pixel check resolves some black/navy ambiguity. Bounding boxes and garment crops are shown with editable type/color selectors. A suggested Men/Women/Unisex catalogue target describes the outfit style, not the person's identity; it is editable and uncertain suggestions are marked. Select the pieces and click Search all selected pieces (or the main Search button) to retrieve separate type/color/target-filtered result groups. Nothing is fabricated when a piece is outside the image or no catalogue product matches. Manual cropping and ordinary text search remain available. Automatic detections and color suggestions can be wrong; the thresholds are baseline settings, not calibrated accuracy claims. Outfit compatibility scoring remains outside this version.

## API

Text constraints tolerate one unambiguous spelling edit (insertion, deletion, substitution or adjacent transposition) in known type/color terms: `noir choes` resolves to black shoes and `slippes black` to black slippers. Valid known terms are preserved, and ambiguous corrections are not guessed. The response exposes `applied_filters`, displayed above results so users can check the interpreted type and color.

The same constraints apply across Tops, Bottoms, Dresses, Outerwear, Shoes and Accessories. Supported types include shirts/t-shirts, sweaters/cardigans/hoodies, jeans/jeggings/leggings/shorts, dresses/skirts, jackets/blazers/coats/waistcoats, sneakers/boots/heels/flats, bags/backpacks/wallets/belts/watches and jewelry subtypes. Explicit broad requests such as `black tops` match their entire category. Specific requests such as `blue sneakers` exclude other shoe types. Colors include common clothing colors and metallic/accessory colors, with French aliases. Product metadata is authoritative; older records can be enriched without recomputing embeddings by running `python -m scripts.enrich_discovery_metadata` with the API stopped. Unknown terms remain semantic ranking terms, so metadata filtering is limited to the supported vocabulary and the accuracy of catalogue labels.

Gender terms also filter all six categories using the product's catalogue `gender` label. `men/man/homme` selects Men; `women/woman/femme` selects Women. Unisex, Boys and Girls remain separate labels and are excluded from an explicit adult Men/Women query. With no gender term, all labels remain eligible. Legacy products without metadata can use exact gender words in their titles; otherwise they are excluded from a gender-specific query. No gender is inferred from a photograph. New imports preserve the source gender, and the garment upload form accepts an optional catalogue gender label. The active label is shown above results and on product cards.

- `GET /api/discovery/status`: catalogue count, categories, sources and import progress.
- `POST /api/discovery/import-ashraq`: multipart `limit` (16–5000), background import.
- `POST /api/discovery/products`: multipart `image,title,category,color`.
- `POST /api/discovery/analyze-outfit`: multipart `image`; returns garment boxes, types, color proposals and crop previews. It does not infer a catalogue gender label. The interface defaults to Any catalogue label; the user can explicitly choose Men, Women or Unisex (or Boys/Girls) to filter the catalogue metadata. The chosen target remains unchanged when image analysis completes.
- `POST /api/discovery/search-outfit`: multipart `image,parts,gender`; `parts` is a JSON list of 1–12 objects with `kind,color,box` (normalized left/top/right/bottom). Optional `limit` restricts each result group. The submitted corrected values determine filters.
- `POST /api/discovery/search`: multipart `text,image,category,image_weight`, optional normalized crop bounds `left,top,right,bottom`. Explicit supported product types and colors filter the candidates before applying an optional positive `limit`; all matching candidates remain sorted by similarity. The interface leaves `limit` unset. For example, `black shoes` keeps black shoes and excludes slippers, flip-flops, sandals, other colors and shoe accessories. `black slippers` searches slippers/flip-flops instead. Common English and French terms are supported through explicit aliases. New imports preserve `articleType`; existing records infer types from titles. Uploaded garments need a descriptive name and accurate color/category for these metadata constraints. Image-only queries use category filtering and similarity ranking; this version does not infer strict type/color constraints from images. No arbitrary similarity threshold is used, and unknown styles/types remain semantic ranking terms.

Image requests accept up to 10 MB and 20 megapixels. Product images are re-encoded as JPEG under generated IDs. Search uploads are not saved. Model loading and image processing are local. The model download and dataset import need Internet.

## Validate

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_discovery.py
cd frontend
npm run build
```

Tests use a deterministic encoder to verify API validation, real local Qdrant cosine ranking, category filtering, multimodal forwarding and import idempotence. They do not measure FashionCLIP retrieval quality. For a real benchmark, annotate multiple relevant products per unseen image/text query, split validation/test by product identity, and report Recall@5/10, nDCG@10 and warm p50/p95 latency. Test French separately. The small Ashraq images limit texture and pattern detail; product similarity does not establish outfit compatibility.

Model reference: https://huggingface.co/patrickjohncyh/fashion-clip

Dataset reference: https://huggingface.co/datasets/ashraq/fashion-product-images-small

Detector reference: https://huggingface.co/IDEA-Research/grounding-dino-tiny

Detector download: about 657 MB, cached locally with the pinned revision and verified weight checksum. No user image is sent to Hugging Face or any external inference API. Up to four derived analysis responses (including crop previews) are held temporarily in RAM to coalesce duplicate uploads; original images are not retained by that cache or saved to disk.

## Verification on the prepared local installation

- Expanded on 2026-10-16 to 5,000 real dataset products plus one user-uploaded garment: 5,001 searchable products. Category totals: Tops 1,847; Bottoms 357; Dresses 64; Outerwear 24; Shoes 1,225; Accessories 1,484. All products have local images and FashionCLIP vectors. The following 200-product observations are historical baseline checks, not current catalogue totals.
- 80 automated tests passed, including strict type/color/gender matching across all six categories, explicit outfit catalogue targets with no inferred gender, layered-outfit grouping, crop validation, shirt/tee refinement, blue/grey and black/navy disambiguation, duplicate-analysis caching, persistence across worker threads and reopening the store.
- Frontend production build and TypeScript check passed.
- Live FashionCLIP checks passed for text, image, mixed queries, category filtering and a long description truncated to the model's token limit.
- Real catalogue checks also passed for white shirts, blue jeans, blue dresses, charcoal blazers, silver watches and black shoes. All 200 imported products were enriched with their original dataset article type.
- All 200 imported products also retain the source gender label. `black tops men` returns 10 Men-labelled products; `black tops women` returns 3 Women-labelled products. Men/Women checks passed in all six categories, including empty results where no product is available for the requested label.
- Real automatic analysis on the outfit visible in the user's reference screenshot found a black jacket, white t-shirt and blue jeans, with a Men catalogue suggestion. The strict search returned zero matching jackets (none in the sample), one white t-shirt and one blue jean. A separate real blue-sneaker catalogue image was detected as blue sneakers. These are integration checks on example images, not a general detection benchmark. Browser UI automation was unavailable during this change; frontend validation used TypeScript and the production build, while live HTTP checks exercised the full image pipeline.
- Querying a saved catalogue image retrieved its source product at rank 1 (cosine 0.996). This is a wiring check, not an independent accuracy benchmark.

## Recreate and save an outfit

Upload an inspiration image, confirm the detected garments/colors and catalogue target, then search all selected pieces. Use **Choose for outfit** on one product per result group. Each selection appears in the **Recreate your outfit** board; selecting another product in the same group replaces it. Selecting the chosen product again removes it. Enter an outfit name and use **Save complete outfit** once every included piece has a product. Empty result groups require adjusting the filters or excluding that detected piece and searching again. Changing the image or filters and rerunning a search clears the unsaved selections, while saved outfits remain available.

Saved outfits retain each piece's label and product snapshot (ID, title, category, colour, catalogue gender and image path), plus a name and creation time. They use the existing `dressme-outfits` browser localStorage alongside legacy stylist looks; the original uploaded photo and image crops are not stored there. They persist across reloads in the same browser/origin, appear in **Saved recreated outfits** on Discover, and in **My Wardrobe → Outfits** with a full multi-product detail view. Discover also allows deleting a saved recreation. This is local browser persistence, without account synchronization. Saving groups the catalogue products; it does not add them to owned wardrobe garments or synthesize a try-on image. Storage failures preserve the current selection and show an error so the user can retry.

Validation: TypeScript and production build passed. `scripts/check_outfit_recreation.cjs` uses Playwright with an isolated Edge context and the live local API. It verifies a three-piece real catalogue outfit, explicit Men metadata, incomplete/blank-name save prevention, replacement, storage-failure recovery, duplicate-click prevention, persistence after reload, full wardrobe detail, filter invalidation, mobile horizontal sizing and deletion. Screenshots are written to the workspace outputs directory. Supply Playwright through `DRESSME_PLAYWRIGHT` or install it in the development environment. Test reference: `work/outfit-reference.jpg` in the workspace.

## Garment detection refinements (2026-10-16)

Overlapping shirt/tee labels retain the stronger detector result rather than preferring tees. Each detected shirt/tee crop is compared against averaged FashionCLIP descriptions of button-front collared shirts and round/V-neck tees. A cosine margin of at least 0.015 is required to change the initial label; smaller margins preserve it and show a confirmation hint. This threshold is a development heuristic, not a calibrated probability.

Close blue/grey scores (gap below 0.06) additionally use chromatic versus neutral pixels from the central fabric region, avoiding part of the surrounding background. Existing black/navy safeguards remain. The selected color margin is computed against all other colors, including when pixel evidence changes the selection; low or negative margins show a confirmation hint. Types and colors remain editable.

Live checks on available user-provided photo regions returned beige shirt + blue jeans, and black jacket + white tee + blue jeans. On the visible jeans crop, the original color prototype selected grey and the refinement selected blue. No gender inference is performed. These are development examples, not a held-out benchmark. A small 18-product jeans color diagnostic retained 9 exact catalogue-label matches before and after; silver/navy confusions remain. The 32 catalogue top checks preserve/refine an initially correct catalogue type, so they do not measure detector accuracy. Reproduce with scripts/check_detection_refinement.py and scripts/check_outfit_references.py when the original references are available. Reports are written to the workspace outputs directory.

## Watch image support (2026-10-21)

The detector and image-piece search now include Watch in Accessories, alongside existing clothing, bags and hats. Text constraints also recognize wristwatch/wristwatches. Watch crops use the same FashionCLIP color proposals and strict product-type filtering as clothing. The visible watch region from the reported screenshot was detected as Watch / blue and returned 20 blue catalogue watches. Existing jacket/tee/jeans detection was rechecked; the shirt reference also exposes a wristwatch, now included in its detections.

If automatic detection misses an item, **Add a piece manually** creates a full-image region with editable type and color. It initially selects Watch and Any color; the user may select another supported type. For a multi-object photo, the existing crop controls help isolate one item. Empty-analysis instructions explain this recovery path. It remains a normal image-based search and does not invent a model detection. Validated with 67 API/unit checks, TypeScript/build, and the live isolated-browser check in scripts/check_watch_ui.cjs (including a simulated empty detection response to exercise manual recovery). scripts/check_watch_reference.py validates detection and retrieval on the watch region; outputs/watch-search-check.json stores its results.
## Explicit required color

The Required color dropdown applies to text, cropped-image and automatic multi-piece searches. Choosing White / Blanc overrides both detected image colors and color words in the query; it is enforced against catalogue color metadata before any result limit. All searched pieces use that color until the user clears it. Per-piece controls show the override and stay disabled while it is active. Changing it clears stale results and unsaved product selections. No matching product produces an empty group, without falling back to other colors. With no override, text and detected/per-piece colors retain their previous behavior. White includes the catalogue label Off White. For watches, catalogue baseColour may describe the dial rather than the strap, so the displayed photograph and title remain useful.

API: optional `required_color` on both `/search` and `/search-outfit`, validated as a canonical supported color. Applied text filters and outfit group colors report the effective override. Regression tests cover white queries in French, contradictory black text/image with White required, exclusion of the reported black Fossil watch, metadata authority over a misleading title, empty-result behavior and invalid colors. The isolated live UI watch check also verifies color changes clear stale results, White is sent and enforced on image/text searches, and the manual fallback remains usable.
## Watch versus garment type verification

Detected crops initially labelled as clothing are also compared against two averaged FashionCLIP text prototypes per supported product kind. The label changes to Watch only if it is the strongest candidate, its cosine score is at least 0.25 and its margin over every other supported kind is at least 0.04. These are conservative development heuristics, not calibrated confidence probabilities. No extra person attributes are inferred. The type comparison uses the existing crop embedding and cached text prototypes. Color classification uses the corrected product type.

The watch reference check now intentionally forces the initial detector label to Jacket and verifies that the real crop embedding corrects it to Watch; normal image search still returns 20 blue watches. Jacket/white tee/blue jeans and beige shirt/blue jeans references were rechecked. The UI also validates server type keys and presents Choose type for unknown values instead of allowing the select element to display its first option, Jacket. Searching requires an explicit supported type for every included piece. The live watch UI regression covers this unknown-type case as well as detection, manual fallback and required white filtering. Unit/API checks: 70 passed; TypeScript and production build passed.
## Single footwear piece and primary/secondary colors

Nearby footwear detections are grouped into one outfit piece when their kinds agree (or one is generic Shoes), their sizes and positions are compatible, and their normalized crop embeddings have cosine similarity at least 0.85. A whole-pair detection also suppresses contained single-shoe duplicates with matching visual evidence. These are conservative heuristics for likely pairs; visually different or distant shoes remain separate. When automatic grouping is inconclusive, exactly two selected footwear pieces can be combined with **Group selected shoes as one pair**. The union region is searched as one piece, requiring one product choice and one saved outfit slot.

Footwear cards show **Primary color** and optional **Secondary color**. Secondary proposals require both a contrasting interior pixel population and a bicolor text/image score at least 0.015 above the single-color score. Ambiguous or monochrome cases keep no secondary color; users may edit it. Two labels from the same color family are avoided in automatic proposals. The API validates secondary_color, drops it when equal to the effective primary color, and preserves it in result groups and saved outfit piece snapshots. Only the primary color is a strict catalogue metadata filter. The second color contributes to text/image similarity ranking, because Ashraq records generally expose one baseColour; it is not a guarantee that every result has that accent color. Required color continues to override the primary color only.

Validation: 74 unit/API checks pass, including paired versus distinct shoes, whole-pair duplicate suppression, secondary-color evidence, request validation and primary-only metadata filtering. The live pairing diagnostic in scripts/check_sneaker_pair.py uses a clearly identified development fixture with two mirrored views of one real catalogue sneaker. Both the grouping helper with real FashionCLIP embeddings and the live detector return one footwear piece. Editing Blue + White yields 26 products on this local catalogue. This fixture did not confidently auto-detect a secondary color; White was selected manually for retrieval validation. scripts/check_sneaker_pair_ui.cjs verifies one card, both editable colors, distinct-color selection, real search, saved color metadata and manual grouping in an isolated browser. Production build and TypeScript checks pass.
## Re-detect stale or edited image pieces

The reported low-resolution watch-on-wrist crop was evaluated separately: the existing crop verification ranks Watch first and corrects a forced Jacket label to Watch (cosine margin about 0.111). This reproduces the specific object evidence; it does not establish the cause of the old UI screenshot.

**Re-detect image** is available after every completed or failed analysis. It clears current pieces, search groups and unsaved product choices, posts `refresh=true` to `/analyze-outfit`, bypasses the in-memory response cache and replaces it with a fresh analysis. Saved outfits remain intact. Normal uploads still use cache coalescing. API/unit regression checks cover refresh forwarding, cache bypass and subsequent cache replacement (75 tests pass). The live watch UI check also changes the reported wristwatch Type to Jacket deliberately, then verifies that Re-detect image restores Watch. scripts/check_wrist_watch_crop.py records crop classification evidence in outputs/wrist-watch-check.json.
After type refinement, overlapping detections are suppressed again using their corrected kinds. This prevents an original Jacket box and Watch box for the same wristwatch from becoming two Watch cards. A dedicated crop-refinement regression and the live wristwatch UI assertion verify that one card remains. Current unit/API checks: 76 passed.

## Regression on the original staggered white sneakers

The actual open in-app browser tab was inspected and was still rendering an older interface (no Watch option, no Secondary color, no Re-detect image). It was refreshed, and the existing original photo was reselected from Downloads/tenu..png. A second issue remained in the current detector: the front/side shoe crops had embedding cosine similarity 0.733, below the original pairing threshold 0.85, even though both independently detected White with margins about 0.048 and 0.053.

Pair grouping now retains the 0.85 default but allows 0.72 only when both crops clearly agree on the same primary color (each margin at least 0.025), together with the existing kind, position, size and distance checks. A shared member color is retained for the union crop to avoid the floor/jeans changing the pair color. Conflicting or uncertain color evidence does not relax the threshold. The source photo now returns one White Sneakers group with grouped_count=2 and four outfit pieces overall. scripts/check_user_outfit_pair.py checks this actual source photo through the live endpoint. Regression tests: 77 pass; TypeScript and build pass. The actual user tab was verified to display one pair and both color controls; outputs/actual-user-single-pair.jpg records that tab. The catalogue connection warning also clears automatically when status polling succeeds again after a temporary API restart.
## Persistent catalogue color corrections

Use **Browse and correct product colors** to browse all 5,001 local products, page by page, or find one by title. Title matching ignores case and redundant whitespace. Every catalogue card and text/image result offers **Edit product colors**. Choose a canonical primary color and optional distinct secondary color, then **Save product colors**. Multicolor is available for patterned products; it is a manually selected catalogue label, not a new automatic detector class. Corrections update the local product payload, keep the photo/vector unchanged, preserve the first original primary/secondary labels, and are stored persistently in local Qdrant. Manual corrections survive source reimport/upsert; standard resumed imports also skip already indexed source IDs. **Restore original colors** reverses a correction. No remote Hugging Face dataset is modified.

The reported Highlander Men Blue & Beige Check Shirt (source_id 51857, local ID 0cb2302a-b18a-53d2-b687-550cf5741dfa) has been corrected to Multicolor, with original Beige retained. It is excluded from beige-shirt retrieval and included in multicolor-shirt retrieval. The original source title still includes its original descriptive wording. All other products are editable; their labels were not silently replaced with model guesses. Existing saved outfits retain historical snapshots; current selections and newly saved outfits use corrected metadata. Product primary color remains the strict search filter, while the stored secondary color is shown as an accent. Result editors remove a corrected product from the displayed results and current selection when its new primary color no longer matches that group's active filter.

API: GET /api/discovery/products?query=&category=&offset=0&limit=24 (limit 1–100); PATCH /api/discovery/products/{uuid}/colors with JSON color/secondary_color; POST /api/discovery/products/{uuid}/colors/reset. Unknown IDs return 404, unsupported or duplicate colors return 422. Payload-only updates do not require re-embedding the image. Unit/API checks: 80 pass, including persistence across store restart, correction preservation on reimport, source restoration, vector stability, filtering, validation and pagination. TypeScript and build pass. The actual user browser was used to find and save the reported shirt; outputs/catalogue-color-corrected.jpg records the result.

## Catalogue-wide color audit (2026-10-22)

The catalogue editor includes **Audit and correct all catalogue colors**, progress counts, and **Only products needing color review**. POST /api/discovery/color-audit starts an exclusive background job; GET returns its progress, or the persisted summary after restart. Imports and audits cannot run together. A previously interrupted job is reported explicitly and can be restarted. The job snapshots all product payloads before changes and writes status.json and a detailed report.json under data/processed/color-audit/.

Every local image is checked using an interior pixel palette and color text prototypes compared against its existing FashionCLIP image vector. Automatic changes require a dominant pixel fraction of at least 0.62, agreement with the leading FashionCLIP color and a cosine margin of at least 0.02. Patterned products may be marked multicolor when several substantial pixel populations agree with the model. A special watch rule uses a dominant black case/strap (at least 0.60), rather than assuming that the original dial label describes the entire product; silver or white dial details can become a secondary color. Current labels agreeing with dominant pixels are counted as consistent. Thresholds are development heuristics, not calibrated confidence probabilities or a held-out accuracy benchmark. Low-resolution photos, studio backgrounds, patterns, lighting and model disagreement remain limitations. Ambiguous products keep their existing label and receive a review flag plus an editable suggestion.

Automatic changes preserve the first original labels and never change photos or vectors. Existing manual corrections and restored originals are locked against later audits, including when a user edits a product while a job is running. Reimport preserves audit metadata and locks. The reported Maxima Attivo Men Steel-Toned Dial Watch 15933LMGB (source_id 44979) is Black with Silver as its secondary color; original Silver remains available for restoration. Source titles retain their original wording. Existing displayed search responses and saved outfit snapshots are historical; rerun the search to use current catalogue colors.

Validation: 85 unit/API tests pass, including watch body versus dial, model/pixel disagreement, empty catalogues, manual/restored choice protection, reimport preservation, review filtering, exclusive jobs and interrupted-status recovery. TypeScript and production build pass. The full audit report records the actual processed count and outcomes; consistent labels have not all been independently checked by a human.

Completed local run: 5,001/5,001 processed in 132 seconds, 184 automatic corrections, 948 consistent labels, 2 protected manual choices, 3,867 review flags, no product processing errors. A 24-product correction sample was inspected visually. Live retrieval includes the reported watch in black-watch searches and excludes it from silver-watch searches. The actual browser confirmed the review-only count and the watch's Black/Silver display. Workspace outputs contain catalogue-color-audit.json, catalogue-color-audit-summary.json, catalogue-color-audit-sample.jpg and watch-color-corrected.jpg. Review flags are pending verification, not claims that all those source labels are wrong.

## Additional casual jackets (2026-10-22)

Added 36 genuine Men-labelled jacket photos from Ashraq beyond the original 5,000-product slice: Beige 3, Black 3, Blue 4, Brown 3, Charcoal 1, Grey 4, Khaki 3, Navy Blue 3, Olive 2, Orange 1, Red 3, White 4, Yellow 2. These are different real catalogue designs, including collared and hooded jackets, rather than recolored copies of the uploaded outfit. A visual review excluded sleeveless vests, a tailored blazer and an ambiguous multicolor example. The existing 5,001 records and their color corrections were retained; the total is now 5,037 products.

Reproduce with `python -m scripts.expand_jacket_catalogue prepare` while the API is running, then stop the API before `python -m scripts.expand_jacket_catalogue index` because local Qdrant permits one process to own its directory. Restart the API afterwards. Preparation uses a small mirrored styles.csv only to locate candidates, then checks the exact source ID and uses the original Hugging Face row's image and annotations. The hosted filter index and a large direct Parquet download were unavailable during this run. Source IDs and deterministic UUIDs prevent duplicates; indexing skips existing IDs and preserves old corrections. Prepared photos/metadata remain in data/processed/jacket-expansion. Each new image is indexed with the existing FashionCLIP encoder into the same collection. Outputs added-jackets-report.json and added-jackets-preview.jpg record the imported products and inspected images. The earlier color audit describes its original 5,001-product snapshot; these 36 new jackets are not included in those historical totals.

Live checks after restart: all 13 colors return their newly added jacket records using strict Men/type/color constraints. An image query for a new black jacket retrieves its own source_id 13835 first (a wiring check, not an independent similarity benchmark). The catalogue contains 60 outerwear products in total, including existing blazers/waistcoats. added-jackets-verification.json records per-color retrieval counts and the image check. Source metadata colors remain source labels on these new items; visual review is not a calibrated color accuracy assessment.

## BO5 Fashion v2 model and real-photo expansion (2026-10-27)

The local pipeline now exposes 45 supported clothing/footwear/accessory labels and 23 color proposals through GET /api/discovery/capabilities and every analysis response. The interface consumes the response vocabulary so new types do not silently fall back to an unrelated select option. Detection splits its vocabulary into short category prompts instead of exceeding the detector's text context. Multiple prompts may propose different labels for identical boxes; regions with IoU at least 0.85 are fused before class suppression. A trained type vote is used only when it matches a label the localizer proposed for the same region, with cosine at least 0.65 and class margin at least 0.015. Otherwise the strongest localizer proposal remains. Distinct inner/outer garment regions remain separate. The existing watch correction, shirt/tee comparison, paired shoes and manual edits remain. A central dark-neutral fabric check additionally reduces black/navy confusion without treating saturated navy as black. None of the heuristic margins is a calibrated confidence probability.

`python -m scripts.train_bo5_type_head` actually trains a cosine-centroid product-type classifier over frozen FashionCLIP catalogue vectors. It saves models/bo5/catalogue-type-head.npz, training-report.json and split-manifest.json. Exact normalized-photo duplicates stay in one hash-derived 70/15/15 split. Only training vectors fit the centroids; classes need five training examples. The current fitted head supports 35 classes. Its independent test partition contains 692 product images: top-1 classification accuracy 0.8757 and macro recall 0.8546. Validation top-1 is 0.9073 on 669 supported examples. These are metadata-based product classification metrics, not garment-box detection accuracy, color accuracy or real-world outfit accuracy. The Grounding DINO and FashionCLIP backbone weights remain pretrained. Fine-tuning localization requires representative human-verified box/mask annotations; the source catalogue does not provide them. See models/bo5/MODEL_CARD.md.

Added 76 verified real product photos across all six categories, retaining source IDs, source dimensions and deterministic IDs; the catalogue now contains 5,113 records. The new source examples cover Men, Women and Unisex labels. 240 candidates were selected in balanced rounds over article type, target and color. The source temporarily returned HTTP 429, so this run finalized only 76 successfully downloaded and ID-verified photos via --cached-only; the skipped 164 were not invented or counted as imports. Pending downloads stop on rate limiting. The preparation script is resumable and the index step skips existing IDs. These are different product photos, not multiple photographed views of every SKU. Source photos remain low resolution. Two obvious type/annotation errors (source IDs 12348 and 2633) were corrected after visual inspection, preserving the source fields; source ID verification alone is not a label-accuracy guarantee. Existing user color corrections remain intact.

With the API stopped, reproduce preparation/indexing/training:

```powershell
python -m scripts.expand_bo5_catalogue prepare --limit 240
# When the source is rate limited, use verified cached photos:
python -m scripts.expand_bo5_catalogue prepare --limit 240 --cached-only
python -m scripts.expand_bo5_catalogue index
python -m scripts.train_bo5_type_head
```

Restart the API after indexing or retraining (local Qdrant has one owner and the classifier is cached in memory). Source/provenance and skips are in data/processed/bo5-real-expansion/manifest.json. Workspace outputs contain bo5-real-expansion-report.json, bo5-real-photos-preview.jpg and bo5-type-model-training.json. Unit/API regression count is 91; TypeScript and the production build pass. Live reference checks are recorded by scripts/check_bo5_model_v2.py, separately from the classification test partition.

The final category-prompt configuration passed live checks on the original Downloads/tenu..png outfit (one Black Jacket, White T-shirt, Blue Jeans and one paired White Sneakers region) and one newly imported Navy Backpack (one Backpack region, without duplicate clothing/shoe proposals). Those are development references, not an independent box-detection benchmark. The CPU checks took about 85 seconds for the first outfit and 66 seconds for the following backpack. The UI was verified to show four pieces, the expanded 45-type selectors and the 23-color controls. Broader prompt batching was rejected after it reintroduced a scarf/earring false positive on the outfit; the final code retains the verified short category prompts.

## Whole-watch component grouping (2026-10-28)

The reported brown-leather watch photo produced a whole Watch, a duplicate Watch dial,
a Bag on the upper strap and Trousers on the lower strap. Isolated strap crops looked
like leather wallets to the catalogue classifier. After classification, a verified
whole-watch region now owns its contained component proposals. At least 90% of each
component must lie inside the watch box. Non-watch components must also occupy no more
than 80% of the watch area. A watch is verified by detector score at least 0.5, a strong
existing watch refinement, or a learned Watch vote with cosine at least 0.45 and margin
at least 0.08. Larger enclosing clothes and objects beside the watch are preserved;
separate watches are not merged. These are spatial development heuristics, not a new
trained segmentation model or calibrated probability.

The largest verified watch is retained; contained dial/strap regions become one product
slot with component_count metadata. The UI labels it **One watch**. The detector profile
is bo5-fashion-v2.1 so old analysis-cache identities are invalidated. Color proposals
and manual color confirmation remain separate from this type/duplicate correction.

Validation: 94 unit/API tests pass, including the four-region watch case, two separate
watches, nearby bags, surrounding jacket/jeans, and an uncertain watch that must not
erase another product. TypeScript and the production build pass. Run
`python -m scripts.check_watch_components` for the user's available original brown and
blue watch photos; outputs/watch-components-regression.json records the live results.
The live run confirmed one Watch for each photo. The brown watch retains its full
original watch region and groups four original regions into one result. The blue
watch remains a single result without additional grouping. No source catalogue
products or model weights are changed by this correction.




### Brown leather watch color correction (2026-10-28)

Profile bo5-fashion-v2.2 checks both strap ends of upright watch crops for brown leather pixels, independently of the metallic case and dial. Only agreement on both ends overrides the whole-image color suggestion; horizontal layouts, metallic straps and single brown regions retain the model result. A predominantly dark dial is returned as secondary black. The original model color is preserved in model_color and the suggestion remains editable/uncertain. Watch cards now expose secondary color alongside footwear. This is a conservative pixel correction, not a newly trained color model or sports-watch classification.

Validation: 95 discovery tests passed; TypeScript and production build passed. The live original brown leather watch must return exactly one Watch with primary brown and secondary black; the separate silver/blue watch remains a single Watch.


### Outfit component consolidation (2026-10-28)

Profile bo5-fashion-v2.3 consolidates bag body/strap boxes when a smaller bag region is at least 92% contained in a larger bag-family region; separate bags remain. The larger region supplies color, avoiding a black close-up overriding the brown full bag. A contained long scarf-like side panel is absorbed only with learned outerwear score >= .65 and that same type among the parent's detector proposals. A low-confidence, same-color tiny glove inside outerwear is treated as a cuff. Low-confidence whole-outfit footwear proposals require independently localized outerwear, pants and shoes before suppression. Inner tops and necklaces remain separate. These are contextual post-processing guards, not retrained backbone weights.

Validation: 98 discovery tests passed, including separate-bag, uncertain-scarf, confident-glove and isolated-shoe preservation. Live regression: scripts/check_brown_outfit.py on the original Downloads/téléchargement (6).jpg expects six items: brown jacket, one brown handbag, necklace, tank top, jeans and one sneakers pair.


### Per-piece colors and style/fit (2026-10-28)

Profile bo5-fashion-v2.4 exposes primary and secondary colors on all 45 supported item types. Secondary-color inference now runs on every type using both pixel evidence and a better two-color CLIP score; no second color is invented when evidence is absent. The brown-watch strap correction still supplies its black dial accent. A close white/cream comparison uses interior neutral-light pixels to recognize shaded white sneakers while preserving warm cream material.

New ai/vision/outfit_styles.py supplies type-specific editable style options for all 45 types (baggy/straight/slim/skinny/bootcut/flared pants, fit for tops/outerwear, designs for shoes/accessories). FashionCLIP suggests a style from short prompts; a margin below .015 is marked uncertain and remains editable. These are zero-shot suggestions, not a newly trained style model or a measured accuracy guarantee. The selected style and secondary color propagate to search, result headings and saved outfit labels. Primary color/type remain hard catalogue filters; style and secondary color guide similarity ranking, since the catalogue does not have reliable style annotations. Invalid type/style combinations are rejected before inference.

Validation: 102 discovery tests, TypeScript and production build. The reference brown outfit regression checks six whole pieces, one brown bag/jacket, white sneakers and a baggy jeans suggestion (ambiguous cut flagged for confirmation).


### Result display batches (2026-10-28)

Discovery search and each individual outfit-result group initially render up to eight matching products. Shared ResultPager offers eight more (or the remaining count) and show-all controls with a visible/total counter. Outfit groups have independent display counts; starting a new search resets batches. Buttons disappear once all matches are visible. Filtering and similarity order are retained, and choosing an outfit product is still an explicit per-piece action. This displays all existing matching results; it does not import additional dataset records.

Validation: TypeScript and production build passed; browser verifies 8 -> 16 -> all results.


### Robustness and human review (2026-10-28)

Profile bo5-fashion-v2.5 keeps Grounding DINO tiny (pinned a2bb814dd30d776dcf7e30523b00659f4f141c71), FashionCLIP (pinned 7e3ba62ce16b379a1ab479346b66f192e76f51b7) and the existing 35-class learned catalogue centroid head. Backbone weights were not retrained or replaced. Official model cards: https://huggingface.co/IDEA-Research/grounding-dino-tiny and https://huggingface.co/patrickjohncyh/fashion-clip .

The new outfit_review policy flags low detector scores (<.4 without independent strong agreement) and strong cross-category model disagreements. A weak/conflicting proposal is shown for review but not selected by default; no arbitrary type is substituted. Color/fit ambiguities have per-piece reasons. Low resolution, extreme darkness and near-uniform images produce quality notices, not forced rejections. These are heuristic review rules, not calibrated probabilities. Up to 32 distinct proposals are now retained before contextual refinement; final output remains capped at 12, reducing premature loss of true pieces behind false positives.

Explicit Save these corrections for this image stores validated types/colors/styles/bounds locally under data/processed/outfit-feedback, keyed by normalized image pixels and dimensions. No original image, preview or embedding is persisted in feedback. Identical content can reuse user annotations before stale model caches; a different image cannot inherit them. Reset stores a tombstone retaining previous annotations and restores model inference. Malformed feedback is ignored safely. This is correction memory, not training, and does not imply generalization to new photos. The UI explains this scope and provides reset.

Validation: 108 discovery tests passed, including corrupted-feedback fallback, exact-image isolation, save/reset persistence, crop/style validation, review-policy agreement/disagreement, quality notices, and candidate-budget preservation. TypeScript and production build passed. scripts/evaluate_bo5_references.py evaluates five known photos and writes outputs/bo5-robustness-evaluation.json in the workspace; its results are reference regressions, not a held-out detection/color accuracy score. A broader representative human-annotated box/color/style validation set remains necessary before detector fine-tuning or deployment accuracy claims.

Actual v2.5 result: all 5/5 known references passed (brown outfit, black jacket outfit, brown watch, blue watch, backpack). Browser save -> re-detect reuse -> reset was exercised on the watch; no active correction from that test remains. UI proof: workspace outputs/bo5-review-interface.jpg; evaluation report: workspace outputs/bo5-robustness-evaluation.json.


### Strict jeans/pant cut filtering (2026-10-28)

Previously, style only influenced ranking, so baggy queries could still return skinny/straight jeans. ai/vision/garment_fit.py now filters requested cuts for jeans/trousers/track pants/capris/leggings before the result limit. Explicit catalogue fit/style or title terms take precedence; otherwise existing stored FashionCLIP vectors are compared with the six fit prompts, and only a matching top label with margin >= .015 is retained. Ambiguous/missing matches are excluded with no fallback to different cuts. This threshold is heuristic, not a calibrated accuracy guarantee. It does not alter images or persistent catalogue labels.

Text queries with one unambiguous pant type/cut apply the same filter; outfit parts pass their selected cut explicitly. Product cards disclose matched cut and whether it comes from a label or visual estimate. Non-pant styles still guide ranking and the UI says so.

Validation: 111 discovery tests plus TypeScript/build. Live catalogue: blue jeans Women returns 25 products; blue baggy jeans Women returns 0, and blue baggy jeans across all labels also returns 0. The present catalogue therefore has no sufficiently supported blue baggy match; it must not substitute unrelated cuts. Evidence: workspace outputs/strict-baggy-search.json.


### Strict styles for every supported product type (2026-10-28)

The strict style filter now covers all 45 supported kinds through the same STYLE_GROUPS vocabulary as detection. Explicit catalogue/title labels are interpreted only within the requested kind's style options; conflicting labels remain excluded. Otherwise the existing FashionCLIP product vector must rank the requested style first with margin >= .015. No fallbacks or unrelated styles are inserted. Text searches recognize context-specific aliases (oversized jacket, platform sneakers, crossbody handbag, digital watch, midi dress); plain backpack does not accidentally activate a style merely because the same word names the type. Result cards explain catalogue label versus visual estimate. These remain model-based filters, not verified ground truth for every catalogue image.

A regression across all kinds exposed fuzzy correction changing tank top to tan top (and mini potentially to mint). Tokens belonging to known compound types, colors, gender labels and supported styles are now preserved before unambiguous typo correction.

Validation: 164 tests passed, including one full search-outfit style match and no-fallback case for each of the 45 types, contextual text queries, visual ambiguity exclusion and compound-token preservation. TypeScript and production build passed. Live examples across bag/jacket/sneaker/watch/jeans are recorded in workspace outputs/all-product-style-filters.json.


### Supervised training from real Fashionpedia outfits (2026-10-28)

See BO5_REAL_PHOTO_TRAINING.md for sources, access/licenses, reproducible commands and measured results. 1,813 real source photos yielded 1,978 human-box crops, split into 1,365 train / 358 validation / 255 test before task-specific support filtering. No synthetic or user photos were used in training. Four supervised heads were actually fitted on frozen pinned FashionCLIP embeddings; Grounding DINO/backbone/color weights were not fine-tuned.

The v2.6 pipeline adds an active coarse-type verifier (22 trained families, restricted to seven accepted output families). Held-out type accuracy: 62.0% vs 50.8% zero-shot baseline on the same 250 crops. Its selective gate accepts 93/250 test crops with 80/93 correct (86.02%); a contradictory family additionally needs independent catalogue-head support before surfacing a type review. Original detected types are never forcibly relabelled by this head. Positive agreement may support an otherwise weak crop.

Pants styles: 70.21% vs 40.43% baseline on 47 held-out crops; top-fit: 80% vs 40% on 45; dress/skirt length: 60.53% vs 63.16% on 38. All three remain inactive because precision/coverage gates were not met. Partial class vocabularies cannot override unsupported styles. The existing catalogue classifier and strict style filters remain. These are sampled crop-classification metrics, not detector mAP or full BO5 accuracy.

Artifacts: models/bo5/fashionpedia/{coarse_type,pants_style,top_fit,dress_length}.npz, registry.json, training-report.json, evaluation-predictions.json and checksums.json. Provenance, licenses, human boxes/attributes, photo/crop hashes and annotation checksums are retained under data/processed/fashionpedia/manifest.json. 173 tests pass; TypeScript and production build pass. Five known photo regressions pass after activation; the isolated-disagreement consensus rule is additionally checked on the original black jacket outfit.


### Belt versus handbag consensus correction (2026-10-29)

The v2.7 pipeline can refine bag-family proposals to belts only when the existing catalogue classifier and independent FashionCLIP text/image comparison strongly agree. Learned score >= .70 and margin >= .12, semantic top score >= .25 and margin >= .04 are required. A belt must also have crop aspect ratio >= .85 so a tall hanging handbag strap is not split off as a belt. Clothing and uncertain accessory predictions remain unchanged. Style and colors are computed after the corrected type; the profile bump invalidates stale detection caches.

Validation: 174 tests pass, including weak/conflicting votes and narrow strap exclusions. On the original Look Expensive.jpg photo, Piece 7 changes automatically from handbag/crossbody to belt/leather, brown; the original detector label remains in diagnostics. Live API evidence: workspace outputs/belt-outfit-after.json. These conservative thresholds do not guarantee every accessory is correctly classified.


### External shopping searches (2026-11-07)

Discover now offers explicit external search links for a typed description and for every detected piece, without requiring a local catalogue match. The editable query includes type, primary/secondary colors, style and the explicitly selected catalogue target. The required-color override replaces recognized English/French color words for a text query. Markets: International and France provide Google Shopping, Amazon and eBay links; Tunisia is the default market per user preference and provides localized Google searches, including site-restricted searches for Dabchy, ZEN and HA. Common detected clothing/accessory/color terms are suggested in French for Tunisia/France; the exact query remains visible and editable. No photo is uploaded to shops, no server scraping/API aggregation runs, and no live price/stock claims are made. Only a clicked link sends its displayed query; links use HTTPS, URLSearchParams, target=_blank and rel=noopener noreferrer. Vendor relevance, sizes and delivery are checked on the destination site.

Validation: TypeScript and production build pass. Query checks cover blank input, reserved-character escaping, all markets, duplicate colors, explicit target and required-color replacement. Browser checks verify the generated destinations and market switches.

Browser validation on Look Expensive.jpg: the detected brown leather belt produces the editable query "marron cuir ceinture" and a ZEN site search with hl=fr/gl=tn. Tunisia screenshot: workspace outputs/web-shopping-tunisia.jpg. No destination stock or exact-match availability was verified.
