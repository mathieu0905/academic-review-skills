import json
from pathlib import Path
import pytest
from p_accept.cli import main
from p_accept.calibration import compute_pool_sos_offset, compute_year_gap_recency_offset
from p_accept.subagent import _check_stage1_triggers_oral, CheckpointStore
from test_host_subagent_and_discovery import _make_pdf, _solve_subagent_task


def test_pool_adjustment():
    def offset(q, score, tier):
        return compute_pool_sos_offset(ref_mean_quality=q, rel_score_ref_mean=score, peer_tiers=[tier]*10)[0]
    assert offset(.30, 5.45, 'poster') == 0
    assert offset(.38, 5.45, 'spotlight') == offset(.38, 5.45, 'poster')
    assert offset(.95, 9, 'award') == .30
    assert offset(.01, 2, 'main') == -.30
    assert compute_year_gap_recency_offset(target_year=2027, ref_year=2024, venue='ICLR')[0] == 0


@pytest.mark.parametrize("oral", [False, True])
def test_staged(tmp_path, oral):
    work = tmp_path/'work'
    refs = tmp_path/'refs'
    refs.mkdir()
    topics = 'Transformer attention quantization inference hardware kernel latency'
    cand = _make_pdf(tmp_path/'candidate.pdf', f'Abstract\nSECRET_CAND_BODY_TOKEN {topics}\n1 Introduction\nSECRET_CAND_BODY_TOKEN quantization research')
    for i in range(10):
        _make_pdf(refs/f'peer{i}.pdf', f'Abstract\nStudy{i} {topics}\n1 Introduction\nStudy{i} attention model{i} technique{i} dataset{i}')
    top = tmp_path/'oral'
    top.mkdir()
    for i in range(10):
        _make_pdf(top/f'oral{i}.pdf', f'Abstract\nAward{i} {topics} systems\n1 Introduction\nArchitecture{i} accelerator{i} benchmark{i} performance{i}')
    (top/'peer_provenance.json').write_text(json.dumps({f'oral{i}.pdf': {'tier':'oral','year':2025,'title':f'Transformer attention design {i}'} for i in range(10)}))
    def run(cmd,*args):
        assert main(['subagent',cmd,'--work-dir',str(work),*args]) == 0
    run('init','--candidate',str(cand),'--refs-dir',str(refs),'--venue','ICLR','--year','2026','--model','subagent:gpt-6.2-sol','--no-global-cache',*(['--oral-refs-dir',str(top)] if oral else ['--no-oral']))
    stages = [('stage_a','prepare-stage-b'),('stage_b','prepare-stage-c'),('stage_c','prepare-stage-oral')]
    if oral:
        stages += [('stage_oral_a','prepare-stage-oral-b'),('stage_oral_b','prepare-stage-oral-c'),('stage_oral_c',None)]
    for stage,cmd in stages:
        for task in json.loads((work/stage/'manifest.json').read_text())['tasks']:
            answer = _solve_subagent_task(dict(stage=stage.replace("oral_", ""),user_prompt=Path(task['prompt_file']).read_text()))
            Path(task['expected_output_path']).write_text(json.dumps(answer))
        if cmd: run(cmd)
    state = json.loads(next(work.rglob('state.json')).read_text())
    _,label,prob = _check_stage1_triggers_oral(state,CheckpointStore(Path(state['checkpoint'])))
    assert label != 'Unknown'
    run('finalize')
    cal = json.loads((work/'p_accept_report.json').read_text())['calibration']
    if oral:
        assert json.loads((work/'p_accept_report.json').read_text())['oral_comparison']['status'] == 'scored'
    assert cal['p_accept'] == pytest.approx(prob)
    assert cal['positioning']['label'] == label
    assert cal['p_single_shot_before_sos'] != cal['p_single_shot']
    html = (work/'p_accept_report.html').read_text()
    assert f'class="prob-display">{cal["p_single_shot"]:.1%}' in html
    assert f'{cal["p_single_shot_before_sos"]:.1%}' in html
    for ext in ('html','md','pdf'):
        assert (work/f'p_accept_report.{ext}').stat().st_size > 500
