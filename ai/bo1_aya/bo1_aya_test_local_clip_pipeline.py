"""Synthetic integration tests: verify wiring, not visual recognition accuracy."""

import json
import sys
from pathlib import Path
from types import ModuleType
from uuid import uuid4

import pytest
from PIL import Image

from ai.bo1_aya import bo1_aya_clip_runtime as runtime_module
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse, CONFIG_PATH
from ai.bo1_aya.bo1_aya_fashion_taxonomy import FASHION_CATEGORIES
from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalyzer
from ai.bo1_aya.bo1_aya_clip_classifier import BO1ClipClassifier
from ai.bo1_aya.bo1_aya_attribute_classifier import BO1AttributeClassifier
from ai.bo1_aya.bo1_aya_article_policy import CATEGORY_FAMILIES, CORNER_FAMILIES
from ai.bo1_aya.bo1_aya_vector_repository import encode_text_query
from ai.bo1_aya.bo1_aya_duplicate_radar import BO1DuplicateRadar
from ai.bo1_aya.bo1_aya_contracts import GarmentMetadata, SimilaritySearchResult


def basis(index):
    return tuple(1.0 if i == index else 0.0 for i in range(512))


class SpyRuntime:
    """No weights, network, database or true CLIP inference."""
    def __init__(self, category="earrings", corner="Jewelry Box"):
        self.category = category
        self.index = next(i for i, c in enumerate(FASHION_CATEGORIES) if c.key == category)
        self.corner = corner
        self.loads = 0
        self.image_calls = 0
        self.text_calls = []
        self.prompts = {p: i for i, c in enumerate(FASHION_CATEGORIES) for p in c.prompts}
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        self.corners = {p: name for choices in config["universes_and_corners"].values() for name, pair in choices.items() for p in pair}

    def load(self):
        if not self.loads:
            self.loads = 1

    def encode_images(self, paths):
        self.load()
        self.image_calls += 1
        return tuple(basis(self.index) for _ in paths)

    def encode_text(self, prompts):
        self.load()
        self.text_calls.append(tuple(prompts))
        return tuple(
            basis(self.index if self.corners[p] == self.corner else 511) if p in self.corners
            else basis(self.prompts.get(p, 511))
            for p in prompts
        )


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "bo1_aya_synthetic.png"
    Image.new("RGB", (24, 24), "white").save(path)
    return path


@pytest.mark.parametrize("category", [c.key for c in FASHION_CATEGORIES])
def test_all_detailed_categories_use_real_ranker_with_controlled_vectors(photo, category):
    family = CATEGORY_FAMILIES.get(category)
    corner = next((c for c, families in CORNER_FAMILIES.items() if family in families), "Knit & Tops")
    runtime = SpyRuntime(category, corner)
    result = BO1VisualAnalyzer(runtime=runtime).analyze(photo)
    assert result.predicted_category == category
    assert result.category_matches[0].score == pytest.approx(1.0)
    assert len(result.embedding) == 512
    assert runtime.image_calls == runtime.loads == 1
    assert "garment_id" not in result.model_dump()
    assert "final_corner" not in result.model_dump()


def test_family_signal_abstains_on_disagreement_without_modifying_cosine_rank(photo):
    runtime = SpyRuntime("shoes", "Jewelry Box")
    analyzer = BO1VisualAnalyzer(runtime=runtime)
    result = analyzer.analyze(photo)
    assert result.abstained and result.ambiguous
    assert result.predicted_category is None
    assert result.category_matches[0].category == "shoes"
    assert result.category_matches[0].score == 1.0
    assert result.category_provenance is None


def test_jewelry_corner_does_not_become_an_earrings_category(photo):
    runtime = SpyRuntime("bracelet", "Jewelry Box")
    result = BO1VisualAnalyzer(runtime=runtime).analyze(photo)
    assert result.predicted_category == "bracelet"
    assert result.predicted_category not in CORNER_FAMILIES


def test_ambiguous_fashion_orientation_never_rigidly_filters_detailed_category(photo):
    runtime = SpyRuntime("shoes", "Jewelry Box")
    original = runtime.encode_text

    def encode(prompts):
        rows = original(prompts)
        return tuple(basis(runtime.index) for _ in prompts) if all(p in runtime.corners for p in prompts) else rows

    runtime.encode_text = encode
    result = BO1VisualAnalyzer(runtime=runtime).analyze(photo)
    assert result.predicted_category == "shoes"
    assert result.ambiguous and not result.abstained


def test_default_bo1_consumers_share_one_lazy_runtime_without_shared_model(monkeypatch, photo):
    runtime = SpyRuntime()
    monkeypatch.setattr(runtime_module, "_DEFAULT_RUNTIME", runtime)
    # A shared consumer's sentinel must remain untouched throughout BO1 work.
    shared = ModuleType("ai.vision.clip_model")
    marker = object()
    shared._model = marker
    monkeypatch.setitem(sys.modules, "ai.vision.clip_model", shared)
    monkeypatch.setitem(sys.modules, "ai.vision.image_encoder", ModuleType("ai.vision.image_encoder"))
    analyzer = BO1VisualAnalyzer()
    fashion = BO1FashionUniverse()
    assert runtime.loads == 0
    assert analyzer._runtime is analyzer._classifier.runtime is fashion.runtime is runtime
    result = analyzer.analyze(photo)
    fashion.classify_embedding(result.embedding)  # Reuse the same image vector.
    encode_text_query("golden earrings")
    assert runtime.loads == runtime.image_calls == 1
    assert shared._model is marker
    analyzer.analyze(photo)
    assert runtime.loads == 1 and runtime.image_calls == 2
    assert runtime.text_calls.count(fashion.prompts) == 2  # Once per classifier, not per image.


@pytest.mark.parametrize("category", ["earrings", "bracelet", "perfume", "face_cream", "watch", "hair_clip", "bag"])
def test_no_arbitrary_season_or_sleeves_for_accessories_and_beauty(photo, category):
    family = CATEGORY_FAMILIES[category]
    corner = next(c for c, families in CORNER_FAMILIES.items() if family in families)
    analyzer = BO1VisualAnalyzer(runtime=SpyRuntime(category, corner))
    result = analyzer.analyze(photo)
    attributes = analyzer.suggest_attributes(photo, result.embedding, category)
    assert attributes["season"].predicted is None
    if category in {"perfume", "face_cream"}:
        assert attributes["season"].matches == []
    else:
        assert attributes["season"].ambiguous
        assert attributes["season"].explanation  # Accessory suitability is a reviewed use choice.
    assert attributes["sleeve_length"].method == "not_applicable"
    assert attributes["closure"].method == "not_applicable"


@pytest.mark.parametrize("appearance", ["gold", "silver"])
def test_metallic_appearance_is_only_a_suggestion_requiring_review(appearance, monkeypatch):
    classifier = BO1ClipClassifier()
    monkeypatch.setattr(classifier, "_encode_text_prompts",
        lambda prompts: tuple(basis(0) if appearance in p else basis(1) for p in prompts))
    result = BO1AttributeClassifier(classifier).rank(basis(0), "color", category="earrings")
    assert result.matches[0].value == appearance
    assert result.matches[0].score == 1.0
    assert result.predicted is None and result.ambiguous


def test_existing_add_contract_accepts_categories_appearances_and_manual_all_seasons():
    from ai.bo1_aya.bo1_aya_api import ReviewedAttributes
    result = ReviewedAttributes(category="earrings", color="gold", season="all_seasons",
                                sleeve_length="not_applicable", closure="not_applicable")
    assert result.model_dump()["category"] == "earrings"
    assert result.color == "gold" and result.season == "all_seasons"


def test_existing_http_add_persists_reviewed_accessory_in_temporary_stores(monkeypatch):
    """Real HTTP/SQLite/Qdrant, simulated recognition; never production stores."""
    from io import BytesIO
    from tempfile import TemporaryDirectory
    from fastapi.testclient import TestClient
    from ai.bo1_aya.bo1_aya_api import create_app
    from ai.bo1_aya.bo1_aya_database import BO1_ROOT
    from ai.bo1_aya.bo1_aya_test_agent import ScriptedModel
    from ai.bo1_aya.bo1_aya_visual_analyzer import BO1VisualAnalysis, BO1AttributeSuggestion

    class Analyzer:
        _validate_image = staticmethod(BO1VisualAnalyzer._validate_image)

        def analyze(self, path):
            return BO1VisualAnalysis(
                image_path=str(path), embedding=list(basis(0)),
                category_matches=[{"category":c, "score":s} for c,s in
                                  [("earrings",.6),("necklace",.4),("bracelet",.3)]],
                predicted_category="earrings", category_provenance="predicted",
                ambiguous=False, abstained=False, score_margin=.2,
            )

        def suggest_attributes(self, path, embedding, category):
            return {"color": BO1AttributeSuggestion(predicted=None,
                matches=[{"value":"gold","score":.4}], ambiguous=True,
                score_margin=.1, method="clip_cosine_and_foreground")}

    monkeypatch.setenv("BO1_ENABLE_DEV_API","1")
    with TemporaryDirectory(prefix="bo1_aya_accessory_http_",dir=BO1_ROOT) as tmp:
        app = create_app(llm=ScriptedModel([]), analyzer=Analyzer(), root=Path(tmp))
        with TestClient(app) as client:
            image = BytesIO()
            Image.new("RGB",(16,16),"white").save(image,format="PNG")
            response = client.post("/api/bo1-aya/images/analyze",content=image.getvalue(),
                                   headers={"Content-Type":"image/png"})
            assert response.status_code == 200
            analysis = response.json()
            assert analysis["predicted_category"] == "earrings"
            saved = client.post("/api/bo1-aya/images/"+analysis["analysis_id"]+"/confirm",json={
                "category":"earrings","color":"gold","style":None,"season":"all_seasons",
                "pattern":None,"sleeve_length":"not_applicable","closure":"not_applicable",
            })
            assert saved.status_code == 200
            value = saved.json()
            assert value["metadata"]["category"] == "earrings"
            assert value["metadata"]["color"] == "gold"
            assert value["metadata"]["season"] == "all_seasons"
            assert value["metadata"]["attribute_provenance"]["color"] == "confirmed"
            assert value["indexing_status"] == "indexed"
            detail = client.get("/api/bo1-aya/garments/"+value["metadata"]["garment_id"])
            assert detail.status_code == 200 and detail.json()["metadata"] == value["metadata"]


def test_radar_keeps_wrong_family_neighbours_without_claiming_plausible_duplicates():
    user = uuid4()
    hits = []
    for category, score in [("jeans", .40), ("shirt", .83), ("jacket", .99)]:
        metadata = GarmentMetadata(user_id=user, category=category)
        hits.append(SimilaritySearchResult(garment_id=metadata.garment_id, user_id=user,
                                         metadata=metadata, score=score))
    results = BO1DuplicateRadar().rank({"category": "earrings"}, set(), hits)
    assert len(results) == 3  # No rigid filtering on an unconfirmed prediction.
    assert all(r.relation == "uncertain" and r.uncertain for r in results)
    assert all(not r.duplicate_confirmed and not r.same_category for r in results)
    assert all("visual neighbour" in r.reason for r in results)


def test_bo1_runtime_paths_do_not_import_or_modify_shared_vision():
    root = Path(__file__).parent
    for filename in ["bo1_aya_clip_classifier.py", "bo1_aya_visual_analyzer.py", "bo1_aya_vector_repository.py"]:
        assert "from ai.vision" not in (root / filename).read_text(encoding="utf-8")
    frontend = root.parents[1] / "frontend/src/components/bo1_aya/bo1_aya_scannerReview.ts"
    content = frontend.read_text(encoding="utf-8")
    assert all('"' + c.key + '"' in content for c in FASHION_CATEGORIES)
