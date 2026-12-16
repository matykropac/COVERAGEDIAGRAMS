"""Exercise genuine module reimports without contaminating other test modules."""
import subprocess
import sys
from pathlib import Path


def test_saved_par_result_survives_mixed_module_generations():
    script=r'''
import importlib,sys
from dataclasses import replace
from io import BytesIO
from zipfile import ZipFile
import json
import numpy as np
import radar_core as old_core
import map_workspace as ws
from project_file import save_project,load_project
from streamlit.testing.v1 import AppTest
from airport_geometry import airport_runways

c=old_core.Config(lat=50.,lon=15.,radar_mode='PAR-NG',range_km=40.,
    csc_range_km=40.,step_m=250.,az_step=1.,bearing_deg=0.,
    min_elev=-1.,max_elev=14.,target_m=3000*old_core.FT_TO_M,csc_enabled=True)
p=replace(old_core.builtin_par_pattern(),additional_loss_db=2.5,
          sector_edge_loss_db=3.,channel_mode='AZ')
p=replace(p,gains_db=p.gains_db-1.,gain_grid_db=p.gain_grid_db-1.)
az,d=old_core.axes(c)
r=old_core.solve(c,np.full((len(az),len(d)),100.),100.,p)
r['obstacles_signature']=ws.obstacle_signature([])
baseline=old_core.par_channel_status_at_height(r,914.4)
baseline_selected=old_core.status_at_height(r,914.4)
runway=airport_runways('TEST',[dict(airport_ident='TEST',id='1',closed='0',
    le_ident='18',he_ident='36',le_latitude_deg='50.01',le_longitude_deg='15',
    he_latitude_deg='49.99',he_longitude_deg='15')])[0]
# Streamlit invalidates sys.modules on source changes while live modules and
# session objects can still reference the former generation.
del sys.modules['radar_core']
fresh_core=importlib.import_module('radar_core')
assert not isinstance(p,fresh_core.ParScanPattern)
from par_inspector import inspect_point
assert ws._par_pattern_metadata(p) is not None
record=inspect_point(r,50.02,15.,914.4)
assert record['scan_mode']=='CONTINUOUS' and record['channel_mode']=='AZ'
for channel in ('az','el','both'):
    np.testing.assert_array_equal(fresh_core.par_channel_status_at_height(r,914.4)[channel],baseline[channel])
np.testing.assert_array_equal(fresh_core.status_at_height(r,914.4),baseline_selected)
np.testing.assert_array_equal(fresh_core.solve(c,r['terrain'],100.,p)['status'],r['status'])
meta=fresh_core.calculation_metadata(r)
assert meta['scan_model']=='CONTINUOUS'
assert meta['par_detection']['additional_loss_db']==2.5

# Also exercise the reverse direction: an older exporter/workspace receives a
# newly constructed instance. No branch may substitute the builtin diagram.
new_pattern=fresh_core.ParScanPattern(**vars(p))
copy=dict(r,antenna_pattern=new_pattern)
assert ws._par_pattern_metadata(new_pattern)['additional_loss_db']==2.5
loaded,_=load_project(save_project(copy,levels=[3000],obstacles=[]))
np.testing.assert_array_equal(loaded['antenna_pattern'].gain_grid_db,p.gain_grid_db)
assert loaded['antenna_pattern'].additional_loss_db==2.5
np.testing.assert_array_equal(old_core.par_channel_status_at_height(copy,914.4)['both'],baseline['both'])

app=AppTest.from_string("""
import streamlit as st
import map_workspace as ws
if 'prepared' not in st.session_state:
    ws._config_state_from_project(st.session_state['result']['config'])
    ws._restore_par_model_metadata({},st.session_state['result']['antenna_pattern'])
    st.session_state['prepared']=True
ws.render_workspace()
""",default_timeout=45)
for key,value in dict(result=r,ws_section='PŘIBLÍŽENÍ',
    ws_airport_geometry=[runway],ws_radar_mode_chosen=True).items():
    app.session_state[key]=value
app.run()
assert not app.exception, [x.message for x in app.exception]
app.number_input(key='ap_threshold').set_value(100.)
app.number_input(key='ap_length').set_value(2.)
app.button(key='ap_compute').click().run()
assert not app.exception and not app.error
analysis=app.session_state['ws_approach_analysis']['analysis']
assert len(analysis['centerline'])==21
from par_approach_export import approach_zip
with ZipFile(BytesIO(approach_zip(r,analysis))) as z:
    assert json.loads(z.read('parameters.json'))['calculation']['par_detection']['additional_loss_db']==2.5
app.radio(key='ap_mode').set_value('Bod v mapě').run()
assert not app.exception
from par_approach_ui import inspect_clicked
point=inspect_clicked({'ap_point_ft':3000.},r,50.02,15.)
assert point['channel_mode']=='AZ'
assert r['antenna_pattern'] is p
'''
    completed=subprocess.run([sys.executable,'-c',script],cwd=Path(__file__).parents[1],
        capture_output=True,text=True,timeout=90)
    assert completed.returncode==0,completed.stdout+'\n'+completed.stderr
