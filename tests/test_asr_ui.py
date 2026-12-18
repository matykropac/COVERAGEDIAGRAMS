from pathlib import Path
import numpy as np
import pytest
from streamlit.testing.v1 import AppTest
import radar_core as core
from asr import calculate_asr, components, select_component
from test_asr import psr_config, flat_loader


def setup(app):
    c = psr_config()
    settings=dict(ws_radar="RL-2000", ws_radar_ui_mode="ASR",
        ws_psr_nm=60, ws_agl=20., ws_asr_ssr_agl=32., ws_radar_site=[c.lat,c.lon],
        ws_source="OpenTopography", ws_dataset="COP30", ws_step=2000, ws_azstep=5.)
    for key,value in settings.items():
        app.session_state[key]=value
    return app


def test_real_calculate_button_runs_both_models_and_uses_90m_for_ssr(monkeypatch):
    calls = []
    def download(c, key, dataset, progress):
        calls.append((c.radar_mode, dataset))
        return Path("synthetic.tif")
    monkeypatch.setenv("OPENTOPOGRAPHY_API_KEY", "TEST_ONLY")
    monkeypatch.setattr(core, "download", download)
    monkeypatch.setattr(core, "sample", lambda path, c, progress: flat_loader(c)[:2])
    app = setup(AppTest.from_string('''
from map_workspace import _calculate_coverage
_calculate_coverage()
''', default_timeout=30)).run()
    assert not app.exception and not app.error
    assert calls == [("RL-2000", "COP30"), ("SSR", "COP90")]
    pair = components(app.session_state["result"])
    assert pair["PSR"]["antenna"] == 120. and pair["SSR"]["antenna"] == 132.


def test_result_switch_changes_actual_map_model_and_retains_both_results():
    r = calculate_asr(psr_config(), 32., flat_loader)
    app = setup(AppTest.from_string('''
from asr_ui import render_result_switch
from map_workspace import _cfg
import streamlit as st
render_result_switch()
st.session_state['shown_config'] = _cfg()
''', default_timeout=30))
    app.session_state["result"] = r
    app.session_state["ws_levels"] = [300, 1000]
    app.run()
    app.radio(key="ws_asr_channel").set_value("SSR").run()
    assert not app.exception
    assert app.session_state["shown_config"].radar_mode == "SSR"
    assert app.session_state["shown_config"].antenna_agl == 32.
    assert app.session_state["result"]["config"].range_km == 256*1.852
    assert app.session_state["ws_levels"] == list(core.flight_levels_for("SSR"))
    app.radio(key="ws_asr_channel").set_value("PSR").run()
    assert not app.exception
    assert app.session_state["ws_levels"] == [300, 1000]
    assert app.session_state["result"]["config"] == r["config"]


def test_failed_ssr_download_keeps_previous_complete_result(monkeypatch):
    original=calculate_asr(psr_config(),32.,flat_loader)
    def download(c,*args):
        if c.radar_mode=="SSR":
            raise ValueError("SSR download failed")
        return Path("synthetic.tif")
    monkeypatch.setenv("OPENTOPOGRAPHY_API_KEY","TEST_ONLY")
    monkeypatch.setattr(core,"download",download)
    monkeypatch.setattr(core,"sample",lambda path,c,progress:flat_loader(c)[:2])
    app=setup(AppTest.from_string('''
from map_workspace import _calculate_coverage
_calculate_coverage()
''',default_timeout=30))
    app.session_state['result']=original
    app.run()
    assert not app.exception and app.error
    assert app.session_state['result'] is original


def test_second_calculation_with_mounted_radar_switch_keeps_active_ssr(monkeypatch):
    monkeypatch.setenv("OPENTOPOGRAPHY_API_KEY","TEST_ONLY")
    monkeypatch.setattr(core,"download",lambda *args:Path("synthetic.tif"))
    monkeypatch.setattr(core,"sample",lambda path,c,progress:flat_loader(c)[:2])
    app=setup(AppTest.from_string('''
import streamlit as st
from asr_ui import render_result_switch
from map_workspace import _calculate_coverage
render_result_switch()
if st.button('Calculate',key='test_calc'):
    _calculate_coverage()
''',default_timeout=30))
    app.session_state['result']=select_component(calculate_asr(psr_config(),30.,flat_loader),'SSR')
    app.run()
    app.button(key='test_calc').click().run()
    assert not app.exception and not app.error
    assert app.session_state['result']['config'].radar_mode=='SSR'
    assert components(app.session_state['result'])['SSR']['config'].antenna_agl==32.
    assert components(app.session_state['result'])['PSR']['source']=='OpenTopography · COP30'
    assert components(app.session_state['result'])['SSR']['source']=='OpenTopography · COP90'


@pytest.mark.parametrize('label,field,value',[('PSR','ws_asr_ssr_agl',40.),('SSR','ws_agl',40.),('SSR','ws_psr_nm',80)])
def test_inactive_component_changes_mark_whole_asr_stale(label,field,value):
    app=setup(AppTest.from_string('''
import streamlit as st
from asr_ui import render_result_switch
from map_workspace import _result_stale
render_result_switch()
st.session_state['stale']=_result_stale(st.session_state['result'])
''',default_timeout=30))
    app.session_state['result']=select_component(calculate_asr(psr_config(),32.,flat_loader),label)
    app.run()
    assert not app.exception and not app.session_state['stale']
    app.session_state[field]=value
    app.run()
    assert not app.exception and app.session_state['stale']


def test_editable_ssr_grid_is_not_validated_before_workspace_controls_render():
    app=setup(AppTest.from_string('''
import streamlit as st
from map_workspace import _cfg
st.session_state['requested']=_cfg()
''',default_timeout=30))
    app.session_state['ws_asr_channel']='SSR'
    app.session_state['ws_step']=100
    app.session_state['ws_azstep']=.5
    app.run()
    assert not app.exception
    with pytest.raises(ValueError):
        app.session_state['requested'].validate()


def test_switch_invalidates_old_kml_and_restore_preserves_shadow_and_pattern():
    from asr_ui import switch_result,restore_settings
    r=select_component(calculate_asr(psr_config(),32.,flat_loader),'SSR')
    state={'result':r,'ws_asr_channel':'PSR','ws_coverage_kml_ready':((3000,),b'OLD'),
           '_radar_form_shadow':{'ws_agl':999.}}
    switch_result(state)
    assert 'ws_coverage_kml_ready' not in state
    restore_settings(r,state)
    assert state['_radar_form_shadow']['ws_agl']==20.
    assert state['ws_ssr_diagram']=='Measured SSR.txt'
    from workspace_autosave import capture
    state['_radar_mode_profiles']={'ASR':state['_radar_form_shadow']}
    captured=capture(state)
    assert captured['_radar_mode_profiles']['ASR']['ws_agl']==20.
    assert captured['_radar_mode_profiles']['ASR']['ws_asr_ssr_agl']==32.


def test_cached_obstacle_recompute_preserves_measured_snapshot_despite_ui_default():
    original=calculate_asr(psr_config(),32.,flat_loader)
    app=setup(AppTest.from_string('''
from map_workspace import _recalculate_cached_terrain
_recalculate_cached_terrain()
''',default_timeout=30))
    app.session_state['result']=original
    app.session_state['ws_ssr_diagram']='Generic Gaussian'
    app.run()
    assert not app.exception
    for label,r in components(original).items():
        actual=components(app.session_state['result'])[label]
        assert type(actual['antenna_pattern']) is type(r['antenna_pattern'])
        np.testing.assert_array_equal(actual['status'],r['status'])


@pytest.mark.parametrize("label", ["PSR", "SSR"])
def test_open_project_restores_and_recalculates_both_saved_models(label):
    from project_file import save_project
    r = select_component(calculate_asr(psr_config(), 32., flat_loader), label)
    blob = save_project(r, levels=[3000], obstacles=[])
    app = AppTest.from_string('''
import streamlit as st
from map_workspace import _open_cdproj, _cfg
_open_cdproj(st.session_state['blob'])
st.session_state['shown_config'] = _cfg()
''', default_timeout=30)
    app.session_state["blob"] = blob
    app.run()
    assert not app.exception
    assert app.session_state["ws_radar_ui_mode"] == "ASR"
    assert app.session_state["shown_config"] == r["config"]
    assert app.session_state["ws_agl"] == 20. and app.session_state["ws_asr_ssr_agl"] == 32.
    for mode, saved in components(r).items():
        np.testing.assert_array_equal(components(app.session_state["result"])[mode]["status"], saved["status"])
