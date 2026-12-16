"""Self-describing vector/numeric approach evidence, including a 300 DPI profile."""
import csv
import json
from io import BytesIO,StringIO
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from matplotlib.figure import Figure
import radar_core as core
from par_approach import COLORS


def approach_zip(result,analysis):
    current=core.calculation_metadata(result)
    if analysis['calculation']!=current:
        raise ValueError('Koridor patří k jinému nebo změněnému výpočtu. Vyhodnoť jej znovu.')
    manifest=dict(format='COVERAGEDIAGRAMS PAR APPROACH',version=1,
        calculation=current,parameters=analysis['parameters'],summary=analysis['summary'],
        limitations='Sampled sloping surface, not a certified flight procedure or 3D protection volume. '
                    'Quad interiors are not verified; RF margins are model assumptions, not measured Pd.')
    fields=['along_m','lateral_m','lat','lon','height_m','state','az_state','el_state',
            'both_state','selected_state','az_margin_db','el_margin_db','clearance_m',
            'terrain_m','azimuth_deg','distance_m','sampled_lat','sampled_lon',
            'sampled_azimuth_deg','sampled_distance_m','sampling_offset_m','scan_mode','channel_mode']
    csv_file=StringIO(newline='');writer=csv.DictWriter(csv_file,fieldnames=fields,extrasaction='ignore')
    writer.writeheader();writer.writerows(analysis['samples'])
    rows=analysis['centerline'];x=np.array([p['along_m']/1000 for p in rows])
    heights=np.array([p['height_m'] for p in rows])
    terrain=np.array([np.nan if p['terrain_m'] is None else p['terrain_m'] for p in rows])
    fig=Figure(figsize=(10,4.8),dpi=300,layout='constrained');ax=fig.subplots()
    ax.plot(x,terrain,color='#637f42',lw=1.5,label='DEM · sampled native cells')
    ax.plot(x,heights,color='#54728a',lw=.8,label='Approach altitude AMSL')
    for state,color in COLORS.items():
        chosen=np.array([p['state']==state for p in rows])
        if chosen.any():
            ax.scatter(x[chosen],heights[chosen],color=color,s=8,label=state,zorder=3)
    p=analysis['parameters']
    ax.set(xlabel='Distance before threshold [km]',ylabel='Altitude [m AMSL]',
        title=f"PAR · RWY {p['runway_label']} · {p['glide_deg']:g}° · sampled centerline")
    ax.grid(alpha=.2);ax.legend(fontsize=8,loc='best')
    fig.text(.01,.005,'Model scenario; no measured Pd or certified procedure. See parameters.json for inputs and limitations.',fontsize=7)
    png=BytesIO();fig.savefig(png,format='png',dpi=300);fig.clear()
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('parameters.json',json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False))
        z.writestr('samples.csv',csv_file.getvalue().encode('utf-8-sig'))
        z.writestr('corridor.geojson',json.dumps(analysis['geojson'],ensure_ascii=False,allow_nan=False))
        z.writestr('profile.png',png.getvalue())
    return out.getvalue()
