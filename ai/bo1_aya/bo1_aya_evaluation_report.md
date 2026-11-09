# BO1 CLIP — dataset audit and 15-image smoke evaluation

## Source and revision

Dataset: [ashraq/fashion-product-images-small](https://huggingface.co/datasets/ashraq/fashion-product-images-small), a Hugging Face copy of the Fashion Product Images Small catalogue. The dataset card points to a Kaggle origin but supplies little additional methodology. Pinned repository revision: `3859c76db2f6f3d3b9a3863345e3ccdbff75879d` (checked against the Hugging Face dataset API before sampling). The [dataset viewer](https://huggingface.co/datasets/ashraq/fashion-product-images-small) and its statistics endpoint report one `train` split, **44,072 rows**, 11 columns and about 271 MB of Parquet files. The dataset has no official separate test split; all metrics below are an exploratory smoke test, not a held-out benchmark.

The columns actually exposed are `id`, `gender`, `masterCategory`, `subCategory`, `articleType`, `baseColour`, `season`, `year`, `usage`, `productDisplayName` and `image`. The published statistics report zero null counts in these columns and 141 distinct `articleType` values. This does not prove all images decode correctly or all labels are visually correct. The viewer supplies signed image URLs; the first 100 preview URLs ended in `.jpg`. All 15 downloaded smoke images decoded as JPEG at 60 × 80 pixels. Other rows or formats were not exhaustively inspected.

The source can be downloaded as two Parquet shards, but this evaluation used the dataset viewer API (`size`, `statistics`, and paged `rows`) so it did not fetch 271 MB. The Python `datasets` library is not installed and was not needed for this bounded path. API requests can return 429/503; the loader retries transient responses and stops after five failed pages. A previously fetched sample can be re-evaluated from the private BO1 cache.

## Label mapping and exclusions

Only exact `articleType` values with a matching `masterCategory` are accepted. Ground-truth labels are kept separate from the image passed to the classifier. The mapping retains the original article label, and never derives a category from `usage`, `season`, color or product name. In particular, `usage` is not treated as visual style and `season` is not treated as visually certain.

The full source-label report, including counts for all 21 retained and 120 excluded article types, is saved as `bo1_aya_mapping_coverage.json` in the ignored BO1 cache. Based on the dataset statistics, **23,674 rows** have a retained article type and **20,398 rows** have an excluded one, *before* any individual image validation. These are potential rows, not a measured count of usable images.

| BO1 category | Accepted source `articleType` values |
| --- | --- |
| `t_shirt`, `shirt` | `Tshirts`; `Shirts` |
| `sweater`, `sweatshirt` | `Sweaters`; `Sweatshirts` |
| `jacket`, `blazer` | `Jackets`; `Blazers` |
| `trousers`, `jeans` | `Trousers`; `Jeans` |
| `skirt`, `dress`, `shorts` | `Skirts`; `Dresses`; `Shorts` |
| `shoes` | `Casual Shoes`, `Formal Shoes`, `Sports Shoes`, `Flats`, `Heels` |
| `bag` | `Handbags` |
| `accessory` | `Belts`, `Scarves`, `Caps`, `Hat` |

`coat` has no accepted source label in this dataset. `Tops` is too broad to distinguish shirt from t-shirt. `Kurtas`, `Tunics` and `Sarees` have no matching BO1 category. `Sandals` and `Flip Flops` are not represented by the current shoes prompts. `Backpacks` and `Clutches` are not represented by the handbag-oriented bag prompts. `Watches` and jewellery are not represented by the belt/scarf/hat accessory prompts. Personal care, home and sporting goods are outside this classifier's evaluation scope. These and every other unmapped value are excluded from the primary metrics; no approximate mapping is silently applied.

## Sampling and model configuration

The loader fixes seed `20261013`, shuffles 100-row page offsets, shuffles rows inside each retrieved page, and stops after the requested number of eligible records (maximum 1,000). It stores at most 1,000 metadata records; images are downloaded and inferred one by one. This is a reproducible deterministic page-order sample at a pinned revision, subject to API availability. It is not class-balanced or a uniform sample of all eligible individual rows. The 15-image smoke run scanned 31 rows and excluded 16 by the explicit mapping.

The classifier is the BO1 zero-shot pipeline with 15 categories, two English templates per category, mean cosine score per category, and Top-3 ranking. It uses the shared `openai/clip-vit-base-patch32` model and processor, a 512-dimensional projected embedding, normalized image/text vectors, and CPU inference. Environment observed: Python 3.12.10, PyTorch 2.8.0+cpu, Transformers 5.19.0, Pillow 12.3.0. No confidence calibration or abstention threshold was enabled. Cosine scores are match scores, not probabilities.

Transformers 5.19 returns `BaseModelOutputWithPooling` from both `get_image_features` and `get_text_features`; the shared image encoder expected a bare tensor and initially caused 15/15 inference errors. BO1 now recognizes this specific incompatibility, extracts the projected `pooler_output` using the common model/processor/device public functions, and reuses the common image encoder where its tensor output works. The common files were not changed. The successful smoke run below was performed after this BO1 compatibility fix.

## Real smoke-test results

**15 sampled, 15 evaluated, 0 download/image errors, 0 inference errors.** The corrected run used the 15 cached real images and their original labels from the revision-pinned first attempt. The CLIP weights and processor were loaded from the existing local cache with Hub offline mode. No simulated predictions contributed to these figures.

| Metric | Observed value |
| --- | ---: |
| Top-1 accuracy | 13/15 = 86.7% |
| Top-3 accuracy | 15/15 = 100% |
| Macro-F1 | 0.8125 |
| Median inference time | 0.059 s/image |
| Mean inference time | 0.319 s/image |

Macro-F1 is calculated over categories with at least one true or predicted example; here that is four categories. Top-1/Top-3 use the raw ranking, regardless of any future abstention policy. Inference timing includes analysis and, on the first image, model initialization; it excludes image download.

| Class | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| `t_shirt` | 4 | 0.75 | 0.75 | 0.75 |
| `shirt` | 2 | 0.50 | 0.50 | 0.50 |
| `jeans` | 2 | 1.00 | 1.00 | 1.00 |
| `shoes` | 7 | 1.00 | 1.00 | 1.00 |

The two Top-1 errors were one `Shirts` image ranked as `t_shirt` and one `Tshirts` image ranked as `shirt`. Both true labels were still in Top-3. The full 15 × 15 confusion matrix, per-image rankings, raw cosine scores, original labels and timings are saved in the ignored `bo1_aya_smoke_metrics.json` and `bo1_aya_smoke_predictions.jsonl` cache artifacts. No broader error-frequency claim is supported by 15 images.

## Projection audit and real CPU integration tests (step 2.5)

Transformers 5.19's `get_image_features()` and `get_text_features()` return a `BaseModelOutputWithPooling`. Source inspection alone was not taken as proof that its `pooler_output` is multimodal: the real integration test compares it numerically with `visual_projection(vision_model(...).pooler_output)` and `text_projection(text_model(...).pooler_output)`. The unprojected image pooler has 768 dimensions; both projected features have 512. After L2 normalization, both agree within 1e-5 with the `image_embeds` and `text_embeds` from the full CLIP forward pass. All tested components were finite and had norm 1 within 1e-5. Manual dot-product cosine matched PyTorch cosine similarity within 1e-6. The analyzer's returned image vector matched the normalized projected image feature, and the classifier's Top-3 matched manual cosine means over its 30 real text prompt vectors.

Two opt-in CPU integration tests passed with the cached model and `HF_HUB_OFFLINE=1`; they are separate from the fast mock-based unit suite. This verifies the exact installed model and Transformers version, not every future version. The shared `encode_image()` still fails on this version when it tries to normalize the output object directly. BO1 catches only that specific incompatibility and obtains the projected 512D feature through the shared public model, processor and device accessors. **Future BO1 Qdrant indexing should use the analyzer's normalized image vector and the same model/processor path**, so stored and query vectors share the verified multimodal space. The shared encoder needs its own group-approved fix before it can be used directly here. No Qdrant collection was created.

## Balanced 100-image evaluation (step 2.5)

The [dataset viewer documentation](https://huggingface.co/docs/dataset-viewer/filter) describes per-class filtering, but the filter endpoint timed out during the attempted check. The reproducible alternative shuffled dataset pages using seed `20261013`, scanned 12 pages (1,200 rows), retained 656 mapped candidates and excluded 544 unmapped or incompatible rows. It then sampled up to an approximately equal quota per class from the **13 categories observed in those pages**, yielding 100 images. `blazer` and `coat` were absent. This is stratified among observed candidates, not a uniform draw from all 23,674 potentially usable rows. No prompts or thresholds were changed after seeing the 15-image smoke results.

**100 sampled, 100 evaluated, 0 image/download errors, 0 inference errors.** The real CPU run used the same CLIP model and produced the following results; the 15-image smoke figures above remain a separate preliminary run.

| Metric | Observed value |
| --- | ---: |
| Top-1 accuracy | 84/100 = 84% |
| Top-3 accuracy | 97/100 = 97% |
| Macro-F1, 13 represented classes | 0.7525 |
| Mean inference time | 0.101 s/image |
| Median inference time | 0.059 s/image |
| Ambiguous Top-2 pairs flagged | 37/100 |
| Abstentions | 0 (no threshold configured) |

Inference timing excludes image download and includes model initialization on the first example. The maximum per-image time was 4.177 s; CPU performance for this 100-image run was acceptable for an offline evaluation, not a latency guarantee for a live agent.

| BO1 class | Support | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| `t_shirt` | 8 | 0.727 | 1.000 | 0.842 |
| `shirt` | 9 | 1.000 | 0.778 | 0.875 |
| `sweater` | 6 | 0.750 | 0.500 | 0.600 |
| `sweatshirt` | 9 | 0.600 | 0.667 | 0.632 |
| `jacket` | 3 | 0.333 | 0.333 | 0.333 |
| `trousers` | 8 | 0.667 | 1.000 | 0.800 |
| `jeans` | 9 | 1.000 | 0.667 | 0.800 |
| `skirt` | 3 | undefined (no predictions) | 0.000 | 0.000 |
| `dress` | 9 | 1.000 | 1.000 | 1.000 |
| `shorts` | 9 | 0.818 | 1.000 | 0.900 |
| `shoes` | 9 | 1.000 | 1.000 | 1.000 |
| `bag` | 9 | 1.000 | 1.000 | 1.000 |
| `accessory` | 9 | 1.000 | 1.000 | 1.000 |

The sparse confusion matrix has three `jeans → trousers`, two each of `sweater → sweatshirt`, `shirt → t_shirt`, `sweatshirt → jacket` and `jacket → sweatshirt`, plus smaller confusions. All three `skirt` images were ranked as `trousers` or `shorts`. Three images missed the correct class even in Top-3: one each from `sweater`, `skirt` and `jeans`. The complete 15 × 15 matrix, per-image original label, Top-3, raw cosine scores and timings are in ignored BO1 artifacts `bo1_aya_eval_100_metrics.json` and `bo1_aya_eval_100_predictions.jsonl`. None of the synthetic unit-test predictions contributed to these metrics.

## Limitations and next commands

The dataset has only a `train` split. Catalogue images are low resolution and may not represent user wardrobe photos; source labels can be noisy. Three represented classes had support of only three, and `blazer`/`coat` were not measured. The 100-image sample is balanced over classes found in 12 pages, which improves coverage but prevents interpreting its aggregate accuracy as prevalence-weighted performance over the full dataset. Zero-shot prompt variants and any abstention threshold should be evaluated on a separate set, never tuned on these same 100 images. A genuine user-photo evaluation is needed before autonomous decisions.

## Real multimodal retrieval smoke evaluation — BO1 Qdrant Local

The step 3.2 run used the pinned, previously downloaded 100-image sample above, offline CLIP ViT-B/32 weights, `qdrant-client` 1.19.1, and a **new temporary Qdrant Local database**, not the real dressing or any shared server. It indexed the first 50 images and evaluated 10 different image rows from the remaining sample. A query image was never indexed. Query rows were eligible only when their exact source `articleType` occurred in the catalogue. The same catalogue was searched using the held-out image embedding and a short text prompt derived from that `articleType`. Each search applied the experimental identity as a Qdrant-side filter. Top-K was 5.

| Measure | Image→image | Text→image |
| --- | ---: | ---: |
| Queries evaluated | 10 | 10 |
| Precision@5 | 0.50 | 0.64 |
| Recall@5 | 0.6733 | 0.7967 |
| MRR@5 | 0.74 | 0.85 |
| Mean end-to-end query latency, CPU | 0.0618 s | 0.0186 s |

**50 indexed, 0 rejected, 0 failed queries; indexing took 7.860 s**, including the initial CLIP model load on this machine. Latency includes query embedding and Qdrant Local search, not network or API transport. Precision uses 5 as its denominator; recall uses all relevant catalogue images for each query. Relevance is exact source `articleType` equality, so the figures do **not** measure aesthetic similarity, outfit compatibility, real user text phrasing or production latency. Ten queries from one source dataset are far too few for a deployment claim. The text prompts include category words, so their advantage over image queries is not evidence of general natural-language superiority. No RAG generation or LangGraph integration was evaluated.

**500-image evaluation: Non encore évalué. 1,000-image evaluation: Non encore évalué.** After reviewing the 100-image run, the following commands are prepared for explicit execution from the repository root; neither was run here. The loader will scan more shuffled pages as needed, up to 50, and fail clearly if too few mapped rows are found.

```powershell
$env:HF_HUB_OFFLINE='1'
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_clip_evaluation --limit 500 --stratified
.\ai\bo1_aya\bo1_aya_venv\Scripts\python.exe -m ai.bo1_aya.bo1_aya_clip_evaluation --limit 1000 --stratified
```
