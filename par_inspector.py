"""PAR point diagnosis on native cells; never interpolate binary coverage."""
import numpy as np
from pyproj import Geod
import radar_core as core
from par_scan_engine import evaluate
from coverage_diagnostics import limiting_object

GEOD=Geod(ellps='WGS84')
STATE_LABELS={'covered':'Pokryto','blocked':'Nepokryto','unknown':'Neznámé DEM',
              'outside':'Mimo výpočet','unavailable':'Kanál není doložen'}


def sample_points(result, lat, lon, height_m):
    """Vectorized native-cell query. Returned arrays are flattened in input order."""
    c=result['config'];p=result.get('antenna_pattern')
    if c.radar_mode!='PAR-NG' or not isinstance(p,core.ParScanPattern):
        raise ValueError('Inspektor vyžaduje vypočtený model PAR-NG.')
    lat,lon,height=np.broadcast_arrays(np.atleast_1d(np.asarray(lat,dtype=float)),
        np.asarray(lon,dtype=float),np.asarray(height_m,dtype=float))
    if (lat.size>25000 or not np.isfinite([lat,lon,height]).all() or
            np.any(abs(lat)>90) or np.any(abs(lon)>180) or
            np.any((height < -1000)|(height>60000))):
        raise ValueError('Neplatné souřadnice, výška nebo počet bodů.')
    lat,lon,height=lat.ravel(),lon.ravel(),height.ravel()
    bearing,_,distance=GEOD.inv(np.full(lat.shape,c.lon),np.full(lat.shape,c.lat),lon,lat)
    i,inside=core.azimuth_indices(result['az'],c,bearing)
    d=np.asarray(result['distance']);right=np.clip(np.searchsorted(d,distance),0,len(d)-1)
    left=np.maximum(right-1,0)
    j=np.where(abs(d[left]-distance)<=abs(d[right]-distance),left,right)
    inside &= (distance>=d[0]/2-1e-6)&(distance<=d[-1]+1e-6)
    known=inside&result['known'][i,j]
    sampled_az=np.asarray(result['az'])[i];sampled_distance=d[j]
    sample_lon,sample_lat,_=GEOD.fwd(np.full(lat.shape,c.lon),np.full(lat.shape,c.lat),sampled_az,sampled_distance)
    _,_,offset=GEOD.inv(lon,lat,sample_lon,sample_lat)
    angle=core.apparent_angle(sampled_distance,height,result['antenna'],c.k)
    slant=core.slant_distance(sampled_distance,height,result['antenna'],c.k)
    rf=evaluate(p,angle,(sampled_az-c.bearing_deg+180)%360-180,slant,
                tilt_deg=c.antenna_tilt_deg,reference_range_km=c.csc_range_km)
    lower=result['lower'][i,j];upper=result['upper'][i,j]
    geometry=(height>=lower-1e-6)&(height<=upper+1e-6)
    gate=(angle>=np.deg2rad(c.min_elev))&(angle<=np.deg2rad(c.max_elev))
    clearance=height-core.height_at_angle(sampled_distance,result['horizon'][i,j],result['antenna'],c.k)
    out=dict(lat=lat,lon=lon,height_m=height,azimuth_deg=bearing%360,
        distance_m=distance,sampled_lat=sample_lat,sampled_lon=sample_lon,
        sampled_azimuth_deg=sampled_az%360,sampled_distance_m=sampled_distance,
        sampling_offset_m=offset,index=i,range_index=j,inside=inside,known=known,
        terrain_m=np.where(inside,result['terrain'][i,j],np.nan),
        clearance_m=np.where(known,clearance,np.nan),
        apparent_deg=np.rad2deg(angle),geometry=geometry&gate,
        az_margin_db=np.where(known,rf['az_margin_db'],np.nan),
        el_margin_db=np.where(known,rf['el_margin_db'],np.nan))
    for channel in ('az','el','both','selected'):
        out[channel]=np.where(known,(geometry&gate&rf[channel]).astype(float),np.nan)
        out[channel+'_state']=np.where(~inside,'outside',np.where(~known,'unknown',
                                      np.where(out[channel]==1,'covered','blocked')))
    if p.scan_mode=='FIXED_3D':
        for channel in ('el','both'):
            out[channel][:]=np.nan
            out[channel+'_state']=np.full(lat.shape,'unavailable',dtype=object)
        out['el_margin_db'][:]=np.nan
    return out


def point_records(result, sampled, *, blockers=False):
    """Convert samples to strict JSON and human-readable explanations."""
    records=[];c=result['config']
    for n in range(len(sampled['lat'])):
        rec={}
        for key,values in sampled.items():
            v=values[n].item() if isinstance(values[n],np.generic) else values[n]
            rec[key]=None if isinstance(v,float) and not np.isfinite(v) else v
        rec['state']=rec['selected_state'];reasons=[];rec['blocker']=None
        if not rec['inside']:
            reasons.append('Mimo vypočtený sektor nebo dosah.')
        elif not rec['known']:
            reasons.append('Neúplné DEM na trase radar–cíl.')
        else:
            if rec['height_m']<rec['terrain_m']-1e-6:
                reasons.append('Cíl leží pod místním terénem.')
            if rec['clearance_m'] < -1e-5:
                reasons.append('Stín terénu nebo zadané překážky.')
            if rec['apparent_deg']<c.min_elev or rec['apparent_deg']>c.max_elev:
                reasons.append('Mimo nastavené meze elevace.')
            for name in ('az','el'):
                if rec[name+'_margin_db'] is not None and rec[name+'_margin_db'] < -1e-7:
                    reasons.append(f'{name.upper()}: nedostatečná modelová RF rezerva nebo mez skenu.')
            if blockers:
                rec['blocker']=limiting_object(result,rec['index'],rec['range_index'])
            if rec['state']=='blocked' and not reasons:
                reasons.append('Geometrická nebo přístrojová hranice modelu.')
        rec['causes']=reasons
        rec['scan_mode']=result['antenna_pattern'].scan_mode
        rec['channel_mode']=result['antenna_pattern'].channel_mode
        records.append(rec)
    return records


def inspect_point(result, lat, lon, height_m):
    return point_records(result,sample_points(result,lat,lon,height_m),blockers=True)[0]
