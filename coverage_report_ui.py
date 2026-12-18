"""Independent printable PDF export, shared by single-radar and ASR workspaces."""
import streamlit as st
import radar_core as core
from coverage_report import CoverageReportOptions, generate_coverage_report_pdf


def render_pdf_export(result, available_levels, default_levels, project_name,
                      *, additional_results=()):
    st.divider()
    st.markdown("#### COVERAGE MAPS · PDF · A4 na šířku")
    st.caption("Úvod ELDIS · přehled parametrů radarů · každá FL na vlastní velké mapě OpenStreetMap · "
               "jednotná modrá · vektorové krytí a text · podklad 300 DPI.")
    title = st.text_input("Název PDF / projektu", value=project_name, key="ws_report_title")
    if "ws_report_levels" in st.session_state:
        st.session_state["ws_report_levels"] = [x for x in st.session_state["ws_report_levels"]
                                                if x in available_levels]
    levels = st.multiselect("Hladiny PDF PSR [ft AMSL]" if additional_results else "Hladiny PDF [ft AMSL]", available_levels,
        default=[x for x in default_levels if x in available_levels],
        format_func=core.level_label, key="ws_report_levels")
    levels_by_mode = {result["config"].radar_mode: levels}
    for extra in additional_results:
        mode = extra["config"].radar_mode
        allowed = core.flight_levels_for(mode)
        levels_by_mode[mode] = st.multiselect(f"Hladiny PDF {mode} [ft AMSL]", allowed,
            default=list(allowed), format_func=core.level_label, key="ws_report_levels_"+mode)
    if additional_results:
        st.caption("ASR: nejprve mapy PSR, potom SSR. Každý radar má svůj dosah a vlastní krytí.")
    fingerprint = (title, tuple((mode, tuple(sorted(heights))) for mode, heights in levels_by_mode.items()), tuple(
        (id(r["terrain"]), id(r["lower"]), r["config"], repr(r.get("obstacles_signature")), r.get("completed_at"))
        for r in (result, *additional_results)))
    if st.session_state.get("ws_report_fingerprint") != fingerprint:
        st.session_state.pop("ws_report_pdf", None)
    if st.button("VYTVOŘIT COVERAGE MAPS · PDF", type="primary",
                 use_container_width=True, key="ws_report_generate", disabled=any(not x for x in levels_by_mode.values())):
        st.session_state.pop("ws_report_pdf", None)
        bar = st.progress(0., text="Připravuji PDF")
        try:
            data = generate_coverage_report_pdf(result, CoverageReportOptions(
                project_name=title, flight_levels_ft=levels, flight_levels_by_mode=levels_by_mode),
                additional_results=additional_results,
                progress=lambda done, total, message: bar.progress(done/total, text=message))
            st.session_state["ws_report_pdf"] = data
            st.session_state["ws_report_fingerprint"] = fingerprint
        except Exception as exc:
            st.error(f"PDF se nepodařilo vytvořit: {exc}")
    if st.session_state.get("ws_report_pdf"):
        st.download_button("STÁHNOUT COVERAGE MAPS · PDF", st.session_state["ws_report_pdf"],
            file_name="Coverage_Maps_A4.pdf", mime="application/pdf",
            use_container_width=True, key="ws_report_download")
