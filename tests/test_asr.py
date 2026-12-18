"""ASR must be two unchanged single-radar calculations, never a PSR alias."""
from dataclasses import replace
from io import BytesIO
import json
from zipfile import ZipFile
import numpy as np
import pytest
import radar_core as core


def psr_config(nm=60):
    return core.Config(lat=50.034, lon=15.781, antenna_agl=20.,
        range_km=nm*1.852, csc_range_km=nm*1.852, step_m=2000., az_step=5.,
        csc_enabled=True, target_m=3000*core.FT_TO_M)


def flat_loader(c):
    az, d = core.axes(c)
    terrain = np.full((len(az), len(d)), 100.)
    terrain[10:15, 8:10] = 900.
    terrain[25:28, 12:] = np.nan
    return terrain, 100., "synthetic terrain"


@pytest.mark.parametrize("nm", [60, 80, 100])
def test_asr_matches_both_standalone_solvers_at_all_standard_altitudes(nm):
    from asr import calculate_asr, components
    calls = []
    def loader(c):
        calls.append(c)
        return flat_loader(c)
    combined = calculate_asr(psr_config(nm), 32., loader)
    results = components(combined)
    assert tuple(results) == ("PSR", "SSR")
    assert len(calls) == 2
    assert results["PSR"]["config"].range_km == nm*1.852
    assert results["SSR"]["config"].range_km == 256*1.852
    assert results["PSR"]["antenna"] == 120.
    assert results["SSR"]["antenna"] == 132.
    for label, r in results.items():
        from ssr_custom import load_measured_ssr
        c = r["config"]
        expected = core.solve(c, *flat_loader(c)[:2],
            core.rl2000_dual_beam_pattern() if label == "PSR" else load_measured_ssr())
        for ft in core.flight_levels_for(c.radar_mode):
            np.testing.assert_array_equal(core.status_at_height(r, ft*core.FT_TO_M),
                                          core.status_at_height(expected, ft*core.FT_TO_M))
        assert r["distance"][-1] == pytest.approx(c.range_km*1000)
    assert np.isnan(results["SSR"]["status"]).any()


def test_failed_second_calculation_never_returns_partial_asr():
    from asr import calculate_asr
    c = psr_config()
    def load(config):
        if config.radar_mode == "SSR":
            raise ValueError("SSR DEM failed")
        return flat_loader(config)
    with pytest.raises(ValueError, match="SSR DEM failed"):
        calculate_asr(c, 30., load)


def test_psr_and_ssr_height_are_independent():
    from asr import calculate_asr, components
    a = components(calculate_asr(psr_config(), 25., flat_loader))
    b = components(calculate_asr(psr_config(), 40., flat_loader))
    np.testing.assert_array_equal(a["PSR"]["lower"], b["PSR"]["lower"])
    assert not np.array_equal(a["SSR"]["lower"], b["SSR"]["lower"], equal_nan=True)


def test_asr_uses_common_ground_elevation_from_psr_dem():
    from asr import calculate_asr, components
    def loader(c):
        terrain, ground, source = flat_loader(c)
        return terrain, ground if c.radar_mode == "RL-2000" else ground+7., source
    pair = components(calculate_asr(psr_config(), 30., loader))
    assert pair["PSR"]["site_height"] == pair["SSR"]["site_height"] == 100.
    assert pair["SSR"]["antenna"] == 130.


@pytest.mark.parametrize("active", ["PSR", "SSR"])
def test_project_roundtrip_preserves_both_radars_and_antenna_snapshots(active):
    from asr import calculate_asr, components, select_component
    from project_file import save_project, load_project
    r = select_component(calculate_asr(psr_config(), 30., flat_loader), active)
    blob = save_project(r, levels=[3000], obstacles=[])
    restored, meta = load_project(blob)
    assert core.RADAR_LABELS[restored["config"].radar_mode] == active
    assert meta["version"] == 2
    for label, original in components(r).items():
        loaded = components(restored)[label]
        assert loaded["config"] == original["config"]
        for key in ("terrain", "status", "lower", "upper", "distance", "az"):
            np.testing.assert_array_equal(loaded[key], original[key])
        for ft in (3000, 10000, 40000):
            np.testing.assert_array_equal(core.status_at_height(loaded, ft*.3048),
                                          core.status_at_height(original, ft*.3048))


def test_single_radar_project_stays_version_one():
    from project_file import save_project, load_project
    r = core.solve(psr_config(), *flat_loader(psr_config())[:2], core.rl2000_dual_beam_pattern())
    blob = save_project(r, levels=[3000], obstacles=[])
    assert load_project(blob)[1]["version"] == 1
    with ZipFile(BytesIO(blob)) as archive:
        assert set(archive.namelist()) == {"project.json", "calculation.npz"}


def test_measured_ssr_snapshot_keeps_gain_law_and_every_fl():
    from ssr_custom import load_measured_ssr, MeasuredSSRPattern
    from asr import calculate_asr, components
    from project_file import save_project, load_project
    original=calculate_asr(psr_config(),32.,flat_loader,ssr_pattern=load_measured_ssr())
    restored,_=load_project(save_project(original,levels=[3000],obstacles=[]))
    a,b=components(original)["SSR"],components(restored)["SSR"]
    assert isinstance(b["antenna_pattern"],MeasuredSSRPattern)
    angles=np.deg2rad(np.linspace(-4,60,1500))
    np.testing.assert_array_equal(a["antenna_pattern"].gain_db(angles),b["antenna_pattern"].gain_db(angles))
    for ft in core.flight_levels_for("SSR"):
        np.testing.assert_array_equal(core.status_at_height(a,ft*.3048),core.status_at_height(b,ft*.3048))


def test_legacy_named_ssr_txt_snapshot_restores_measured_interpolation():
    from antenna_snapshot import pack,unpack
    from ssr_custom import load_measured_ssr,MeasuredSSRPattern
    original=load_measured_ssr()
    meta,arrays=pack(original)
    meta['kind']='SSR'  # Version-one archives used the generic tag for this cut.
    restored=unpack(meta,arrays)
    assert isinstance(restored,MeasuredSSRPattern)
    angles=np.deg2rad(np.arange(-10.,60.,.13))
    np.testing.assert_array_equal(original.gain_db(angles),restored.gain_db(angles))


def test_obstacle_recompute_updates_both_radars_from_original_terrain():
    from asr import calculate_asr, components, recompute_pair
    original=calculate_asr(psr_config(),32.,flat_loader)
    obstacle=dict(kind="point",name="Mast",lat=50.05,lon=15.781,height_m=300.)
    updated=recompute_pair(original,[obstacle])
    for label,r in components(updated).items():
        assert r["obstacles"] == [obstacle]
        assert not components(original)[label]["obstacles"]
        np.testing.assert_array_equal(r["terrain"],components(original)[label]["terrain"])


def test_asr_rejects_mismatched_site_or_recursive_companion():
    from asr import calculate_asr, components, validate_pair
    r = calculate_asr(psr_config(), 30., flat_loader)
    other = r["asr_companion"]
    other["config"] = replace(other["config"], lat=49.)
    with pytest.raises(ValueError):
        validate_pair(r)
    other["config"] = replace(other["config"], lat=r["config"].lat)
    other["asr_companion"] = r
    with pytest.raises(ValueError):
        validate_pair(r)
