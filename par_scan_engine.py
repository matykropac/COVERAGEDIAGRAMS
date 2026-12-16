"""PAR AESA scan acceleration and channel diagnostics.

The antenna scan is independent of DEM sampling. FAST and ENGINEERING both evaluate the exact vectorized angular model.
No fixed lookup grid can erase or fabricate between-beam coverage.

This is NOT a calibrated radar equation. The AZ source grid has unconfirmed
antenna attribution; EL gain is an analytic placeholder pending its real grid.
Atmospheric coefficients are user assumptions; terrain is currently LOS only.
"""
from __future__ import annotations

import numpy as np


def channel_factors(pattern, elevation_rad, azimuth_deg, tilt_deg=0.):
    """Exact vectorized evaluation for both saved quality settings.

    The former fixed 0.1 x 0.2 degree LUT aliased discrete beam schedules
    and interpolated across hard scan limits. Never interpolate RF thresholds
    on an unrelated angular mesh. CONTINUOUS is inexpensive (1D gain cut);
    legacy TRACKING evaluates its actual commanded beams directly.
    """
    return pattern.channel_range_factors(elevation_rad, azimuth_deg, tilt_deg)


def evaluate(pattern, elevation_rad, azimuth_deg, slant_range_m, *,
             tilt_deg=0., reference_range_km=40.):
    """Return per-channel masks and normalized margins.

    Atmospheric loss is a two-way, user-defined dB/km coefficient applied
    per actual slant range. The reach calculation is an engineering scenario
    and does not imply known RF noise, target RCS, clutter or certified Pd.

    Positive margin = target inside the assumed normalized range envelope.
    """
    pattern.validate_model()
    az_factor, el_factor = channel_factors(
        pattern, elevation_rad, azimuth_deg, tilt_deg)
    distance_km = np.asarray(slant_range_m, dtype=float)/1000.
    loss_one_way = (pattern.gas_loss_db_per_km+
                    pattern.rain_loss_db_per_km)*distance_km
    # A normalized monostatic radar uses 40*log10(Rref/R), with
    # reference Rref=40 km. Round-trip attenuation is 2*L(one-way).
    # Factors already include the signal response in their R/Rref ratio.
    safe_distance = np.maximum(distance_km, 1e-6)
    range_margin = 40.*np.log10(reference_range_km/safe_distance)
    extra_loss_db = 2.*loss_one_way + pattern.additional_loss_db
    # Scenario-only symmetric quadratic sector taper (not measured antenna gain).
    # Applied once to link margin for each separately evaluated channel.
    azimuth = np.asarray(azimuth_deg, dtype=float)
    edge_loss_db = float(getattr(pattern, "sector_edge_loss_db", 6.0)) * (
        np.clip(np.abs(azimuth) / 15.0, 0.0, 1.0) ** 2
    )
    extra_loss_db = extra_loss_db + edge_loss_db
    with np.errstate(divide="ignore", invalid="ignore"):
        margin_az = (range_margin+
                     40.*np.log10(np.maximum(az_factor, 1e-12))-
                     extra_loss_db)
        margin_el = (range_margin+
                     40.*np.log10(np.maximum(el_factor, 1e-12))-
                     extra_loss_db)
    instrumented = np.isfinite(distance_km) & (distance_km <= reference_range_km)
    az_ok = instrumented & (margin_az >= -1e-7)
    el_ok = instrumented & (margin_el >= -1e-7)
    if pattern.channel_mode == "AZ":
        selected = az_ok
        limiting = margin_az
    elif pattern.channel_mode == "EL":
        selected = el_ok
        limiting = margin_el
    else:
        selected = az_ok & el_ok
        limiting = np.minimum(margin_az, margin_el)
    return dict(az=az_ok, el=el_ok, both=az_ok & el_ok,
                selected=selected,
                az_margin_db=margin_az, el_margin_db=margin_el,
                limiting_margin_db=limiting,
                sector_edge_loss_db=edge_loss_db,
                limiting_channel=np.where(margin_az <= margin_el, 0, 1))


def clear_cache():
    """Compatibility hook; scan responses no longer use a lossy angular cache."""
