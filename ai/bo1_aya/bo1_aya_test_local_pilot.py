"""Hardware decisions and local-path safeguards, without model inference."""
from ai.bo1_aya.bo1_aya_local_pilot import eligibility
from ai.bo1_aya.bo1_aya_colab_pilot_worker import sync


def test_rtx2050_does_not_enable_incompatible_engines():
    result=eligibility(4096,6)
    assert result['birefnet']['eligible'] and result['birefnet']['device']=='cpu'
    assert not result['triposg']['eligible'] and not result['sf3d']['eligible']


def test_low_ram_blocks_cpu_before_model_loading():
    assert not eligibility(4096,3)['birefnet']['eligible']


def test_gpu_memory_is_not_system_memory():
    assert not eligibility(4096,64)['triposg']['eligible']
    assert eligibility(12288,8)['triposg']['eligible']


def test_same_local_backup_directory_does_not_self_copy(tmp_path):
    (tmp_path/'existing').write_text('preserved')
    sync({'run_root':str(tmp_path),'drive_run':str(tmp_path)})
    assert (tmp_path/'existing').read_text()=='preserved'


def test_windows_launcher_measurement_includes_real_python_child():
    from types import SimpleNamespace
    from ai.bo1_aya.bo1_aya_local_pilot import owned_tree_rss
    child=SimpleNamespace(memory_info=lambda:SimpleNamespace(rss=2_000_000_000))
    def children(recursive):
        assert recursive is True
        return [child]
    launcher=SimpleNamespace(memory_info=lambda:SimpleNamespace(rss=4_000_000),children=children)
    total,owned=owned_tree_rss(launcher)
    assert total==2_004_000_000 and owned==[child]
