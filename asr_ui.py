"""Switch independent ASR results while retaining both models and map selections."""
import streamlit as st
import radar_core as core
from asr import components, select_component


def restore_settings(result, state):
    pair = components(result)
    psr, ssr = pair["PSR"]["config"], pair["SSR"]["config"]
    from antenna_snapshot import pack
    values=dict(ws_radar_ui_mode="ASR", ws_radar="RL-2000",
        ws_asr_channel=core.RADAR_LABELS[result["config"].radar_mode],
        ws_agl=psr.antenna_agl, ws_asr_ssr_agl=ssr.antenna_agl,
        ws_psr_nm=round(psr.range_km/core.NM_TO_KM), ws_beam=psr.beam_mode,
        ws_ssr_diagram="Measured SSR.txt" if pack(pair["SSR"]["antenna_pattern"])[0]["kind"]=="SSR_MEASURED" else "Generic Gaussian")
    state.update(values)
    from workspace_autosave import RADAR_FIELDS
    shadow={**dict(state.get("_radar_form_shadow") or {}),**values}
    state["_radar_form_shadow"]={key:value for key,value in shadow.items() if key in RADAR_FIELDS}


def switch_result(state):
    current = state["result"]
    before = core.RADAR_LABELS[current["config"].radar_mode]
    label = state["ws_asr_channel"]
    state["_asr_levels_"+before] = list(state.get("ws_levels", []))
    selected = select_component(current, label)
    state["result"] = selected
    allowed = core.flight_levels_for(selected["config"].radar_mode)
    state["ws_levels"] = [ft for ft in state.get("_asr_levels_"+label, allowed) if ft in allowed]
    state["ws_map_level"] = (state["ws_levels"] or allowed)[0]
    state["_persist_ws_map_level"] = state["ws_map_level"]
    state["geometry"] = {}
    for key in ("ws_snapshot_bytes", "ws_viewer_handoff", "ws_zip_ready", "ws_report_pdf",
                "ws_previous_result", "ws_before_geometry", "ws_coverage_kml_ready"):
        state.pop(key, None)
    state["ws_map_revision"] = state.get("ws_map_revision", 0)+1


def render_result_switch():
    r = st.session_state.get("result")
    if r is None or "asr_companion" not in r:
        return
    st.session_state["ws_asr_channel"] = core.RADAR_LABELS[r["config"].radar_mode]
    st.radio("ASR · zobrazený radar", ("PSR", "SSR"), horizontal=True,
        key="ws_asr_channel", on_change=lambda: switch_result(st.session_state))
    pair = components(r)
    st.caption(f"PSR {pair['PSR']['config'].range_km/core.NM_TO_KM:g} NM · "
               f"{pair['PSR']['config'].antenna_agl:g} m AGL / SSR 256 NM · "
               f"{pair['SSR']['config'].antenna_agl:g} m AGL")
