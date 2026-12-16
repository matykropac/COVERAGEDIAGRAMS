"""Reproduce commanded-beam scalloping independently of DEM and GIS rendering."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import radar_core as core


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True,help='Directory for JSON and PNG evidence')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt

    az=np.arange(-3.,3.001,.01)
    base=core.builtin_par_pattern()
    rows=[]
    fig,ax=plt.subplots(figsize=(10,4))
    for mode,color in [('TRACKING','#b45b35'),('CONTINUOUS','#176fa2')]:
        pattern=replace(base,scan_mode=mode,coverage_mode='ENGINEERING')
        factor,_=pattern.channel_range_factors(np.deg2rad(2.),az,-1.)
        reach=40.*factor
        rows.append(dict(mode=mode,min_km=float(reach.min()),max_km=float(reach.max()),
                         span_km=float(np.ptp(reach))))
        ax.plot(az,reach,color=color,label=mode,lw=1.5)
    ax.set(xlabel='Relative azimuth [deg]',ylabel='Normalized AZ reach [km]',
           title='Same embedded pattern: discrete scan vs ideal continuous tracking')
    ax.grid(alpha=.2)
    ax.legend()
    fig.text(.1,.01,'Elevation 2°, tilt −1°, beam step 0.3°; no DEM or propagation loss. Ideal envelope, not measured detection.',fontsize=8)
    fig.tight_layout(rect=(0,.03,1,1))
    fig.savefig(args.out/'par-scan-comparison.png',dpi=300)
    plt.close(fig)
    report=dict(pattern_sha256=base.source_sha256,reference_range_km=40.,
                elevation_deg=2.,tilt_deg=-1.,azimuth_step_deg=.01,
                az_beam_step_deg=.3,rows=rows,
                scope='Angular model only; source attribution and operational scan schedule unverified')
    (args.out/'par-scan-comparison.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
