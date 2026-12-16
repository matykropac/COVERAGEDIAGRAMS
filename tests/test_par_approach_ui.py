import json
import pytest
from streamlit.testing.v1 import AppTest
from test_par_approach import result_fixture,runway_fixture


def app_for_controls(result=None):
    app=AppTest.from_string('''
import streamlit as st
from par_approach_ui import render_controls
render_controls(st.session_state.get('result'))
''',default_timeout=30)
    app.session_state['result']=result
    app.session_state['ws_airport_geometry']=[runway_fixture()]
    return app.run()


def test_approach_controls_require_result_and_threshold_elevation():
    app=app_for_controls()
    assert not app.exception
    assert any('PAR' in x.value for x in app.info)
    app=app_for_controls(result_fixture())
    assert not app.exception
    assert app.number_input(key='ap_threshold').value is None
    app.button(key='ap_compute').click().run()
    assert any('prahu' in x.value for x in app.error)


def test_approach_controls_compute_actual_payload_without_dem_download():
    from par_approach_ui import map_payload
    app=app_for_controls(result_fixture())
    app.number_input(key='ap_threshold').set_value(100.)
    app.number_input(key='ap_length').set_value(10.)
    app.button(key='ap_compute').click().run()
    assert not app.exception and not app.error
    result=app.session_state['result']
    state={key:app.session_state[key] for key in ('ws_approach_analysis',
        'ws_airport_geometry','ap_runway','ap_mode')}
    payload=map_payload(state,result)
    assert len(payload['approach']['centerline'])==101
    assert 'samples' not in payload['approach']
    json.dumps(payload,allow_nan=False)
    assert map_payload(state,result_fixture())['approach'] is None
    assert map_payload(state,result,stale=True)['approach'] is None
    state['ap_runway']='1:1'
    assert map_payload(state,result)['approach'] is None


def test_setup_restore_rejects_bad_fields_and_drops_old_analysis():
    import pytest
    from par_approach_ui import restore_setup,setup_metadata
    setup=dict(runway_key='1',end=0,threshold_amsl_m=100.,glide_deg=3.,
               crossing_m=15.,length_km=20.,width_m=1000.)
    state={'ws_approach_analysis':object(),'_ap_threshold_identity':('1:0','same-rwy')}
    restore_setup(state,setup)
    assert setup_metadata(state)==setup
    assert 'ws_approach_analysis' not in state
    assert '_ap_threshold_identity' not in state
    with pytest.raises(ValueError):
        restore_setup(state,{**setup,'width_m':-2.})
    with pytest.raises(ValueError):
        restore_setup(state,{**setup,'arbitrary':True})


def test_real_workspace_renders_approach_and_inspector_modes():
    app=AppTest.from_string('''
import streamlit as st
import map_workspace as ws
from test_par_approach import result_fixture,runway_fixture
from obstacles import apply_obstacles
if 'result' not in st.session_state:
    r=result_fixture();apply_obstacles(r,[])
    r['obstacles_signature']=ws.obstacle_signature([])
    st.session_state.update(result=r,ws_section='PŘIBLÍŽENÍ',
        ws_airport_geometry=[runway_fixture()],ws_radar_mode_chosen=True)
    ws._config_state_from_project(r['config'])
    ws._restore_par_model_metadata({},r['antenna_pattern'])
ws.render_workspace()
''',default_timeout=45).run()
    assert not app.exception
    app.number_input(key='ap_threshold').set_value(100.)
    app.button(key='ap_compute').click().run()
    assert not app.exception and not app.error
    assert app.session_state['ws_approach_analysis']['analysis']['centerline']
    app.radio(key='ap_mode').set_value('Bod v mapě').run()
    assert not app.exception
    assert app.number_input(key='ap_point_ft').value==3000.


def test_cdproj_roundtrip_restores_setup_and_clears_previous_analysis():
    from types import SimpleNamespace
    from unittest.mock import patch
    import map_workspace as ws
    from project_file import save_project
    from par_approach_ui import restore_setup
    setup=dict(runway_key='1',end=0,threshold_amsl_m=107.,glide_deg=3.2,
               crossing_m=17.,length_km=12.,width_m=800.)
    state={'ws_airport_code':'TEST','ws_airport_geometry':[runway_fixture()],
           'ws_radar':'PAR-NG','ws_radar_ui_mode':'PAR'}
    restore_setup(state,setup)
    with patch.object(ws,'st',SimpleNamespace(session_state=state)):
        blob=save_project(result_fixture(),levels=[3000],obstacles=[],
                          source_ui=ws._airport_project_metadata())
        state.update(ws_approach_setup=None,ws_approach_analysis=object(),
                     ws_par_inspection=object(),ap_threshold=999.,
                     _ap_threshold_identity=('1:0','same-rwy'))
        ws._open_cdproj(blob)
        assert state['ws_approach_setup']==setup
        assert state['ws_airport_geometry'][0]['thresholds']==runway_fixture()['thresholds']
        assert not ws._approach_stale(state['result'])
    assert not any(key in state for key in ('ws_approach_analysis','ws_par_inspection',
                                            'ap_threshold','_ap_threshold_identity'))


def test_threshold_survives_switching_to_point_mode_and_back():
    app=app_for_controls(result_fixture())
    app.number_input(key='ap_threshold').set_value(123.)
    app.button(key='ap_compute').click().run()
    app.radio(key='ap_mode').set_value('Bod v mapě').run()
    app.radio(key='ap_mode').set_value('Koridor RWY').run()
    assert not app.exception
    assert app.number_input(key='ap_threshold').value==123.


@pytest.mark.parametrize('bad_pattern',[None,'ssr','invalid_par'])
def test_unusable_pattern_shows_recovery_message_without_crashing(bad_pattern):
    from dataclasses import replace
    import radar_core as core
    from par_approach_ui import map_payload
    r=result_fixture()
    if bad_pattern=='ssr':
        r['antenna_pattern']=core.generic_ssr_pattern()
    elif bad_pattern=='invalid_par':
        r['antenna_pattern']=replace(r['antenna_pattern'],scan_mode='INVALID')
    else:
        r['antenna_pattern']=None
    app=app_for_controls(r)
    assert not app.exception
    assert app.warning
    assert all(b.key!='ap_compute' for b in app.button)
    assert map_payload({'ap_mode':'Bod v mapě',
        'ws_par_inspection':{'result':r,'record':{'state':'covered'}}},r)['inspection'] is None
