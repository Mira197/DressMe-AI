"""Offline checks for the separate BO1 comparison harness."""

from PIL import Image, ImageDraw

from ai.bo1_aya.bo1_aya_prompt_experiment import _prompt_variants, _rank, _rough_contrast_crop


def test_closure_descriptions_are_complete_and_distinct() -> None:
    zipper = _prompt_variants("closure", "zipper", "jacket")
    buttons = _prompt_variants("closure", "buttons", "jacket")
    assert all("jacket" in prompt for prompt in zipper + buttons)
    assert all("zip" in prompt for prompt in zipper)
    assert all("button" in prompt for prompt in buttons)
    assert _prompt_variants("sleeve_length", "sleeveless", "jacket")[0].startswith("a studio")


def test_rough_crop_records_a_box_without_claiming_a_mask() -> None:
    image = Image.new("RGB", (100, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 15, 80, 85), fill="black")
    cropped, diagnostic = _rough_contrast_crop(image)
    assert diagnostic["method"] == "border_contrast"
    assert diagnostic["usable"] is True
    assert 0 < cropped.width < image.width and 0 < cropped.height < image.height
    assert 0 < diagnostic["selected_fraction"] < 1


def test_prompt_rank_averages_both_cosines_without_thresholds() -> None:
    black = (1.0,) + (0.0,) * 511
    other = (0.0, 1.0) + (0.0,) * 510

    class FakeClip:
        def _encode_text_prompts(self, prompts):
            return tuple(black if "black" in prompt else other for prompt in prompts)

    ranked = _rank(FakeClip(), black, "color", "jacket")
    assert ranked["top3"][0]["value"] == "black"
    assert ranked["top3"][0]["score"] == 1.0
    assert len(ranked["top3"][0]["formulation_scores"]) == 2
