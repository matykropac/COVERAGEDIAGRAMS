# PAR approach corridor and point inspector

Approved scope: the user accepted the proposed runway approach corridor linked
to a point inspector, plus consistent export metadata. Implement and deploy in
the existing Streamlit/desktop app. Scenario management and measured-track
comparison are later work.

## User workflow

Add PŘIBLÍŽENÍ to the map sidebar. A computed PAR result is required. Select
an existing loaded runway and approach threshold, enter threshold elevation
AMSL (or explicitly use a labelled DEM estimate), glide angle, threshold crossing
height, length and total width. Defaults chosen for an editable scenario:
3 degrees, 15 m threshold crossing height, 20 km, 1,000 m width. These are not
regulatory design criteria. Geometry uses the actual displaced thresholds.

Evaluate nine cross-track samples every 100 m, including the centerline. Report
joint AZ/EL coverage, blockage, missing data and outside-domain separately.
Color the sampled corridor, draw a longitudinal terrain/flight profile, and move
an aircraft marker with a browser-local slider. Show AZ/EL model margins,
terrain clearance, sampling displacement and the limiting obstacle for the
selected centerline point. Map zoom and pan must survive slider movements.

Point mode allows a map click at a chosen AMSL height and displays the same
diagnosis. The current native polar cell is used, not interpolated binary
coverage; requested and sampled positions are distinguished. Diagnose the
saved result, and flag changed radar settings as stale. Outside-domain and
unknown DEM must never be shown as covered. Static AZ-only models cannot
claim a joint EL corridor.

## Approach

Extend the existing persistent Leaflet component and shared numerical engine.
No second map instance or alternative radar equation. New modules separate
point sampling, approach geometry/export and Streamlit controls. A dialog-only
view would separate the profile from the map; a standalone viewer would duplicate
state. The integrated sidebar plus map overlay implements the accepted workflow.

Use geodesic WGS84 positions, a scenario altitude law
`height_AMSL = threshold_AMSL + crossing_height + distance * tan(glide_angle)`.
The engine retains its effective-Earth geometry. The corridor samples one
sloping surface, not a certified 3D protection volume. Unknown terrain and
model assumptions remain explicit.

Exports: CSV sample table, vector GeoJSON, profile PNG at 300 DPI and shared
calculation metadata in ZIP. Include actual scan mode, diagram identity,
sampled DEM fingerprint and software revision. Preserve setup in CDPROJ.

No new runtime dependencies. Existing Python 3.12, NumPy, PyProj, Plotly,
Matplotlib, Streamlit and Leaflet are sufficient.
