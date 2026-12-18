"""Printable atlas contract: actual model geometry, readable pages and one map per FL."""
from io import BytesIO

import numpy as np
import pytest
from pypdf import PdfReader
from pypdf.generic import ContentStream
from reportlab.lib.pagesizes import A4, landscape

import radar_core as core
import coverage_report as report


def result_fixture(mode="RL-2000", nm=60):
    c = core.Config(lat=50.034, lon=15.781, radar_mode=mode,
                    range_km=nm * core.NM_TO_KM, csc_range_km=nm * core.NM_TO_KM,
                    step_m=2000., az_step=5.,
                    csc_enabled=mode == "SSR")
    az, distance = core.axes(c)
    terrain = np.full((len(az), len(distance)), 100.)
    terrain[8:12, 12:15] = 1800.  # A genuine terrain shadow, not a cosmetic circle.
    terrain[30:32, 7:9] = np.nan
    pattern = core.generic_ssr_pattern() if mode == "SSR" else None
    r = core.solve(c, terrain, 100., pattern)
    r["source"] = "SYNTHETIC TEST TERRAIN"
    return r


@pytest.fixture
def basemap(monkeypatch):
    calls = []
    def load(config, options, viewport, **kwargs):
        calls.append((config, options, viewport))
        return dict(image=np.full((64, 96, 4), 255, dtype=np.uint8),
                    extent=viewport, attribution="© OpenStreetMap contributors")
    monkeypatch.setattr(report, "_report_basemap", load)
    # A full-page raster of an old chart must never replace PDF vector paths.
    def obsolete(*args, **kwargs):
        pytest.fail("PDF atlas must not rasterize export_map_image charts")
    monkeypatch.setattr(core, "export_map_image", obsolete)
    return calls


def generate(r, levels=(3000, 1000), **kwargs):
    data = report.generate_coverage_report_pdf(r, report.CoverageReportOptions(
        project_name="Test Site", flight_levels_ft=levels), **kwargs)
    return PdfReader(BytesIO(data))


def test_intro_then_large_landscape_map_per_fl(basemap):
    reader = generate(result_fixture(), (3000, 1000, 3000))
    assert len(reader.pages) == 5
    assert "COVERAGE MAPS" in reader.pages[0].extract_text()
    assert "Coverage Prediction" in reader.pages[1].extract_text()
    assert "Dataset" in reader.pages[2].extract_text()
    for page, level in zip(reader.pages[3:], ("FL 010", "FL 030")):
        assert tuple(map(float, page.mediabox[2:])) == pytest.approx(landscape(A4), abs=.01)
        text = page.extract_text()
        for expected in (level, "50.034000", "15.781000", "PSR", "60 NM", "OpenStreetMap"):
            assert expected in text
    assert len(basemap) == 1  # Same map extent and source shared by every FL.
    assert basemap[0][1].basemap == "OpenStreetMap"
    x, y, w, h = report.MAP_BOX
    assert w * h / np.prod(landscape(A4)) > .80
    xmin, xmax, ymin, ymax = basemap[0][2]
    assert (xmax-xmin)/(ymax-ymin) == pytest.approx(w/h)
    assert ymax == pytest.approx(60 * 1.852 * 1.04)


@pytest.mark.parametrize("mode,nm,label", [("RL-2000", 80, "PSR"),
    ("RL-2000", 100, "PSR"), ("SSR", 256, "SSR")])
def test_legend_uses_actual_stored_radar_and_range(basemap, mode, nm, label):
    page = generate(result_fixture(mode, nm), (5000,)).pages[3]
    assert label in page.extract_text()
    assert f"{nm} NM" in page.extract_text()
    assert "FL 050" in page.extract_text()
    assert basemap[0][2][3] == pytest.approx(nm * 1.852 * 1.04)


def coverage_paths(page, reader):
    """Recover actual vector fill rings and color from the exported PDF stream."""
    rgb, rings, current, paths = None, [], [], []
    for values, op in ContentStream(page.get_contents(), reader).operations:
        if op == b"rg":
            rgb = tuple(map(float, values))
        elif op == b"m":
            current = [tuple(map(float, values))]
        elif op == b"l":
            current.append(tuple(map(float, values)))
        elif op == b"h":
            rings.append(current)
            current = []
        elif op == b"B*":  # Even-odd vector fill preserves holes.
            if rings:
                paths.append((rgb, rings))
            rings = []
        elif op in (b"n", b"S", b"f", b"f*", b"B"):
            rings = []
    return paths


def test_pdf_contains_native_coverage_vectors_same_color_at_every_fl(basemap):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    r = result_fixture()
    reader = generate(r)
    xmin, xmax, ymin, ymax = basemap[0][2]
    x, y, w, h = report.MAP_BOX
    for page, ft in zip(reader.pages[3:], (1000, 3000)):
        paths = coverage_paths(page, reader)
        assert paths
        decoded = []
        for rgb, rings in paths:
            assert rgb == pytest.approx(report.COVERAGE_COLOR.rgb(), abs=1e-6)
            rings_m = [[((px-x)/w*(xmax-xmin)*1000+xmin*1000,
                         (py-y)/h*(ymax-ymin)*1000+ymin*1000)
                        for px, py in ring] for ring in rings]
            decoded.append(Polygon(rings_m[0], rings_m[1:]))
        actual = unary_union(decoded)
        expected = unary_union(core.coverage_polygons(r, core.status_at_height(r, ft*core.FT_TO_M)))
        assert actual.symmetric_difference(expected).area / expected.area < 1e-5


def test_empty_coverage_still_has_map_and_explicit_label(basemap):
    reader = generate(result_fixture(), (1000000,))
    assert "No coverage at this altitude" in reader.pages[3].extract_text()
    assert not coverage_paths(reader.pages[3], reader)


def test_progress_reaches_completion_after_every_fl(basemap):
    updates = []
    generate(result_fixture(), progress=lambda *args: updates.append(args))
    assert updates[0][0] == 0
    assert updates[-1][0] == updates[-1][1]
    assert all(a[0] <= b[0] for a, b in zip(updates, updates[1:]))


def test_failed_basemap_does_not_silently_create_report(monkeypatch):
    monkeypatch.setattr(report, "_report_basemap", lambda *a, **k: None)
    with pytest.raises(ValueError, match="podklad|basemap"):
        generate(result_fixture())


@pytest.mark.parametrize("levels", [(), (0,), (-100,), (float("nan"),), (3000.5,)])
def test_invalid_flight_levels_are_rejected_before_fetching_tiles(basemap, levels):
    with pytest.raises(ValueError):
        generate(result_fixture(), levels)
    assert not basemap


def test_asr_pdf_has_one_intro_then_independent_psr_and_ssr_catalogs(basemap):
    options = report.CoverageReportOptions(flight_levels_by_mode={
        "RL-2000": (300, 1000), "SSR": (2000, 66000)})
    data = report.generate_coverage_report_pdf(result_fixture(), options,
        additional_results=(result_fixture("SSR", 256),))
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == 7
    for page, mode, nm, fl in zip(reader.pages[3:], ("PSR", "PSR", "SSR", "SSR"),
                                 (60, 60, 256, 256), ("003", "010", "020", "660")):
        text = page.extract_text()
        assert mode in text and f"{nm} NM" in text and f"FL {fl}" in text
    assert len(basemap) == 2


def test_osm_is_warped_at_print_size_and_opaque(monkeypatch):
    calls = []
    def tile(z, x, y, provider):
        calls.append(provider)
        data = np.full((256, 256, 4), 255, dtype=np.uint8)
        data[:, :, 0] = 100
        return data
    monkeypatch.setattr(core, "fetch_map_tile", tile)
    r = result_fixture()
    base = report._report_basemap(r["config"], report.CoverageReportOptions(), report.report_viewport(r))
    h, w, _ = base["image"].shape
    assert w/report.MAP_BOX[2]*72 >= 300
    assert h/report.MAP_BOX[3]*72 >= 300
    assert np.all(base["image"][..., 3] == 255)
    assert calls and set(calls) == {"OpenStreetMap"} and len(calls) <= 196
