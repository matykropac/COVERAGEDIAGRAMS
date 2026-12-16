# PAR Approach Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Link runway approach coverage, a moving aircraft/profile and point diagnosis.

**Architecture:** Pure point sampler feeds corridor analysis and both inspectors.
The persistent map receives bounded JSON and animates the selected station locally.

**Tech Stack:** Python 3.12, NumPy, PyProj, Streamlit, Matplotlib, Leaflet.

**Spec:** docs/superpowers/specs/2026-12-16-par-approach-design.md

## Global Constraints
- No new runtime dependencies.
- Preserve native polar sampling, missing data and explicit simulation assumptions.
- Defaults: 3 degrees, 15 m crossing height, 20 km length, 1,000 m total width.
- Nine cross-track samples every 100 m; bounded output, no invisible extrapolation.
- No changes to the radar solver's physical assumptions.

## Review Focus
- Reciprocal runway approaches and bearings crossing north: geometry tests.
- Missing DEM, outside sector/range, and terrain/obstacle blocking: inspector tests.
- Stale results after configuration/RWY change: UI/payload tests.
- Malformed persisted setup and static AZ-only model: validation tests.
- Browser slider must retain map viewport and distinguish unsampled width: JS tests.

### Task 1: Numerical analysis and point diagnosis
**Files:** par_inspector.py, par_approach.py, tests/test_par_approach.py
**Interfaces:** sample_points(result, lat, lon, height_m) -> array dict;
inspect_point(result, lat, lon, height_m) -> JSON-safe record;
analyze_approach(result, runway, end, **settings) -> JSON-safe analysis.
- [x] Write and run failing tests for shared-engine equality, domain/DEM/obstacle
  states, reciprocal/displaced runway geometry, altitude law, width and invalid input.
- [x] Implement native-cell evaluation using par_scan_engine.evaluate and shared
  geometry. Keep requested and sampled coordinates, offsets and blocker details.
- [x] Run `python -m pytest -q tests/test_par_approach.py`; expected all pass.
- [x] Commit numerical analysis.

### Task 2: Map, profile and inspector controls
**Files:** par_approach_ui.py, map_workspace.py, persistent_leaflet.py,
assets/persistent_leaflet.js, tests/test_par_approach_ui.py,
tests/test_par_approach_js.py, desktop.spec
**Interfaces:** render_controls(result, stale=False); map_payload(state,result)
-> {approach, inspection}; store setup separately from ephemeral computed data.
- [x] Write/run failing AppTest controls and payload invalidation tests and Node
  slider tests; expect missing interfaces before implementation.
- [x] Add navigation, threshold selection/elevation, apply button, map point mode,
  colored corridor and browser-local slider/profile/inspector. Preserve viewport.
- [x] Persist validated setup in CDPROJ; register modules for desktop packaging.
- [x] Run targeted tests plus JS syntax; expected all pass. Commit UI integration.

### Task 3: Export provenance, regression and deployment
**Files:** calculation_provenance.py, radar_core.py, par_diagnostics_export.py,
par_approach_export.py, tests/test_par_approach_exports.py,
docs/PAR_APPROACH.md, README.md, .github/workflows/desktop-build.yml
**Interfaces:** calculation metadata includes provenance; approach_zip(result,
analysis) -> bytes with CSV, GeoJSON, 300 DPI PNG, parameter JSON.
- [x] Write/run failing metadata/fingerprint/ZIP tests.
- [x] Implement shared provenance and exports; fix hardcoded scan schedule text.
- [x] Run `python -m pytest -q tests/`, compile Python and check Leaflet JS;
  expected zero failures. Commit tested implementation and user documentation.
- [ ] Independent whole-branch review; resolve blocking findings with regression tests.
- [ ] Open PR, verify CI, merge, confirm live app and desktop build status.

## Execution notes

Tasks 1–3 implementation was committed together because the numerical, map and
export interfaces are a single user workflow. Failing tests were observed before
the respective implementations. Independent review identified polygon obstacle
diagnosis, overlay overlap, widget lifecycle restoration and missing obstacle
provenance; fixes and regression tests were added before deployment.
