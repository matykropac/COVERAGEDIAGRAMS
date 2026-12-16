"""Sample an editable sloping approach surface, not a certified flight procedure."""
import math
import numpy as np
import radar_core as core
from pyproj import Geod
from airport_geometry import _validate_point
from par_inspector import sample_points, point_records
from coverage_diagnostics import limiting_object

GEOD=Geod(ellps='WGS84')
COLORS={'covered':'#37c9a0','blocked':'#ef6c72','unknown':'#e5b552',
        'outside':'#8796aa','unavailable':'#8796aa'}


def validate_settings(*,threshold_amsl_m,glide_deg=3.,crossing_m=15.,length_km=20.,width_m=1000.):
    settings=dict(threshold_amsl_m=threshold_amsl_m,glide_deg=glide_deg,
                  crossing_m=crossing_m,length_km=length_km,width_m=width_m)
    limits={'threshold_amsl_m':(-500,9000),'glide_deg':(.1,10.),
            'crossing_m':(0,200),'length_km':(.1,40.),'width_m':(10,10000.)}
    for key,value in settings.items():
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not limits[key][0]<=value<=limits[key][1]:
            raise ValueError(f'Neplatná hodnota {key}; očekáváno {limits[key]}.')
    return {k:float(v) for k,v in settings.items()}


def analyze_approach(result,runway,end,**settings):
    cfg=validate_settings(**settings)
    if isinstance(end,bool) or end not in (0,1):
        raise ValueError('Vyber práh RWY 0 nebo 1.')
    threshold=runway['thresholds'][end];opposite=runway['thresholds'][1-end]
    _validate_point(threshold);_validate_point(opposite)
    inbound,_,runway_length=GEOD.inv(threshold[1],threshold[0],opposite[1],opposite[0])
    if not 10<=runway_length<=10000:
        raise ValueError('Neplatná vzdálenost mezi prahy RWY.')
    if result['antenna_pattern'].scan_mode=='FIXED_3D':
        raise ValueError('Statický diagram AZ neobsahuje doložený sken EL pro společný koridor.')
    along=np.linspace(0,cfg['length_km']*1000,int(np.ceil(cfg['length_km']*10))+1)
    lateral=np.linspace(-cfg['width_m']/2,cfg['width_m']/2,9)
    center_lon,center_lat,back=GEOD.fwd(np.full(along.shape,threshold[1]),
        np.full(along.shape,threshold[0]),np.full(along.shape,inbound+180),along)
    shape=(len(along),len(lateral))
    lon,lat,_=GEOD.fwd(np.repeat(center_lon,9),np.repeat(center_lat,9),
        np.repeat(back-90,9),np.tile(lateral,len(along)))
    heights=cfg['threshold_amsl_m']+cfg['crossing_m']+along*np.tan(np.deg2rad(cfg['glide_deg']))
    samples=sample_points(result,lat,lon,np.repeat(heights,9))
    records=point_records(result,samples)
    for n,rec in enumerate(records):
        station,track=divmod(n,9)
        rec.update(along_m=float(along[station]),lateral_m=float(lateral[track]),state=rec['both_state'])
    center=[]
    for row in range(len(along)):
        rec=dict(records[row*9+4])
        if rec['known']:
            rec['blocker']=limiting_object(result,rec['index'],rec['range_index'])
        center.append(rec)
    features=[]
    # Each quad carries the conservative classification of its four sampled corners.
    # Interior coverage is not proven; the UI and manifest name this sampling rule.
    rank={'covered':0,'blocked':1,'unknown':2,'outside':3,'unavailable':4}
    for row in range(shape[0]-1):
        for col in range(8):
            corners=[records[row*9+col],records[row*9+col+1],
                     records[(row+1)*9+col+1],records[(row+1)*9+col]]
            state=max((p['state'] for p in corners),key=rank.get)
            coords=[[p['lon'],p['lat']] for p in corners]
            coords.append(coords[0])
            features.append(dict(type='Feature',properties=dict(state=state,
                color=COLORS[state],station=row),geometry=dict(type='Polygon',coordinates=[coords])))
    return dict(parameters={**cfg,'runway_key':str(runway['key']),
        'runway_label':str(runway['ends'][end]['ident']),'end':end,
        'threshold':list(threshold),'inbound_true_deg':float(inbound%360),
        'runway_source':str(runway.get('source','unknown')),
        'verified_aip':bool(runway.get('verified_aip',False)),
        'station_step_m':float(along[1]-along[0]),'lateral_samples':9,
        'surface':'h_AMSL = threshold_AMSL + crossing_height + s * tan(glide_angle)',
        'sampling':'nearest native polar cell; quad color is worst sampled corner; interior unproven'},
        centerline=center,samples=records,calculation=core.calculation_metadata(result),
        summary={state:sum(p['state']==state for p in records) for state in rank},
        geojson=dict(type='FeatureCollection',features=features))
