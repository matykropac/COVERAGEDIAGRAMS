"""Regression guards for VIEWER editing and fixed AMSL engineering inputs.

The browser interaction itself still needs an end-to-end browser runner;
these checks guard the source-level contracts while Python CI is running.
"""
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]


def test_viewer_has_dedicated_layer_properties_drawer():
    src=(ROOT/"viewer_fullscreen.py").read_text(encoding="utf-8")
    assert "function openLayerProperties(name)" in src
    assert "function closeLayerProperties()" in src
    assert 'className="layer-properties"' in src
    assert 'ed.className="layer-editor"' not in src
    assert 'host.append(drawer)' in src
    assert 'o.geo.setStyle(styleOf(o))' in src
    assert 'data.styles[o.name]=o.style' in src
    for key in ("color","opacity","strokeOpacity","width","radius","dash"):
        assert re.search(r'control\([^\n]*"'+key+r'"',src),key


def test_site_cannot_be_inferred_from_old_default_coordinates():
    src=(ROOT/"map_workspace.py").read_text(encoding="utf-8")
    assert 'def _current_radar_site():' in src
    assert 'st.session_state["ws_radar_site"]=[lat,lon]' in src
    assert 'if _current_radar_site() is None:' in src
    assert '"radar":({"lat":site[0],"lon":site[1]' in src
    assert 'st.session_state["_radar_active_step"]="ANTÉNA"' in src
    assert 'st.session_state["ws_reopen_radar_dialog"]=True' in src


def test_config_keeps_amsl_even_with_legacy_agl_session():
    from streamlit.testing.v1 import AppTest
    app=AppTest.from_string('import streamlit as st\nfrom map_workspace import _cfg\nst.session_state.update(ws_reference="AGL",ws_par_level_reference="AGL",ws_target_ft=3000)\nc=_cfg()\nst.json({"reference":c.reference,"height":c.target_m})\n').run()
    import json
    config=json.loads(app.json[0].value)
    assert config['reference']=='AMSL'
    assert abs(config['height']-914.4)<1e-9


def test_sidebar_and_dialog_coordinates_have_disjoint_streamlit_keys():
    src=(ROOT/"map_workspace.py").read_text(encoding="utf-8")
    assert 'st.text_input("Latitude · WGS84",key="ws_site_lat_input"' in src
    assert 'st.text_input("Longitude · WGS84",key="ws_site_lon_input"' in src
    assert 'st.text_input("LAT · WGS84",key="ws_sidebar_lat_input"' in src
    assert 'st.text_input("LON · WGS84",key="ws_sidebar_lon_input"' in src
    assert '_ws_sidebar_site_signature' in src
    assert 'st.session_state["ws_radar_site"]=[lat,lon]' in src
    assert 'st.session_state["ws_sidebar_lat_input"].replace(",",".")' in src
    assert 'st.session_state["ws_sidebar_lon_input"].replace(",",".")' in src
    # Never use a dialog widget key twice when a modal is open over the sidebar.
    assert src.count('st.text_input("LAT · WGS84",key="ws_site_lat_input"')==0
    assert src.count('st.text_input("LON · WGS84",key="ws_site_lon_input"')==0
