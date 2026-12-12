<div align="center">

<img src="docs_github_io/assets/hero_network_animation.svg" alt="Accessibility Analysis — Live Dijkstra & Closest Facade Snapping Animation" width="100%"/>

<br/>

# 🎯 Accessibility Analysis (`v6.7.0`)
### *High-Precision Urban Network Accessibility, Closest Road-Facing Facade Snapping, 15-Minute City Isochrones & Pedshed Suite for QGIS 3 & QGIS 4*

[![QGIS 3 & 4 Ready](https://img.shields.io/badge/QGIS-3.22_--_4.99-22c55e.svg?style=for-the-badge&logo=qgis&logoColor=white)](https://plugins.qgis.org/)
[![Qt5 & Qt6 Compatible](https://img.shields.io/badge/Qt-5_%26_6_Compatible-2563eb.svg?style=for-the-badge&logo=qt&logoColor=white)](https://www.qt.io/)
[![CRS Standard](https://img.shields.io/badge/CRS-EPSG%3A5253_(TUREF_%2F_TM30)-10b981.svg?style=for-the-badge)](https://epsg.io/5253)
[![Languages](https://img.shields.io/badge/UI_Languages-EN_%7C_TR_%7C_ZH_%7C_ES_%7C_ID-ea580c.svg?style=for-the-badge)](#🌍-5-language-runtime-interface)
[![License: GPL v2+](https://img.shields.io/badge/License-GPL_v2%2B-3b82f6.svg?style=for-the-badge)](LICENSE)

[![DOI: 10.1287/opre.12.3.450](https://img.shields.io/badge/DOI-10.1287%2Fopre.12.3.450-1d4ed8?style=flat-square)](https://doi.org/10.1287/opre.12.3.450)
[![DOI: 10.1287/opre.16.5.955](https://img.shields.io/badge/DOI-10.1287%2Fopre.16.5.955-1d4ed8?style=flat-square)](https://doi.org/10.1287/opre.16.5.955)
[![DOI: 10.2747/0272-3638.18.6.521](https://img.shields.io/badge/DOI-10.2747%2F0272--3638.18.6.521-15803d?style=flat-square)](https://doi.org/10.2747/0272-3638.18.6.521)
[![DOI: 10.1016/j.healthplace.2005.11.001](https://img.shields.io/badge/DOI-10.1016%2Fj.healthplace.2005.11.001-15803d?style=flat-square)](https://doi.org/10.1016/j.healthplace.2005.11.001)
[![DOI: 10.1007/bf01386390](https://img.shields.io/badge/DOI-10.1007%2Fbf01386390-b45309?style=flat-square)](https://doi.org/10.1007/bf01386390)

**Author / Developer:** [Baran Adsuna](https://github.com/baranadsuna) • Dokuz Eylül University, Department of Urban and Regional Planning  
**Documentation Portal:** [https://baranadsuna.github.io/yesil_alan_erisimi](https://baranadsuna.github.io/yesil_alan_erisimi)

</div>

---

## 🌟 Why Accessibility Analysis?

**Accessibility Analysis** is an all-in-one urban network walkability, 15-minute city, pedshed, and P-median facility capacity analyzer for **QGIS 3.22+ and QGIS 4.x (Qt5 & Qt6)**.

Whether you are evaluating **Schools, Parks & Green Spaces, Healthcare Centers, Public Transit Stops, or Emergency Assembly Areas**, conventional GIS buffer tools and centroid-only network tools often produce severe spatial distortions on large urban blocks. **Accessibility Analysis** solves these real-world urban planning challenges out of the box:

<div align="center">
<img src="docs_github_io/assets/facade_snapping_animation.svg" alt="Closest Road-Facing Facade vs Legacy Centroid Snapping Animation" width="100%"/>
</div>

### 🆕 What's New in `v6.x`
1. **🗂️ Four independent pages — Route, Capacity, Time, Settings**: one shared road-network card, one context-aware run button, each page runs its own analysis.
2. **🏫 MPYY EK-2 capacity analysis**: facility capacity = facility area ÷ m²/person (Primary School 2.00 m²/person, Park 10.00 m²/person, …) or your own "X m² = Y persons" baseline. A 3,480 m² school at 2.00 m²/person serves 1,740 persons.
3. **👥 Equal population split (`v6.6.0`)**: the total population you enter is split equally across all destination blocks; each block's demand is compared with the facilities it reaches (nearest-facility assignment + E2SFCA, β = 0 gives classic 2SFCA).
4. **🚶 Per-facility pedshed (`v6.4.0`)**: each facility's own network catchment ÷ πR²; below 40% = *Isolated* (Leslie et al., 2007), written to `Pedshed_Pct`.
5. **⚡ Faster isochrones (`v6.3.0`)**: segment-wise buffering + cascaded union (synthetic 3 km grid: geometry stage 41.9 s → 3.2 s); the old "stuck at 87%" is gone.
6. **⏱️ Outward travel-time mode**: 5 / 10 / 15-minute road networks, isochrones and reached destinations.

See [CHANGELOG.md](CHANGELOG.md) for the full history.

### 🔧 Core Engine
1. **🏢 Closest Road-Facing Facade Snapping (`evaluate_building`)**:
   - Instead of snapping from a residential block's geometric center (`centroid`)—which can accidentally snap to a back street and add `+150 m` of false detour—the engine samples every `5 m` along all facades of each residential block/building and connects from the **road-facing facade that yields the shortest street-network walking distance to the target facility**.
2. **🟩 Colored Residential Block Polygons & Non-Overlapping Isochrones**:
   - Directly colors reached residential blocks and buildings in **Vibrant Green (`#16a34a`, `0–250 m`)**, **Lime (`#65a30d`)**, **Amber (`#eab308`, `250–500 m`)**, and **Red (`#dc2626`, Unreached)**.
   - Automatically removes small interior block courtyard holes and subtracts inner isochrone rings (`disp_geom.difference(prev_iso_geom)`) so outer yellow/red rings never muddy the inner `0–250 m` green catchment.
3. **🛣 Automatic Planar Road Noding & T-Junction Gap Healing**:
   - Automatically splits intersecting street lines (`node_crossings=True`), heals `<= 15 m` digitizing undershoots and local T-junction gaps (`only_disconnected=False`), and connects polygon facilities to **all surrounding streets within `<= 35 m` frontage**.

---

## 🖥️ User Interface & Multilingual Support

<table>
<tr>
<td width="45%" align="center">
<img src="docs_github_io/assets/gui_v6.png" alt="Accessibility Analysis v6.6.0 English GUI — Capacity page" width="380"/>
<br/>
<sub><b>Figure 1:</b> v6.6.0 Capacity page (English default) with MPYY EK-2 preset, equal population split and 5-language selector.</sub>
</td>
<td width="55%" valign="top">

### 🌍 5-Language Runtime Interface
While all plugin metadata, menus, code, and default startup settings are **100% English**, the top-right dropdown switches the entire interface, layer names, and HTML audit reports instantaneously across **5 languages**:
- 🇬🇧 **English** (`en` — *Default*)
- 🇹🇷 **Türkçe** (`tr`)
- 🇨🇳 **简体中文** (`zh` — *Simplified Chinese*)
- 🇪🇸 **Español** (`es` — *Spanish*)
- 🇮🇩 **Bahasa Indonesia** (`id` — *Indonesian*)

### 📦 Generated Output Layers (Grouped per Run)
- **Route:** `From – Origin Points`, `To – Reached Locations / Areas`, `Service Roads – {T} m`, `Walking Isochrones`, `Euclidean Buffers`, `Road Network Routes`
- **Capacity:** `From – Capacity Status` (`Area_m2`, `Capacity`, `Assigned_P`, `Load_Pct`, `Cap_Diff`, `Cap_Status`, `FCA_R`, `Pedshed_Pct`) and `To – Demand & Adequacy` (`Population`, `Dist_m`, `FCA_Score`, `Cap_Status`)
- **Time:** `From – Travel-Time Origins`, `Outward Travel-Time Road Network`, `Travel-Time Isochrones`, `To – Reached Within Time`
- **Audit (optional):** facade-to-road connectors, repaired network bridges, access points

</td>
</tr>
</table>

---

## 📐 Mathematical Formulation

### 1. Closest Road-Facing Facade Shortest Path
For a residential block or building $B_i$ with boundary perimeter $\partial B_i$ sampled at $5\text{ m}$ intervals $\mathcal{F}_i = \{f_1, f_2, \dots, f_m\}$ and candidate road segments $e = (u, v) \in \mathcal{E}$ within snap radius $R_{\max}$:

$$d_{\text{walk}}(B_i, \mathcal{J}) = \min_{f_k \in \mathcal{F}_i} \;\min_{e=(u,v) \in \mathcal{E}(f_k)} \Big( \min\big(d(u) + \alpha L_e,\; d(v) + (1-\alpha)L_e\big) + \gamma \cdot \|f_k - \pi_e(f_k)\|_2 \Big)$$

where $\pi_e(f_k)$ is the orthogonal projection of facade point $f_k$ onto street edge $e$ at fraction $\alpha \in [0, 1]$, and $\gamma \in \{0, 1\}$ controls whether the lateral setback offset is added (`0` by default in facade mode).

### 2. Exact Mid-Street Edge Truncation
Boundary street segments $(u, v)$ of length $L_e$ are clipped at the exact metric threshold budget $T$:

$$f_u = \max\left(0, \min\left(1, \frac{T - d(u)}{L_e}\right)\right), \quad f_v = \max\left(0, \min\left(1, \frac{T - d(v)}{L_e}\right)\right)$$

### 3. Pedshed Walkability Efficiency Ratio & P-Median Demand Allocation
Compares actual pedestrian network catchment area $A_{\text{network}}(T)$ against the Euclidean benchmark circle $A_{\text{circle}}(T) = \pi T^2$:

$$\text{Pedshed}(T) = \left(\frac{A_{\text{network}}(T)}{A_{\text{circle}}(T)}\right) \times 100\%, \qquad W_j = \sum_{i \in \mathcal{A}_j} w_i, \qquad \bar{d}_j = \frac{1}{|\mathcal{A}_j|} \sum_{i \in \mathcal{A}_j} d_{\text{walk}}(B_i, j)$$

---

## 📚 Academic References (Verified Real DOIs)

Every academic reference cited in the plugin and HTML audit report is verified via Crossref:
1. **Hakimi, S. L. (1964).** *Optimum Locations of Switching Centers and the Absolute Centers and Medians of a Graph*. Operations Research, 12(3), 450–459. [`doi:10.1287/opre.12.3.450`](https://doi.org/10.1287/opre.12.3.450)
2. **Teitz, M. B., & Bart, P. (1968).** *Heuristic Methods for Estimating the Generalized Vertex Median of a Weighted Graph*. Operations Research, 16(5), 955–961. [`doi:10.1287/opre.16.5.955`](https://doi.org/10.1287/opre.16.5.955)
3. **Talen, E. (1997).** *The Social Equity of Urban Service Distribution: An Exploration of Park Access in Pueblo, Colorado, and Macon, Georgia*. Urban Geography, 18(6), 521–541. [`doi:10.2747/0272-3638.18.6.521`](https://doi.org/10.2747/0272-3638.18.6.521)
4. **Leslie, E., Coffee, N., Frank, L., Owen, N., Bauman, A., & Hugo, G. (2007).** *Walkability of local communities: Using geographic information systems to objectively assess relevant environmental attributes*. Health & Place, 13(1), 111–122. [`doi:10.1016/j.healthplace.2005.11.001`](https://doi.org/10.1016/j.healthplace.2005.11.001)
5. **Dijkstra, E. W. (1959).** *A note on two problems in connexion with graphs*. Numerische Mathematik, 1(1), 269–271. [`doi:10.1007/bf01386390`](https://doi.org/10.1007/bf01386390)

---

## 🛠️ Installation & Verification

### Install in QGIS
1. Download the latest release ZIP from [`releases/`](releases/) or install via **QGIS > Plugins > Manage and Install Plugins > Install from ZIP**.
2. Or copy `src/network_analizi` directly to:
   - **Windows:** `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\network_analizi`
   - **Linux:** `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/network_analizi`
   - **macOS:** `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/network_analizi`
3. Enable **Accessibility Analysis** in the QGIS Plugin Manager.

### Run Automated Test Suite (Headless PyQGIS & Qt5/Qt6 Audit)
```powershell
& "C:\Program Files\QGIS 3.44.14\bin\python-qgis-ltr.bat" -m unittest discover -s src/network_analizi/tests -v
```

---

## 📄 License

Licensed under the **GNU General Public License v2.0 or later (GPL-2.0-or-later)** / **GPL-3.0**. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for details.
