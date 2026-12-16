"""Numerical regression for the real embedded PAR pattern, before GIS rendering.

The operational beam schedule is unknown. CONTINUOUS is an explicitly ideal
tracking envelope; TRACKING preserves the legacy discrete schedule scenario.
"""
from dataclasses import replace
import numpy as np
import pytest
import radar_core as core
import par_scan_engine as scan
from antenna_snapshot import pack, unpack


def test_default_envelope_has_no_command_grid_scalloping():
    p = core.builtin_par_pattern()
    az = np.arange(-3., 3.001, .01)
    factors, _ = p.channel_range_factors(np.deg2rad(2.), az, -1.)
    # No steering loss: same source elevation, same continuous boresight gain.
    assert np.ptp(factors) < 1e-12
    np.testing.assert_allclose(factors, 10**(-1.2079/20), atol=1e-8)
    fine = replace(p, az_beam_step_deg=.05, el_beam_step_deg=.05)
    np.testing.assert_allclose(fine.channel_range_factors(np.deg2rad(2.), az, -1.)[0], factors)


@pytest.mark.parametrize('step', [.05, .3, .65])
def test_fast_preserves_direct_discrete_response_between_lut_nodes(step):
    p = replace(core.builtin_par_pattern(), scan_mode='TRACKING',
                az_beam_step_deg=step, el_beam_step_deg=min(step,.65))
    az = np.array([-.147, -.027, .017, .149, .253, 14.999, 15.001])
    elevation = np.deg2rad(np.array([2.037, 3.013, 8.071, 13.999, 14.001, -.999, -1.001]))
    direct = scan.channel_factors(replace(p, coverage_mode='ENGINEERING'), elevation, az)
    fast = scan.channel_factors(replace(p, coverage_mode='FAST'), elevation, az)
    for a,b in zip(fast,direct):
        np.testing.assert_allclose(a,b,rtol=1e-12,atol=1e-12)


def test_continuous_reference_and_explicit_sector_limits():
    p = replace(core.builtin_par_pattern(), scan_mode='CONTINUOUS',
                steering_loss_db_per_deg=.2)
    az,el = p.channel_range_factors(np.deg2rad(np.array([2.,2.,14.001,-1.001])),
                                    np.array([0.,10.,0.,0.]), -1.)
    assert az[1]/az[0] == pytest.approx(10**(-2/20))
    assert el[0] == pytest.approx(10**(-.4/20))
    assert el[2] <= 1e-10 and el[3] <= 1e-10
    a,e = p.channel_range_factors(np.deg2rad(2.), np.array([-15.001,15.001]))
    assert np.all(a <= 1e-10) and np.all(e <= 1e-10)


def test_continuous_and_legacy_scan_modes_roundtrip_without_switching():
    for mode in ('CONTINUOUS','TRACKING'):
        p = replace(core.builtin_par_pattern(),scan_mode=mode)
        meta, arrays = pack(p)
        restored = unpack(meta,arrays)
        assert restored.scan_mode == mode
        a = p.channel_range_factors(np.deg2rad(3.017), .127)
        b = restored.channel_range_factors(np.deg2rad(3.017), .127)
        np.testing.assert_array_equal(a,b)


def test_snapshot_without_scan_mode_keeps_legacy_schedule():
    meta, arrays = pack(core.builtin_par_pattern())
    meta.pop('scan_mode')
    assert unpack(meta, arrays).scan_mode == 'TRACKING'


@pytest.mark.parametrize('mode,channel', [('CONTINUOUS','BOTH'),('TRACKING','AZ'),('FIXED_3D','AZ')])
def test_project_ui_uses_actual_saved_antenna_not_current_defaults(mode,channel):
    from types import SimpleNamespace
    from unittest.mock import patch
    from project_file import save_project
    import map_workspace as ws
    p = replace(core.builtin_par_pattern(), scan_mode=mode, channel_mode=channel,
                steering_loss_db_per_deg=.17, sector_edge_loss_db=3.)
    p = replace(p, gains_db=p.gains_db-3., gain_grid_db=p.gain_grid_db-3.)
    c = core.Config(radar_mode='PAR-NG',range_km=40,csc_range_km=40,
                    step_m=1000.,az_step=1.,min_elev=-1.,max_elev=14.,csc_enabled=True)
    az,d = core.axes(c)
    result = core.solve(c,np.zeros((len(az),len(d))),0.,p)
    blob = save_project(result,levels=[3000],obstacles=[])
    state = {}
    with patch.object(ws,'st',SimpleNamespace(session_state=state)):
        ws._open_cdproj(blob)
        loaded=state['result']
        assert loaded['antenna_pattern'].scan_mode == mode
        assert loaded['antenna_pattern'].channel_mode == channel
        np.testing.assert_array_equal(loaded['antenna_pattern'].gain_grid_db,p.gain_grid_db)
        np.testing.assert_array_equal(loaded['status'],result['status'])
        assert ws._par_model_metadata() == ws._par_pattern_metadata(p)
        np.testing.assert_array_equal(ws._pattern(c).gain_grid_db,p.gain_grid_db)


def test_legacy_project_does_not_inherit_other_projects_custom_antenna():
    from types import SimpleNamespace
    from unittest.mock import patch
    from project_file import save_project
    import map_workspace as ws
    p=core.builtin_par_pattern()
    c=core.Config(radar_mode='PAR-NG',range_km=40,csc_range_km=40,
                  step_m=1000.,az_step=1.,csc_enabled=True)
    az,d=core.axes(c)
    result=core.solve(c,np.zeros((len(az),len(d))),0.,p)
    blob=save_project(dict(result,antenna_pattern=None),levels=[3000],obstacles=[])
    custom=replace(p,gains_db=p.gains_db-20.,gain_grid_db=p.gain_grid_db-20.)
    state={'result':dict(result,antenna_pattern=custom)}
    with patch.object(ws,'st',SimpleNamespace(session_state=state)):
        ws._open_cdproj(blob)
    loaded=state['result']['antenna_pattern']
    assert loaded.scan_mode=='TRACKING' and loaded.channel_mode=='AZ'
    np.testing.assert_array_equal(loaded.gain_grid_db,p.gain_grid_db)


def test_non_par_project_does_not_activate_legacy_par_defaults():
    from types import SimpleNamespace
    from unittest.mock import patch
    from project_file import save_project
    import map_workspace as ws
    c=core.Config(range_km=40,csc_range_km=40,step_m=2000.,az_step=5.)
    az,d=core.axes(c)
    result=core.solve(c,np.zeros((len(az),len(d))),0.)
    blob=save_project(result,levels=[3000],obstacles=[])
    with patch.object(ws,'st',SimpleNamespace(session_state={})):
        ws._open_cdproj(blob)
        assert ws._par_model_metadata()['scan_mode']=='CONTINUOUS'
        assert ws._par_model_metadata()['channel_mode']=='BOTH'


@pytest.mark.parametrize('level_ft', [2000,4000,6000,9000])
def test_flat_dem_native_masks_do_not_grow_azimuth_teeth(level_ft):
    p = replace(core.builtin_par_pattern(), scan_mode='CONTINUOUS',sector_edge_loss_db=0.)
    c = core.Config(radar_mode='PAR-NG',range_km=40,csc_range_km=40,
                    bearing_deg=351.44,step_m=25.,az_step=.25,
                    min_elev=-1.,max_elev=14.,antenna_tilt_deg=-1.,csc_enabled=True)
    az,d = core.axes(c)
    result=core.solve(c,np.zeros((len(az),len(d))),0.,p)
    mask=core.status_at_height(result,level_ft*.3048)
    assert np.any(mask==1), 'fixture must contain real coverage'
    # On a flat rotationally invariant input, every raw radial must agree.
    np.testing.assert_array_equal(mask,np.broadcast_to(mask[len(az)//2],mask.shape))
    polys=core.coverage_polygons(result,mask)
    assert polys and all(poly.is_valid for poly in polys)


def test_ridge_shadow_and_unknown_dem_survive_continuous_envelope():
    p=replace(core.builtin_par_pattern(),scan_mode='CONTINUOUS',sector_edge_loss_db=0.)
    c=core.Config(radar_mode='PAR-NG',range_km=40,csc_range_km=40,
                  step_m=250.,az_step=.25,min_elev=-1.,max_elev=14.,csc_enabled=True)
    az,d=core.axes(c);terrain=np.zeros((len(az),len(d)))
    base=core.solve(c,terrain,0.,p)
    terrain[60,19]=1500. # 1.5 km ridge at 5 km, directly north
    terrain[61,19]=np.nan
    changed=core.solve(c,terrain,0.,p)
    a=core.status_at_height(base,914.4);b=core.status_at_height(changed,914.4)
    assert a[60,79]==1 and b[60,79]==0 # 3,000 ft target at 20 km
    assert np.isnan(b[61,19:]).all()
    np.testing.assert_array_equal(a[0],b[0])


def test_export_area_converges_with_polar_resolution():
    p=replace(core.builtin_par_pattern(),scan_mode='CONTINUOUS')
    areas=[]
    for az_step,step_m in ((.25,100.),(.125,50.),(.0625,25.)):
        c=core.Config(radar_mode='PAR-NG',range_km=40,csc_range_km=40,
                      step_m=step_m,az_step=az_step,min_elev=-1.,max_elev=14.,
                      antenna_tilt_deg=-1.,csc_enabled=True)
        az,d=core.axes(c)
        result=core.solve(c,np.zeros((len(az),len(d))),0.,p)
        polys=core.coverage_polygons(result,core.status_at_height(result,6000*.3048))
        areas.append(sum(g.area for g in polys))
    assert areas[-1] > 1e6
    assert abs(areas[0]/areas[-1]-1)<.01
    assert abs(areas[1]/areas[-1]-1)<.005
