# Changelog — Green Space Accessibility & Pedshed Analysis

## [6.7.0] - 2026-12-12
### Fixed (capacity methodology)
- **Block adequacy now comes from the block's own 2SFCA score**, the same logic as the PLN 3113 plugin: score = sum_j (C_j / D_j) w(d_ij), C_j = facility area / (m²/person). Score >= 1 means the facilities the block reaches meet the EK-2 standard for its population ("Adequate"), below 1 is "Inadequate". Before, every block simply copied the status of its single nearest facility, so a block reaching two schools with spare room was painted red when its nearest one was overloaded.
- **Blocks beyond the walking distance were shown as "Within Capacity"** (they inherited the nearest facility's status even when out of reach). They are now "Unreached".
- **Population field was ignored when a total population was entered.** If a population field is chosen on the destination layer it is now kept and scaled to the entered total (`field_scaled`); without a field the equal split stays.

### Added
- `education_total` preset: EK-2 whole education category (kindergarten + primary + middle + high school) = 6.5 m²/person (6.6 above 150,000). Use it when the facility layer holds all school types; `primary_school` (2 m²/person) only fits a layer of primary schools. Example: 65,000 people need 65,000 x 6.5 = 422,500 m² of education area, not 130,000 m².
- Report lines: EK-2 need vs supply (population x m²/person against total facility area) and the share of population in adequate blocks with the population-weighted mean score.

### Changed
- E2SFCA beta default 1.0 -> 0.0 (classic 2SFCA, no distance decay), matching the MPYY radius logic: inside the radius a facility counts fully.

## [6.6.0] - 2026-12-11
### Changed
- **Population distribution**: the total population entered on the Capacity page is split **equally** across all destination features (every block gets the same number of people) instead of proportionally to block area. Labels updated in all 5 languages.
- Facility area is reported in **m²** (`Area_m2`, report column "Area (m²)") instead of hectares.
- Demand layer field `Pop_AreaW` renamed to `Population`.

## [6.4.0] - 2026-12-11
### Fixed (methodology)
- **Facility "Isolated" status**: was assigned when a facility had no destination for which it was the nearest one (so every facility was "Isolated" when no To layer was chosen). It now follows the pedshed definition: each facility's own network catchment at the largest distance, divided by the circle area pi R^2; below 40% = Isolated (Leslie et al., 2007). The ratio is written to a new `Pedshed_Pct` field and shown next to the status in the report.
- **E2SFCA beta = 0** (classic 2SFCA) was impossible: the spin box started at 0.1 and `0 or 1.5` silently turned 0 into 1.5. Beta 0 is now accepted; panel default is 1.0.

### Changed
- "Include snap / connection distance" is on by default so network distances d_ij include the connection legs (saved settings are kept).
- The capacity report states the E2SFCA decay used (beta, d0) and warns when more than 250 facilities forced the nearest-facility approximation.

## [6.3.0] - 2026-12-10
### Fixed
- Travel-time runs appeared frozen at ~87%: isochrone polygons were built by buffering one huge multi-line collection in a single GEOS call. Segments are now buffered individually and dissolved with a cascaded union (synthetic 3 km grid benchmark: geometry stage 41.9 s → 3.2 s). Progress now advances and cancel is honoured during this stage.

### Changed
- Output symbology: route network lines 0.5 mm; facility (From) points 3 mm; residential / demand (To) points 1 mm.
- Turkish UI, layer names and report: the "Nereden" and "Nereye" labels were swapped (facility layers are now labelled "Nereye", residential layers "Nereden"). Analysis logic is unchanged.
- New plugin icon: a single network pin on a transparent background.
- Isochrone / Euclidean-buffer layer names no longer repeat the unit (e.g. "400 / 800 / 1200 m m", "5 / 10 / 15 dk m").

## [6.2.0] - 2026-12-10

### Changed
- **Redesigned dock UI**: dark header card, shared road-network card with live feature count and EPSG:5253 check, underline tab navigation, white section cards with numbered step badges, per-page intro notes, preset chips that highlight the active preset, custom checkboxes / dropdowns / spin boxes, and a sticky footer with a slim progress bar.
- **One context-aware run button**: the footer button follows the active page (blue Route, amber Capacity, green Time); on the Settings page it runs the last analysis page you used. The duplicate per-page run buttons were removed.
- Each page now scrolls on its own, so the tab bar and the run button stay visible.
- Long checkbox captions wrap instead of pushing the narrow dock wider than its panel.
- Plugin source folder renamed from `yesil_alan_erisimi` to `network_analizi`.

### Fixed
- Field overrides (population weight, capacity, name) were silently ignored when the Capacity or Time page used a layer other than the Route page's; they now apply to any layer that has the field.
- Saving the report as HTML wrote a full HTML document nested inside another one; it now saves the original report once, with a UTF-8 header.
- The toolbar button was not checkable, so it never showed whether the panel was open; it now stays in sync with the panel (toolbar, close button, View > Panels).
- `QgsMapLayerComboBox.setFilters()` deprecation warnings on QGIS 3.34+ (layer filters are now passed as `Qgis.LayerFilters`).
- Missing `Optional` import in `analysis_task.py`; unused imports removed.
- Language switching no longer relies on matching hard-coded report text to decide whether to refresh the report.

## [5.1.0] - 2026-11-12

### Added
- **5-Language Multilingual Support**: Dynamic runtime language selector in dialog header for English (`en`), Turkish (`tr`), Chinese (`zh`), Spanish (`es`), and Indonesian (`id`).
- **PLN311 Topological Network Graph Engine**: Hardened primal network graph with O(1) spatial hashing, topological gap healing for dead-ends and T-junctions, and planar crossing noding.
- **P-Median Facility Allocation**: Added residential demand load tracking (`Served_Bld`, `Served_Pop`, `Mean_Dist`) per green space to identify over-demanded vs underutilized parks.
- **Pedshed Walkability Coverage Ratio**: Automated ratio calculation ($\text{Area}_{\text{network}} / \text{Area}_{\text{circle}} \times 100\%$) classifying pedestrian catchments into High Walkability ($\ge 40\%$) vs Isolated ($< 40\%$).
- **Benchmark Euclidean Circular Buffers**: Generates comparative circular buffer zones (WHO / MPYY 500m/1000m standards) with dashed visual boundary styling.
- **Academic Governance & Verified Real DOIs**: Full integration with `doi_dogrula.py` verified citations (Hakimi 1964, Teitz & Bart 1968, Talen 1997, Leslie et al. 2007, Dijkstra 1959).
- **EPSG:5253 Standard Enforcement**: Built-in validation and CRS recommendation for TUREF / TM30.
- **Unit Test Suite**: Added `test_i18n.py` verifying all string keys across 5 languages and updated `test_smoke_stub.py`.

### Changed
- Standardized UI and code identifiers to 100% English default.
- Upgraded `metadata.txt` to include `qgisMaximumVersion=4.99`, `supportsQt6=True`, and official repository links.
- Updated author metadata to Baran Adsuna.

## [5.0.0] - Legacy Initial Version
- Initial non-blocking `QgsTask` implementation with multi-source Dijkstra and mid-street edge clipping.
