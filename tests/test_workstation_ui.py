"""Regression guard for the integrated workstation redesign."""
import unittest
from pathlib import Path

from workspace_theme import header, COMMON_CSS
from viewer_export import render_print
from viewer_workspace_file import make_workspace, load_workspace


class WorkstationTests(unittest.TestCase):
    def test_escaped_project_title(self):
        markup=header("EDITOR",'<script>alert(1)</script>',"READY")
        self.assertIn("COVERAGEDIAGRAMS",markup)
        self.assertNotIn("<script>",markup)
        self.assertIn("&lt;script&gt;",markup)
        self.assertIn("cd-app-header",markup)
        self.assertIn("cd-navy",COMMON_CSS)

    def test_print_requires_visible_data(self):
        with self.assertRaisesRegex(ValueError,"viditelnou vrstvu"):
            render_print({},{},"Empty",fmt="png",dpi=500)

    def test_print_rejects_bad_format(self):
        with self.assertRaises(ValueError):
            render_print({},{},"Empty",fmt="svg",dpi=500)

    def test_radar_selection_retains_confirmed_site(self):
        from streamlit.testing.v1 import AppTest
        app=AppTest.from_file(str(Path(__file__).parents[1]/'streamlit_app.py'),default_timeout=60).run()
        app.button(key='cd_rail_RADAR').click().run()
        app.button(key='ws_radar_button_PSR').click().run()
        app.text_input(key='ws_sidebar_lat_input').set_value('50.0')
        app.text_input(key='ws_sidebar_lon_input').set_value('15.0').run()
        app.button(key='ws_save_site_sidebar').click().run()
        for mode in ('SSR','PAR','PSR'):
            app.button(key='ws_radar_button_'+mode).click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state['ws_radar_site'],[50.,15.])
            self.assertEqual(app.session_state['ws_radar_ui_mode'],mode)

    def test_antenna_plot_uses_engine_channels(self):
        import radar_core as core
        import numpy as np
        from antenna_workspace_preview import antenna_figure
        config=core.Config(lat=50.0,lon=15.0,antenna_agl=20.0,
                           radar_mode="RL-2000",range_km=100.0,
                           min_elev=-1.0,max_elev=45.0)
        pattern=core.rl2000_dual_beam_pattern()
        fig,provenance,note=antenna_figure(config,pattern)
        self.assertEqual(len(fig.data),2)
        self.assertIn("LOW",fig.data[0].name)
        self.assertIn("HIGH",fig.data[1].name)
        self.assertIn("typical",provenance.lower())
        self.assertIn("not site-calibrated",note)
        self.assertTrue(np.isfinite(fig.data[0].y).any())

    def test_viewer_inspector_is_explicitly_applied(self):
        from pathlib import Path
        text=Path(__file__).resolve().parents[1].joinpath(
            "coverage_viewer.py").read_text(encoding="utf-8")
        self.assertIn('with st.form("viewer_style_editor"',text)
        self.assertIn('st.form_submit_button("POUŽÍT STYL"',text)
        self.assertIn('"Cyan · #5DCDF4"',text)
        self.assertNotIn('key="viewer_preset_"',text)
        self.assertIn('[data-baseweb="popover"] [role="option"]',text)

    def test_viewer_route_renders_fullscreen_html(self):
        from streamlit.testing.v1 import AppTest
        app=AppTest.from_file(str(Path(__file__).parents[1]/'streamlit_app.py'),default_timeout=60)
        app.query_params['viewer']='1'
        app.run()
        self.assertFalse(app.exception)
        frames=app.get('iframe')
        self.assertTrue(any('id="map"' in f.proto.srcdoc for f in frames))

    def test_unchanged_viewer_map_reuses_serialized_html(self):
        from unittest.mock import patch
        import coverage_viewer as viewer
        import folium
        from types import SimpleNamespace
        with patch.object(viewer,'st',SimpleNamespace(session_state={})):
            m=folium.Map(location=[50,15])
            first=viewer._cached_map_html(m)
            self.assertIs(first,viewer._cached_map_html(m))
            other=folium.Map(location=[51,16])
            self.assertNotEqual(first,viewer._cached_map_html(other))

    def test_viewer_layout_roundtrip(self):
        layers={"FL 030":[{"type":"Feature","properties":{"name":"FL"},
                "geometry":{"type":"Point","coordinates":[15.0,50.0]}}]}
        styles={"FL 030":{"show":True,"color":"#63c9ef","opacity":.5,"width":2.}}
        settings={"viewer_mode":"3D TERÉN / HYPSOMETRIE",
                  "viewer_map_title":"RADAR TEST"}
        blob=make_workspace(layers,styles,settings)
        actual_layers,actual_styles,actual_settings=load_workspace(blob)
        self.assertEqual(layers,actual_layers)
        self.assertEqual(styles,actual_styles)
        self.assertEqual(settings,actual_settings)

    def test_render_vector_pdf(self):
        features={"Test / RWY":[{"type":"Feature",
            "properties":{"name":"Test runway"},
            "geometry":{"type":"LineString","coordinates":[[15.,50.],[15.02,50.01]]}}]}
        style={"Test / RWY":{"show":True,"color":"#63c9ef","opacity":.8,"width":2.}}
        blob=render_print(features,style,"Airport test",fmt="pdf",dpi=500,night=True)
        self.assertTrue(blob.startswith(b"%PDF"))
        self.assertGreater(len(blob),4000)


if __name__=="__main__":
    unittest.main()
