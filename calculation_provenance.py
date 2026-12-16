"""Fingerprints of actual sampled inputs, distinct from source-file identifiers."""
import hashlib
import json
import numpy as np

SOFTWARE_REVISION='2026.12.16-par-approach-2'


def obstacle_inputs(result):
    """Detached, JSON-safe input geometry and AGL heights used by the solver."""
    output=[]
    for item in result.get('obstacles',[]):
        kind=item.get('kind','point')
        saved=dict(kind=kind,name=str(item.get('name','')),height_m=float(item['height_m']))
        if kind=='polygon':
            saved['coordinates']=[[float(lat),float(lon)] for lat,lon in item['coordinates']]
        else:
            keys=('start_lat','start_lon','end_lat','end_lon') if kind=='arc' else ('lat','lon')
            saved.update({key:float(item[key]) for key in keys})
        output.append(saved)
    return output


def _update_array(digest,value):
    # Explicit endian/dtype/shape and canonical NaNs make fingerprints portable.
    arr=np.array(value,dtype='<f8',copy=True,order='C')
    arr[np.isnan(arr)]=np.nan
    digest.update(json.dumps(arr.shape).encode('ascii'))
    digest.update(arr.tobytes(order='C'))


def calculation_provenance(result):
    from antenna_snapshot import pack
    from obstacles import obstacle_signature
    dem=hashlib.sha256();_update_array(dem,result['terrain'])
    grid=hashlib.sha256()
    for key in ('az','distance'):
        _update_array(grid,result[key])
    meta,arrays=pack(result.get('antenna_pattern'))
    antenna=hashlib.sha256(json.dumps(meta,sort_keys=True,allow_nan=False).encode('utf-8'))
    for key in sorted(arrays):
        antenna.update(key.encode('ascii'));_update_array(antenna,arrays[key])
    obstruction=hashlib.sha256(json.dumps(obstacle_signature(obstacle_inputs(result)),
        sort_keys=True,allow_nan=False).encode('utf-8'))
    return dict(software_revision=SOFTWARE_REVISION,
        sampled_terrain_sha256=dem.hexdigest(),sampling_grid_sha256=grid.hexdigest(),
        antenna_snapshot_sha256=antenna.hexdigest(),
        obstacles_sha256=obstruction.hexdigest(),
        fingerprint_scope='sampled DEM and polar axes, not original DEM file; actual antenna arrays and settings; obstacle geometry and AGL heights')
