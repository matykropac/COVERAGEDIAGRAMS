from dataclasses import replace
import json
import numpy as np
import pytest
from pyproj import Geod
import radar_core as core
from airport_geometry import airport_runways
from obstacles import apply_obstacles

GEOD=Geod(ellps='WGS84')


def result_fixture(bearing=0., terrain=None):
    c=core.Config(lat=50.,lon=15.,radar_mode='PAR-NG',range_km=40.,
        csc_range_km=40.,step_m=250.,az_step=1.,bearing_deg=bearing,
        min_elev=-1.,max_elev=14.,target_m=3000*core.FT_TO_M,csc_enabled=True)
    az,d=core.axes(c)
    ground=np.full((len(az),len(d)),100.) if terrain is None else terrain
    return core.solve(c,ground,100.,core.builtin_par_pattern())


def runway_fixture():
    return airport_runways('TEST',[dict(airport_ident='TEST',id='1',closed='0',
        le_ident='18',he_ident='36',le_latitude_deg='50.01',le_longitude_deg='15',
        he_latitude_deg='49.99',he_longitude_deg='15',le_displaced_threshold_ft='100')])[0]


def point(result,az,distance):
    lon,lat,_=GEOD.fwd(result['config'].lon,result['config'].lat,az,distance)
    return lat,lon


@pytest.mark.parametrize('bearing',[0.,351.44,180.])
def test_native_point_diagnostics_match_shared_channel_engine(bearing):
    from par_inspector import sample_points
    r=result_fixture(bearing)
    indices=np.array([0,5,15,29,30]);ranges=np.array([3,40,70,100,159])
    lon,lat,_=GEOD.fwd(np.full(5,15.),np.full(5,50.),r['az'][indices],r['distance'][ranges])
    for height in (200.,914.4,2743.2):
        actual=sample_points(r,lat,lon,height)
        expected=core.par_channel_status_at_height(r,height)
        for channel in ('az','el','both'):
            np.testing.assert_array_equal(actual[channel],expected[channel][indices,ranges])
        assert np.max(actual['sampling_offset_m'])<1e-5


def test_inspector_keeps_unknown_outside_and_terrain_shadow_separate():
    from par_inspector import inspect_point
    r=result_fixture();terrain=r['terrain'].copy()
    terrain[15,3]=1500.;terrain[16,3]=np.nan
    r=result_fixture(terrain=terrain)
    blocked=inspect_point(r,*point(r,0.,5000.),914.4)
    assert blocked['state']=='blocked'
    assert blocked['blocker']['kind']=='terrain'
    assert blocked['clearance_m']<0
    unknown=inspect_point(r,*point(r,1.,5000.),914.4)
    assert unknown['state']=='unknown' and unknown['az_margin_db'] is None
    for az,d in ((20.,5000.),(0.,41000.),(0.,0.)):
        assert inspect_point(r,*point(r,az,d),914.4)['state']=='outside'
    json.dumps([blocked,unknown],allow_nan=False)


def test_point_names_actual_obstacle_and_exposes_native_sampling():
    from par_inspector import inspect_point
    r=result_fixture()
    lat,lon=point(r,0.,1000.)
    apply_obstacles(r,[dict(kind='point',name='Test mast',lat=lat,lon=lon,height_m=1000.)])
    info=inspect_point(r,*point(r,.2,5100.),914.4)
    assert info['state']=='blocked' and info['blocker']['name']=='Test mast'
    assert info['sampling_offset_m']>90


def test_polygon_obstacle_diagnosis_matches_applied_horizon_and_corridor():
    from par_inspector import inspect_point
    from par_approach import analyze_approach
    r=result_fixture()
    apply_obstacles(r,[dict(kind='polygon',name='Hangar area',height_m=1000.,
        coordinates=[[50.008,14.999],[50.012,14.999],[50.012,15.001],[50.008,15.001]])])
    info=inspect_point(r,*point(r,0.,5000.),914.4)
    assert info['state']=='blocked' and info['blocker']['name']=='Hangar area'
    assert info['blocker']['angle_deg']==pytest.approx(
        np.rad2deg(r['horizon'][info['index'],info['range_index']]))
    outside=inspect_point(r,*point(r,10.,5000.),914.4)
    assert outside['blocker']['kind']=='terrain'
    analysis=analyze_approach(r,runway_fixture(),0,threshold_amsl_m=100.,length_km=5.)
    assert any(p['blocker'] and p['blocker']['name']=='Hangar area' for p in analysis['centerline'])
    assert info['sampled_distance_m']==5000.


@pytest.mark.parametrize('end,north',[(0,True),(1,False)])
def test_corridor_respects_selected_displaced_threshold_and_altitude_law(end,north):
    from par_approach import analyze_approach
    rw=runway_fixture();r=result_fixture(0. if north else 180.)
    a=analyze_approach(r,rw,end,threshold_amsl_m=100.,length_km=10.,width_m=1000.)
    points=a['centerline']
    assert points[0]['lat']==pytest.approx(rw['thresholds'][end][0])
    assert (points[-1]['lat']>points[0]['lat'])==north
    assert points[0]['height_m']==115.
    assert points[-1]['height_m']==pytest.approx(115.+10000*np.tan(np.deg2rad(3.)))
    assert len(points)==101 and len(a['samples'])==909
    last=a['samples'][-9:]
    assert GEOD.inv(last[0]['lon'],last[0]['lat'],last[-1]['lon'],last[-1]['lat'])[2]==pytest.approx(1000.,abs=.05)
    assert sum(a['summary'].values())==len(a['samples'])
    json.dumps(a,allow_nan=False)


@pytest.mark.parametrize('changes',[
    {'threshold_amsl_m':None},{'glide_deg':float('nan')},
    {'glide_deg':0.},{'width_m':-1.},{'length_km':1000.},{'crossing_m':-1.}])
def test_corridor_rejects_invalid_or_unbounded_settings(changes):
    from par_approach import analyze_approach
    kwargs={'threshold_amsl_m':100.,**changes}
    with pytest.raises(ValueError):
        analyze_approach(result_fixture(),runway_fixture(),0,**kwargs)


def test_static_az_cannot_claim_joint_approach_coverage():
    from par_approach import analyze_approach
    from par_inspector import inspect_point
    r=result_fixture()
    r['antenna_pattern']=replace(r['antenna_pattern'],scan_mode='FIXED_3D',channel_mode='AZ')
    with pytest.raises(ValueError,match='EL'):
        analyze_approach(r,runway_fixture(),0,threshold_amsl_m=100.)
    info=inspect_point(r,*point(r,0.,5000.),914.4)
    assert info['el_state']=='unavailable' and info['el_margin_db'] is None
