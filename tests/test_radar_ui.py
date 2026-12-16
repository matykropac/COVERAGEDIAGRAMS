"""Configuration assembled by the current workspace feeds the shared solver."""
from streamlit.testing.v1 import AppTest
import pytest
import radar_core as core

@pytest.mark.parametrize('mode,radius', [('SSR',474.112),('PAR-NG',40.),('RL-2000',185.2)])
def test_workspace_config_and_pattern_compute_all_radar_modes(mode,radius):
    script='''
import streamlit as st
import numpy as np
import radar_core as core
from map_workspace import _cfg,_pattern
st.session_state.update(ws_radar=MODE,ws_radar_site=[50.,15.],ws_target_ft=3000,
                        ws_step=2000,ws_azstep=5.,ws_psr_nm=100)
c=_cfg();pattern=_pattern(c)
az,d=core.axes(c)
st.session_state['computed']=core.solve(c,np.zeros((len(az),len(d))),0.,pattern)
'''.replace('MODE',repr(mode))
    app=AppTest.from_string(script,default_timeout=30).run()
    assert not app.exception
    result=app.session_state['computed']
    assert result['config'].range_km==pytest.approx(radius)
    assert result['config'].reference=='AMSL'
    assert result['config'].antenna_tilt_deg==-1.
    assert result['known'].all()
    assert result['status'].shape==result['terrain'].shape
    assert (result['status']==1).any()
    if mode=='PAR-NG':
        assert result['antenna_pattern'].scan_mode=='CONTINUOUS'
        assert result['antenna_pattern'].channel_mode=='BOTH'


def test_restored_static_par_mode_survives_unrelated_widget_rerun():
    app=AppTest.from_string('''
import streamlit as st
from map_workspace import _radar_settings_body
if 'initialized' not in st.session_state:
    st.session_state.update(initialized=True,ws_radar='PAR-NG',
        ws_radar_site=[50.,15.],_radar_active_step='CÍL / FL',
        ws_par_scan_mode='FIXED_3D',ws_par_channels='AZ')
_radar_settings_body('PAR')
''',default_timeout=30).run()
    app.number_input(key='ws_par_scan_loss').set_value(.2).run()
    assert not app.exception
    assert app.session_state['ws_par_scan_mode']=='FIXED_3D'
    assert app.session_state['ws_par_channels']=='AZ'
    assert 'Statický diagram AZ' in app.selectbox(key='ws_par_scan_mode').options[-1]
