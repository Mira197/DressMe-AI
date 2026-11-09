"""Campaign safety checks without inference or Drive access."""
from ai.bo1_aya.bo1_aya_multicategory_comparison import review_only


def test_notebook_choice_is_not_a_campaign_recommendation():
    original={'selected_engine':'v5','selected':{'path':'selected.glb'},'outputs':{'v5':{'path':'v5.glb'}}}
    result=review_only(original)
    assert result['selected_engine'] is None and result['selected'] is None
    assert result['selection_status']=='pending_experimental_review'
    assert result['legacy_notebook_artifact']['engine']=='v5'
    assert result['outputs']['v5']['path']=='v5.glb'
    assert review_only(result)['legacy_notebook_artifact']['engine']=='v5'


def test_relative_campaign_paths_support_html_file_uris(tmp_path,monkeypatch):
    from pathlib import Path
    from ai.bo1_aya.bo1_aya_run_experimental_selector import build
    diagnostic=tmp_path/'diagnostic';diagnostic.mkdir()
    (diagnostic/'bo1_aya_metrics.json').write_text('{}',encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    results,resolved=build(tmp_path,Path('diagnostic'),Path('campaign'))
    assert results=={}
    assert (resolved/'item/image.png').as_uri().startswith('file:')
