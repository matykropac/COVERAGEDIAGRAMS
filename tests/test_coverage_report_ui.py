import numpy as np
from streamlit.testing.v1 import AppTest
from pypdf import PdfReader
from io import BytesIO
import coverage_report as report
from asr import calculate_asr
from test_asr import psr_config, flat_loader


def test_asr_pdf_download_survives_rerun_and_invalidates_changed_levels(monkeypatch):
    monkeypatch.setattr(report, "_report_basemap", lambda c,o,v,**k: dict(
        image=np.full((64,96,4),255,dtype=np.uint8),extent=v))
    app = AppTest.from_string('''
import streamlit as st
import radar_core as core
from asr import components
from coverage_report_ui import render_pdf_export
pair=components(st.session_state['result'])
render_pdf_export(pair['PSR'],core.flight_levels_for('RL-2000'),[1000],
                  'ASR test',additional_results=(pair['SSR'],))
''', default_timeout=30)
    app.session_state["result"] = calculate_asr(psr_config(),32.,flat_loader)
    app.run()
    assert not app.exception
    app.multiselect(key="ws_report_levels_SSR").set_value([66000]).run()
    app.button(key="ws_report_generate").click().run()
    assert not app.exception and not app.error
    data = app.session_state["ws_report_pdf"]
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == 5
    assert "FL 010" in reader.pages[3].extract_text()
    assert "FL 660" in reader.pages[4].extract_text()
    app.run()
    assert app.session_state["ws_report_pdf"] == data
    app.multiselect(key="ws_report_levels").set_value([3000]).run()
    assert "ws_report_pdf" not in app.session_state
    assert not app.exception


def test_basemap_failure_removes_previous_download(monkeypatch):
    monkeypatch.setattr(report,"_report_basemap",lambda *a,**k:None)
    app=AppTest.from_string('''
import streamlit as st
from coverage_report_ui import render_pdf_export
render_pdf_export(st.session_state['result'],[1000],[1000],'Test')
''',default_timeout=30)
    app.session_state['result']=calculate_asr(psr_config(),32.,flat_loader)
    app.run()
    app.button(key="ws_report_generate").click().run()
    assert not app.exception and app.error
    assert "ws_report_pdf" not in app.session_state
