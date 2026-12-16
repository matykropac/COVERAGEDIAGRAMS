"""QuickReport regression tests: ZIP layout, every flight level, and print resolution."""
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile
import json
from pathlib import Path

import pytest
from matplotlib.figure import Figure

import radar_core as core
import web_support


@pytest.mark.parametrize('radar_mode', ['RL-2000', 'PAR-NG', 'SSR'])
def test_quickreport_exports_every_available_flight_level_at_500dpi(monkeypatch, radar_mode):
    calls = []

    def fake_export_map(path, result, mode, *, dpi, levels_ft=(), **kwargs):
        assert dpi == 500
        calls.append((mode, tuple(levels_ft)))
        Path(path).write_bytes(b'fake-png-' + str(len(calls)).encode())

    monkeypatch.setattr(core, 'export_map_image', fake_export_map)
    monkeypatch.setattr(core, 'technical_plot', lambda fig, result, **kwargs: None)
    monkeypatch.setattr(Figure, 'savefig', lambda self, path, **kwargs: Path(path).write_bytes(b'fake-diagram'))

    import numpy as np
    from dataclasses import replace
    radius=core.radar_preset(radar_mode)
    c=core.Config(radar_mode=radar_mode,range_km=radius,csc_range_km=radius,
                  step_m=2000.,az_step=5.,csc_enabled=True)
    az,d=core.axes(c)
    pattern=(core.builtin_par_pattern() if radar_mode=='PAR-NG' else
             core.generic_ssr_pattern() if radar_mode=='SSR' else core.rl2000_dual_beam_pattern())
    result=core.solve(c,np.zeros((len(az),len(d))),0.,pattern)
    result.update(completed_at='2026-10-23T12:00:00Z',source='test DEM')
    # Tile availability is external; exercise the complete offline archive path.
    monkeypatch.setattr(core,'load_basemap',lambda *args,**kwargs: None)
    data = web_support.export_quickreport(result)
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        levels = core.flight_levels_for(radar_mode)
        images = sorted(x for x in names if x.endswith('.png'))
        assert len(images) == 2*len(levels) + 4
        assert '01_Terrain/terrain_500dpi.png' in names
        assert '02_Antenna_Pattern/antenna_diagram_500dpi.png' in names
        assert 'README.txt' in names
        manifest = json.loads(archive.read('report_manifest.json'))
        assert manifest['flight_levels_ft_amsl'] == list(levels)
        assert manifest['image_dpi'] == 500
        for level in levels:
            name = f'03_Flight_Levels/{level:05d}ft_AMSL_500dpi.png'
            assert name in names

        assert calls[0] == ('Terén', ())
        per_theme=[('Terén',())]+[('Vybrané výšky',(level,)) for level in levels]
        assert calls == per_theme*2
        assert '04_KML/coverage_all_layers.kml' in names


def test_quickreport_rejects_unsupported_levels():
    with pytest.raises(ValueError, match='Nepodporovaná'):
        web_support.export_quickreport({'config': SimpleNamespace(radar_mode='SSR')},
                                      flight_levels=[123456])
