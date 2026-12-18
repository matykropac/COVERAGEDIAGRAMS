"""ASR orchestration: independent existing PSR and SSR models at one site."""
from dataclasses import asdict, replace
from datetime import datetime, timezone
import time
import numpy as np
import radar_core as core
from obstacles import apply_obstacles, obstacle_signature


def ssr_configuration(psr_config, ssr_height):
    """Construct editable configuration; validation belongs to Calculate."""
    return replace(psr_config, radar_mode="SSR", antenna_agl=float(ssr_height),
        range_km=core.SSR_RANGE_KM, csc_range_km=core.SSR_RANGE_KM, beam_mode="COMBINED")


def configurations(psr_config, ssr_height):
    psr_config.validate()
    if (psr_config.radar_mode != "RL-2000" or not psr_config.csc_enabled or
            not any(np.isclose(psr_config.range_km, nm*1.852) for nm in core.PSR_RANGES_NM)):
        raise ValueError("ASR vyžaduje PSR s dosahem 60, 80 nebo 100 NM.")
    ssr = ssr_configuration(psr_config, ssr_height)
    ssr.validate()
    # Validate both grids before any network work.
    core.axes(psr_config)
    core.axes(ssr)
    return psr_config, ssr


def ssr_dataset(dataset):
    """The 256 NM bounding box exceeds OpenTopography's 30 m request limit."""
    return {"COP30": "COP90", "SRTMGL1": "SRTMGL3", "NASADEM": "SRTMGL3"}.get(dataset, dataset)


def validate_pair(result):
    other = result.get("asr_companion")
    if not isinstance(other, dict) or "asr_companion" in other:
        raise ValueError("Neplatný pár výsledků ASR.")
    a, b = result["config"], other["config"]
    if {a.radar_mode, b.radar_mode} != {"RL-2000", "SSR"} or (a.lat, a.lon) != (b.lat, b.lon):
        raise ValueError("ASR musí obsahovat PSR a SSR se společnými souřadnicemi.")
    psr = a if a.radar_mode == "RL-2000" else b
    ssr = a if a.radar_mode == "SSR" else b
    _, expected = configurations(psr, ssr.antenna_agl)
    ssr.validate()
    if asdict(ssr) != asdict(expected):
        raise ValueError("Nesouhlasí společné nastavení výsledků ASR.")


def components(result):
    validate_pair(result)
    values = (result, result["asr_companion"])
    return {label: next({k: v for k, v in r.items() if k != "asr_companion"}
                       for r in values if r["config"].radar_mode == mode)
            for label, mode in (("PSR", "RL-2000"), ("SSR", "SSR"))}


def select_component(result, label):
    values = components(result)
    if label not in values:
        raise ValueError("Vyber PSR nebo SSR.")
    selected = values[label]
    selected["asr_companion"] = values["SSR" if label == "PSR" else "PSR"]
    return selected


def calculate_asr(psr_config, ssr_height, terrain_loader, *, psr_pattern=None,
                  ssr_pattern=None, obstacles=(), progress=lambda message: None):
    """Return the pair atomically; keep RF models and native grids unchanged.

    terrain_loader(config) returns sampled terrain, site elevation, provenance.
    The PSR DEM provides the shared physical site elevation (often finer data).
    """
    configs = configurations(psr_config, ssr_height)
    from ssr_custom import load_measured_ssr
    patterns = (psr_pattern if psr_pattern is not None else core.rl2000_dual_beam_pattern(),
                ssr_pattern if ssr_pattern is not None else load_measured_ssr())
    started = time.perf_counter()
    results = []
    ground = None
    for label, config, pattern in zip(("PSR", "SSR"), configs, patterns):
        progress(f"ASR · {label} · DEM a samostatný výpočet")
        terrain, sampled_ground, source = terrain_loader(config)
        if ground is None:
            ground = sampled_ground
        r = core.solve(config, terrain, ground, pattern)
        apply_obstacles(r, list(obstacles))
        r.update(source=source, sampled_site_height=float(sampled_ground),
            completed_at=datetime.now(timezone.utc).isoformat(),
            duration_s=round(time.perf_counter()-started, 3),
            obstacles_signature=obstacle_signature(obstacles))
        results.append(r)
    results[0]["asr_companion"] = results[1]
    validate_pair(results[0])
    return results[0]


def recompute_pair(result, obstacles, *, patterns=None):
    """Reapply obstacles to BOTH original sampled DEMs, without downloading."""
    active = core.RADAR_LABELS[result["config"].radar_mode]
    pair = components(result)
    def loader(c):
        previous = pair[core.RADAR_LABELS[c.radar_mode]]
        return previous["terrain"], previous["site_height"], previous.get("source", "CACHED DEM")
    patterns = patterns or {label: r["antenna_pattern"] for label, r in pair.items()}
    new = calculate_asr(pair["PSR"]["config"], pair["SSR"]["config"].antenna_agl,
        loader, psr_pattern=patterns["PSR"], ssr_pattern=patterns["SSR"], obstacles=obstacles)
    return select_component(new, active)
