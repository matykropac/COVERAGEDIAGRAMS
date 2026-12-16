"""Browser-local slider contract without network, tiles or a second map."""
import subprocess
from pathlib import Path


def test_slider_moves_existing_marker_without_server_trigger_or_viewport_reset():
    script=r'''
import fs from 'node:fs';
const code=fs.readFileSync('assets/persistent_leaflet.js','utf8');
const mod=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'));
if(typeof mod.setApproachStation!=='function')throw Error('Missing local approach controller');
let moves=[];const nodes={};
const s={latest:{approach:{centerline:[{lat:50,lon:15,state:'covered',along_m:0},{lat:51,lon:16,state:'blocked',along_m:1000}]}},
  root:{querySelector:selector=>nodes[selector]??null},
  approachMarker:{setLatLng:p=>moves.push(p),setStyle:()=>{}},
  map:{setView:()=>{throw Error('viewport reset')},panTo:()=>{throw Error('viewport reset')}},
  trigger:()=>{throw Error('server rerun')}};
mod.setApproachStation(s,1);
if(JSON.stringify(moves)!=='[[51,16]]')throw Error('marker not moved');
mod.setApproachStation(s,999);
if(s.approachIndex!==1)throw Error('unbounded slider');
mod.setApproachStation(s,-1);
if(s.approachIndex!==0)throw Error('unbounded slider');
'''
    result=subprocess.run(['node','--input-type=module','-e',script],cwd=Path(__file__).parents[1],
                           capture_output=True,text=True)
    assert result.returncode==0,result.stderr
