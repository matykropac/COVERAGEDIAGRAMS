"""ELDIS introduction and vector A4 landscape FL maps; only OSM is raster."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Sequence
import math
import numpy as np
from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
import radar_core as core
from a4_aviation_export import _load_print_tiles

PAGE_W, PAGE_H = landscape(A4)
MARGIN, HEADER_H = 14., 44.
MAP_BOX = (MARGIN, 20., PAGE_W-2*MARGIN, PAGE_H-20-MARGIN-HEADER_H-8)
COVERAGE_COLOR = colors.HexColor("#2378B5")
NAVY = colors.HexColor("#17354F")
MUTED = colors.HexColor("#597185")
INTRO_PATH = Path(__file__).resolve().parent / "assets" / "coverage_report_intro.pdf"
REPORT_BASEMAP_OPTIONS = ("OpenStreetMap",)


@dataclass(frozen=True)
class CoverageReportOptions:
    project_name: str = "Radar Coverage Study"
    flight_levels_ft: Sequence[int] = ()
    basemap: str = "OpenStreetMap"
    dpi: int = 300
    flight_levels_by_mode: dict[str, Sequence[int]] | None = None


def report_viewport(result):
    """Equal x/y scale, fitted to configured domain rather than 100 NM."""
    c = result["config"]
    radius = float(c.range_km)
    if c.radar_mode == "PAR-NG":
        angles = np.deg2rad(result["az"])
        xs, ys = np.r_[0., radius*np.sin(angles)], np.r_[0., radius*np.cos(angles)]
        cx, cy = (xs.min()+xs.max())/2, (ys.min()+ys.max())/2
        half_w, half_h = np.ptp(xs)/2, np.ptp(ys)/2
        padding = max(half_w, half_h)*.06
        half_w, half_h = half_w+padding, half_h+padding
    else:
        cx = cy = 0.
        half_w = half_h = radius*1.04
    ratio = MAP_BOX[2]/MAP_BOX[3]
    half_h = max(half_h, half_w/ratio)
    half_w = half_h*ratio
    return (cx-half_w, cx+half_w, cy-half_h, cy+half_h)


def _report_basemap(config, options, viewport, *, progress=None):
    size = tuple(math.ceil(points/72*options.dpi) for points in MAP_BOX[2:])
    base = _load_print_tiles(config, viewport, "OpenStreetMap", progress,
                            out_size=size, max_tiles=196)
    if base is None or base.get("image") is None or not np.all(base["image"][..., 3] == 255):
        raise ValueError("Mapový podklad OpenStreetMap není úplný; PDF nebylo vytvořeno.")
    return base


def _label(c, text, x, y, *, size=9, align="center"):
    width = stringWidth(text, "Helvetica", size)
    left = x-width/2 if align == "center" else x
    c.setFillColor(colors.white)
    c.roundRect(left-3, y-3, width+6, size+5, 2, fill=1, stroke=0)
    c.setFillColor(NAVY)
    c.setFont("Helvetica", size)
    c.drawString(left, y, text)


def _header(c, config, level):
    y = PAGE_H-MARGIN-HEADER_H
    c.setFillColor(colors.white)
    c.setStrokeColor(NAVY)
    c.setLineWidth(.8)
    c.rect(MARGIN, y, PAGE_W-2*MARGIN, HEADER_H, fill=1, stroke=1)
    widths = [.36, .14, .21, .29]
    lat = f"{abs(config.lat):.6f}° {'N' if config.lat >= 0 else 'S'}"
    lon = f"{abs(config.lon):.6f}° {'E' if config.lon >= 0 else 'W'}"
    mode = core.RADAR_LABELS.get(config.radar_mode, config.radar_mode)
    values = (("RADAR SITE · WGS84", f"{lat}, {lon}"), ("RADAR", mode),
              ("CONFIGURED RANGE", f"{config.range_km/core.NM_TO_KM:g} NM"),
              ("FLIGHT LEVEL · NOMINAL ISA", f"FL {level/100:03g}  /  {level:,} ft AMSL"))
    x = MARGIN
    for i, ((title, value), fraction) in enumerate(zip(values, widths)):
        if i:
            c.line(x, y, x, y+HEADER_H)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8.5)
        c.drawString(x+10, y+29, title)
        c.setFillColor(NAVY)
        c.setFont("Helvetica-Bold", 12 if i in (0, 3) else 15)
        c.drawString(x+10, y+10, value)
        x += fraction*(PAGE_W-2*MARGIN)


def _coverage_page(c, result, level, background, viewport, project, number):
    x, y, w, h = MAP_BOX
    xmin, xmax, ymin, ymax = viewport
    scale = w/((xmax-xmin)*1000)
    def point(px, py):
        return x+(px-xmin*1000)*scale, y+(py-ymin*1000)*scale
    c.saveState()
    clip = c.beginPath()
    clip.rect(x, y, w, h)
    c.clipPath(clip, stroke=0, fill=0)
    c.drawImage(background, x, y, width=w, height=h)
    polygons = core.coverage_polygons(result, core.status_at_height(result, level*core.FT_TO_M))
    c.saveState()
    c.setFillColor(COVERAGE_COLOR)
    c.setStrokeColor(COVERAGE_COLOR)
    c.setFillAlpha(.33)
    c.setLineWidth(.65)
    for polygon in polygons:
        path = c.beginPath()
        for ring in (polygon.exterior, *polygon.interiors):
            coordinates = list(ring.coords)
            path.moveTo(*point(*coordinates[0]))
            for px, py in coordinates[1:]:
                path.lineTo(*point(px, py))
            path.close()
        c.drawPath(path, fill=1, stroke=1, fillMode=0)
    c.restoreState()
    cfg = result["config"]
    sx, sy = point(0., 0.)
    range_nm = cfg.range_km/core.NM_TO_KM
    interval = 50 if range_nm > 150 else 20
    if cfg.radar_mode != "PAR-NG":
        for nm in [*np.arange(interval, range_nm-1e-6, interval), range_nm]:
            radius = nm*core.NM_TO_KM*1000*scale
            c.setStrokeColor(NAVY)
            c.setLineWidth(.5)
            c.setDash(2, 3)
            c.circle(sx, sy, radius, stroke=1, fill=0)
            _label(c, f"{nm:g} NM", sx+radius*.7071, sy+radius*.7071)
        c.setDash()
    for color, thickness in ((colors.white, 4), (NAVY, 1.7)):
        c.setStrokeColor(color)
        c.setLineWidth(thickness)
        c.line(sx-5, sy, sx+5, sy)
        c.line(sx, sy-5, sx, sy+5)
    _label(c, "N", x+w-21, y+h-24, size=12)
    c.setStrokeColor(NAVY)
    c.setLineWidth(1.4)
    c.line(x+w-21, y+h-55, x+w-21, y+h-33)
    c.line(x+w-21, y+h-33, x+w-25, y+h-40)
    c.line(x+w-21, y+h-33, x+w-17, y+h-40)
    target_nm = (xmax-xmin)/core.NM_TO_KM*.12
    power = 10**math.floor(math.log10(target_nm))
    scale_nm = max(v*power for v in (.1, .2, .5, 1, 2, 5, 10) if v*power <= target_nm)
    length = scale_nm*core.NM_TO_KM*1000*scale
    _label(c, f"{scale_nm:g} NM", x+15+length/2, y+22, size=10)
    for color, thickness in ((colors.white, 5), (NAVY, 2)):
        c.setStrokeColor(color)
        c.setLineWidth(thickness)
        c.line(x+15, y+14, x+15+length, y+14)
    if not polygons:
        _label(c, "No coverage at this altitude", x+w/2, y+h/2, size=14)
    _label(c, "© OpenStreetMap contributors", x+w-158, y+9, align="left")
    _label(c, "Coverage", x+25, y+h-21, size=10, align="left")
    c.setFillColor(COVERAGE_COLOR)
    c.rect(x+10, y+h-21, 10, 10, fill=1, stroke=0)
    if not np.all(result["known"]):
        _label(c, "Missing DEM excluded", x+10, y+h-40, align="left")
    c.restoreState()
    c.setStrokeColor(NAVY)
    c.setLineWidth(.5)
    c.rect(x, y, w, h, fill=0, stroke=1)
    _header(c, cfg, level)
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 8)
    title = project
    while title and stringWidth(title, "Helvetica", 8) > w-65:
        title = title[:-1]
    c.drawString(MARGIN, 7, title)
    c.drawRightString(PAGE_W-MARGIN, 7, str(number))
    c.showPage()


def generate_coverage_report_pdf(result: dict, options: CoverageReportOptions, *,
                                 progress=None, additional_results=()) -> bytes:
    """One cached OSM image per radar, native vector FL paths, shared intro."""
    results = (result, *additional_results)
    if any(r is None or "config" not in r for r in results):
        raise ValueError("Compute radar coverage before generating the report.")
    jobs = []
    for r in results:
        try:
            selected = (options.flight_levels_by_mode or {}).get(
                r["config"].radar_mode, options.flight_levels_ft)
            raw = tuple(float(ft) for ft in selected)
            if not raw or any(not math.isfinite(ft) or ft <= 0 or not ft.is_integer() for ft in raw):
                raise ValueError()
            jobs.append((r, sorted({int(ft) for ft in raw})))
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Select at least one valid integer flight altitude.") from None
    if options.basemap not in REPORT_BASEMAP_OPTIONS:
        raise ValueError("Coverage report requires the OpenStreetMap basemap.")
    if options.dpi not in (300, 500):
        raise ValueError("Map resolution must be 300 or 500 DPI.")
    total, done = sum(len(levels)+1 for _, levels in jobs)+1, 0
    def notify(message):
        if progress:
            progress(done, total, message)
    notify("Preparing ELDIS introduction")
    intro = PdfReader(INTRO_PATH)
    project = (options.project_name or "Radar Coverage Study").strip()
    buffer = BytesIO()
    pdf = Canvas(buffer, pagesize=landscape(A4), pageCompression=1)
    number = len(intro.pages)+1
    for r, levels in jobs:
        mode = core.RADAR_LABELS.get(r["config"].radar_mode, r["config"].radar_mode)
        viewport = report_viewport(r)
        base = _report_basemap(r["config"], options, viewport,
                               progress=lambda msg: notify(f"{mode} · {msg}"))
        if base is None or base.get("image") is None:
            raise ValueError("OpenStreetMap basemap is unavailable. Report not generated.")
        background = ImageReader(Image.fromarray(base["image"]).convert("RGB"))
        del base
        done += 1
        notify(f"{mode} · OpenStreetMap ready")
        for level in levels:
            _coverage_page(pdf, r, level, background, viewport, project, number)
            number += 1
            done += 1
            notify(f"{mode} · {level:,} ft AMSL ready")
    pdf.save()
    writer = PdfWriter()
    writer.append(intro)
    writer.append(PdfReader(BytesIO(buffer.getvalue())))
    writer.add_metadata({"/Title": f"Coverage Maps - {project}", "/Author": "COVERAGEDIAGRAMS",
        "/Subject": "Native vector coverage · WGS84 / local AEQD · nominal ISA altitudes"})
    output = BytesIO()
    writer.write(output)
    done = total
    notify("PDF ready")
    return output.getvalue()
