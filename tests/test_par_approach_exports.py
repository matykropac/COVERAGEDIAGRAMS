from dataclasses import replace
from io import BytesIO
import csv
import json
from zipfile import ZipFile
import numpy as np
import pytest
from PIL import Image
import radar_core as core
from par_diagnostics_export import make_diagnostics_zip
from test_par_approach import result_fixture,runway_fixture


def test_shared_provenance_tracks_actual_terrain_and_antenna():
    r=result_fixture()
    meta=core.calculation_metadata(r)
    assert meta.get('provenance'), 'exports must identify actual inputs and software'
    baseline=meta['provenance']
    assert baseline['software_revision']
    assert len(baseline['sampled_terrain_sha256'])==64
    r['terrain'][0,0]+=1
    after=core.calculation_metadata(r)['provenance']
    assert baseline['sampled_terrain_sha256']!=after['sampled_terrain_sha256']
    assert baseline['antenna_snapshot_sha256']==after['antenna_snapshot_sha256']
    r['antenna_pattern']=replace(r['antenna_pattern'],additional_loss_db=1.)
    assert core.calculation_metadata(r)['provenance']['antenna_snapshot_sha256']!=baseline['antenna_snapshot_sha256']


@pytest.mark.parametrize('mode',['CONTINUOUS','TRACKING'])
def test_existing_diagnostic_zip_uses_actual_scan_metadata(mode):
    r=result_fixture();r['antenna_pattern']=replace(r['antenna_pattern'],scan_mode=mode)
    with ZipFile(BytesIO(make_diagnostics_zip(r,3000))) as z:
        meta=json.loads(z.read('README_parameters.json'))
    assert meta.get('scan_model')==mode
    assert meta['calculation']==core.calculation_metadata(r)
    assert meta['scan_schedule']==meta['calculation']['par_detection']['scan_assumption']


def test_approach_zip_contains_real_samples_vectors_and_300_dpi_profile():
    from par_approach import analyze_approach
    from par_approach_export import approach_zip
    r=result_fixture();a=analyze_approach(r,runway_fixture(),0,threshold_amsl_m=100.,length_km=2.)
    with ZipFile(BytesIO(approach_zip(r,a))) as z:
        meta=json.loads(z.read('parameters.json'))
        rows=list(csv.DictReader(z.read('samples.csv').decode('utf-8-sig').splitlines()))
        geo=json.loads(z.read('corridor.geojson'))
        im=Image.open(BytesIO(z.read('profile.png')))
        assert im.info['dpi'][0]==pytest.approx(300.,abs=.1)
        assert im.width>=3000
    assert len(rows)==len(a['samples'])
    assert float(rows[0]['height_m'])==115.
    assert rows[-1]['both_state']==a['samples'][-1]['both_state']
    assert geo['features']==a['geojson']['features']
    assert meta['calculation']==core.calculation_metadata(r)
    r['terrain'][0,0]+=1
    with pytest.raises(ValueError):
        approach_zip(r,a)


def test_obstacle_inputs_are_preserved_and_invalidate_previous_corridor():
    from par_approach import analyze_approach
    from par_approach_export import approach_zip
    from obstacles import apply_obstacles
    r=result_fixture()
    analysis=analyze_approach(r,runway_fixture(),0,threshold_amsl_m=100.,length_km=2.)
    before=core.calculation_metadata(r)
    obstacle=dict(kind='point',name='Tower',lat=50.01,lon=15.,height_m=1000.)
    apply_obstacles(r,[obstacle])
    after=core.calculation_metadata(r)
    assert after['obstacles']==[obstacle]
    assert after['provenance']['obstacles_sha256']!=before['provenance']['obstacles_sha256']
    assert before['obstacles']==[]
    with pytest.raises(ValueError):
        approach_zip(r,analysis)
