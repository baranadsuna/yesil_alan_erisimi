# -*- coding: utf-8 -*-
"""
Smoke test verifying imports, threshold parsing, target facility blue point symbology,
100% English defaults, and 5-language report generation in EPSG:5253.
"""
import importlib
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
PKG = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_QGS_APP = None


def setUpModule():
    global _QGS_APP
    if QgsApplication.instance() is None:
        _QGS_APP = QgsApplication([], False)
        _QGS_APP.initQgis()


class TestSmoke(unittest.TestCase):
    def test_imports(self):
        for mod in (
            "compat",
            "i18n",
            "network",
            "report",
            "outputs",
            "analysis_task",
            "gui_dialog",
            "green_access_plugin",
        ):
            importlib.import_module(f"{PKG}.{mod}")

    def test_parse_thresholds(self):
        g = importlib.import_module(f"{PKG}.gui_dialog")
        self.assertEqual(g.parse_thresholds("500"), [500.0])
        self.assertEqual(g.parse_thresholds("1000, 300;500 m"), [300.0, 500.0, 1000.0])
        self.assertEqual(g.parse_thresholds("1.000, 2.500"), [1000.0, 2500.0])
        self.assertEqual(g.parse_thresholds("0.5, 250"), [0.5, 250.0])
        with self.assertRaises(ValueError):
            g.parse_thresholds("abc")
        with self.assertRaises(ValueError):
            g.parse_thresholds("1,2,3,4,5,6,7,8,9,10,11,12")

    def test_facility_pedshed_ratio(self):
        # pedshed_j = A_network / (pi R^2) x 100 (guide 8B.3); a 1000 m reached street with a
        # 25 m road buffer gives 1000*50 + pi*25^2 m^2 against a 500 m circle.
        import math
        at = importlib.import_module(f"{PKG}.analysis_task")
        task = at.AnalysisTask({}, {}, QgsCoordinateReferenceSystem("EPSG:5253"), QgsProject.instance().transformContext())
        res = {"thresholds": [500.0], "fac_pieces": {1: [(0.0, 0.0, 1000.0, 0.0)], 2: []}}
        ped = task._facility_pedshed(res, 25.0)
        expected = (1000.0 * 50.0 + math.pi * 25.0 ** 2) / (math.pi * 500.0 ** 2) * 100.0
        self.assertAlmostEqual(ped[1], expected, delta=0.1)
        self.assertEqual(ped[2], 0.0)
        self.assertNotIn("fac_pieces", res)

    def test_capacity_layer_area_in_m2(self):
        # A 3,480 m2 school with MPYY primary school (2 m2/person) serves 1,740 persons; area in m2.
        net = importlib.import_module(f"{PKG}.network")
        outputs = importlib.import_module(f"{PKG}.outputs")
        rep = importlib.import_module(f"{PKG}.report")
        school = QgsGeometry.fromWkt("POLYGON((0 0, 60 0, 60 58, 0 58, 0 0))")  # 3,480 m2
        parks = [{"id": 1, "centroid": (30.0, 29.0), "ring": [(60.0, 29.0)], "area_m2": school.area()}]
        roads = [(1, [(70, -500), (70, 500)])]
        blds = [(10, 120.0, 0.0, 1.0, [(80.0, 0.0)], 2000.0), (11, 120.0, 50.0, 1.0, [(80.0, 50.0)], 9000.0)]
        params = {"analysis_mode": "capacity_only", "thresholds": [500.0], "total_population": 1000.0,
                  "mpyy_preset": "primary_school", "max_snap": 50.0}
        res = net.analyze(roads, parks, blds, params)
        res["park_geoms"] = {1: school}
        res["bldg_geoms"] = {}
        proj = QgsProject.instance()
        proj.setCrs(QgsCoordinateReferenceSystem("EPSG:5253"))
        outputs.build_layers(res, params, QgsCoordinateReferenceSystem("EPSG:5253"), proj, "Cap", lang="tr")
        f = next(proj.mapLayersByName("Nereye – Kapasite Durumu")[0].getFeatures())
        self.assertAlmostEqual(f["Area_m2"], 3480.0, places=1)
        self.assertAlmostEqual(f["Capacity"], 1740.0, places=1)
        pops = sorted(g["Population"] for g in proj.mapLayersByName("Nereden – Talep ve Yeterlilik")[0].getFeatures())
        self.assertEqual(pops, [500.0, 500.0])  # equal split despite 2,000 vs 9,000 m2 blocks
        self.assertIn("Alan (m²)", rep.build_report_html(res, params, 1.0, "EPSG:5253", lang="tr"))
        proj.clear()

    def test_report_and_labels_multilingual(self):
        net = importlib.import_module(f"{PKG}.network")
        rep = importlib.import_module(f"{PKG}.report")
        out = importlib.import_module(f"{PKG}.outputs")

        roads = [(i, [(0, i * 100), (400, i * 100)]) for i in range(5)] + [
            (10 + i, [(i * 100, 0), (i * 100, 400)]) for i in range(5)
        ]
        params = {
            "thresholds": [200, 500],
            "gap_tol": 15,
            "node_crossings": True,
            "use_weight": True,
            "weight_label": "population",
            "max_snap": 100,
        }
        res = net.analyze(
            roads,
            [{"id": 1, "centroid": (0, 0), "ring": [], "area_m2": 25000.0}],
            [(1, 100, 100, 3.0), (2, 400, 400, 7.0)],
            params,
        )

        # English Report (default)
        html_en = rep.build_report_html(res, params, 1.23, "EPSG:5253 Standard", lang="en")
        self.assertIn("Reached To", html_en)
        self.assertIn("Zero Hallucination Standard", html_en)
        self.assertIn("10.1287/opre.12.3.450", html_en)

        # Turkish Report
        html_tr = rep.build_report_html(res, params, 1.23, "EPSG:5253 Standardı", lang="tr")
        self.assertIn("Erişen Nereden", html_tr)
        self.assertIn("%", html_tr)

        # Chinese Report
        html_zh = rep.build_report_html(res, params, 1.23, "EPSG:5253", lang="zh")
        self.assertIn("可达终点", html_zh)

        # Spanish Report
        html_es = rep.build_report_html(res, params, 1.23, "EPSG:5253", lang="es")
        self.assertIn("Destinos Alcanzados", html_es)

        # Indonesian Report
        html_id = rep.build_report_html(res, params, 1.23, "EPSG:5253", lang="id")
        self.assertIn("Tujuan Terjangkau", html_id)

        # Formatting
        self.assertEqual(rep.fmt_num(12345.678, 1, lang="tr"), "12.345,7")
        self.assertEqual(rep.fmt_num(12345.678, 1, lang="en"), "12,345.7")

        labels_en, none_lbl, _ = out.class_labels([300, 500, 1000], lang="en")
        self.assertEqual(labels_en, ["0–300 m", "300–500 m", "500–1000 m"])
        self.assertIn("Unreached", none_lbl)
        self.assertEqual(len(out.threshold_colors(3)), 3)

    def test_isolated_outputs_from_to_and_4page_gui(self):
        out = importlib.import_module(f"{PKG}.outputs")
        g = importlib.import_module(f"{PKG}.gui_dialog")

        crs = QgsCoordinateReferenceSystem("EPSG:5253")
        proj = QgsProject.instance()
        proj.clear()
        proj.setCrs(crs)

        park_poly = QgsGeometry.fromPolygonXY([[
            QgsPointXY(500000, 4250000),
            QgsPointXY(500050, 4250000),
            QgsPointXY(500050, 4250050),
            QgsPointXY(500000, 4250050),
            QgsPointXY(500000, 4250000),
        ]])
        road_line = QgsGeometry.fromPolylineXY([QgsPointXY(500000, 4250000), QgsPointXY(500200, 4250000)])
        base_result = {
            "thresholds": [250.0, 500.0],
            "buildings": [(1, 500100.0, 4250000.0, 10.0, 120.0, 1, 4.0)],
            "bldg_geoms": {},
            "service": {250.0: [(1, road_line, 120.0, 1)]},
            "polygons": {},
            "circles": {},
            "park_geoms": {1: park_poly},
            "allocations": {
                1: {
                    "name": "Fac1",
                    "area_m2": 2500.0,
                    "buildings": 1,
                    "weight": 10.0,
                    "mean_dist": 120.0,
                    "cap_status": "within_capacity",
                }
            },
            "building_connectors": [],
            "bridges": [],
            "access_points": [(1, 500025.0, 4250000.0, 0.0)],
            "stats": {"speed_mps": 1.333, "capacity_enabled": False, "total_capacity": 0.0},
        }
        # 1. Pure route_access -> Blue Point From layer + Route lines, NO capacity layers
        route_res = dict(base_result, analysis_mode="route_access")
        created_route = out.build_layers(
            route_res,
            {"analysis_mode": "route_access", "generate_polygons": False, "generate_circles": False, "add_debug": False},
            crs,
            proj,
            "Test Route Group",
            lang="en",
        )
        self.assertEqual(created_route[0], "From – Origin Points")
        self.assertIn("Road Network Routes", created_route)
        self.assertNotIn("From – Capacity Status", created_route)
        pt_layers = proj.mapLayersByName("From – Origin Points")
        self.assertEqual(len(pt_layers), 1)
        sym = pt_layers[0].renderer().symbol()
        self.assertEqual(sym.color().name().lower(), "#2563eb")
        self.assertAlmostEqual(sym.size(), 3.0)
        proj.clear()

        # 2. Standalone capacity_only -> ONLY From Capacity Status + To Demand & Adequacy (NO road route lines!)
        cap_res = dict(base_result, analysis_mode="capacity_only")
        cap_res["stats"] = {"speed_mps": 1.333, "capacity_enabled": True, "total_capacity": 100.0}
        cap_res["allocations"] = {
            1: {
                "name": "Fac1",
                "area_m2": 2500.0,
                "buildings": 1,
                "weight": 200.0,
                "capacity": 100.0,
                "load_ratio": 2.0,
                "load_pct": 200.0,
                "cap_diff": 100.0,
                "cap_status": "overcapacity",
                "mean_dist": 120.0,
                "catchment_demand": 180.0,
                "supply_ratio_r": 0.55,
            }
        }
        created_cap = out.build_layers(
            cap_res,
            {"analysis_mode": "capacity_only", "generate_polygons": False, "generate_circles": False, "add_debug": False},
            crs,
            proj,
            "Test Capacity Group",
            lang="en",
        )
        self.assertEqual(created_cap[0], "From – Capacity Status")
        self.assertIn("To – Demand & Adequacy", created_cap)
        self.assertNotIn("Road Network Routes", created_cap)
        cap_lyr = proj.mapLayersByName("From – Capacity Status")[0]
        self.assertEqual(cap_lyr.renderer().classAttribute(), "Cap_Status")
        proj.clear()

        # 3. Outward Travel-Time mode -> 0-5 min, 5-10 min, 10-15 min labels
        time_labels, time_none, _ = out.time_class_labels([5, 10, 15], [400.0, 800.0, 1200.0], lang="en")
        self.assertEqual(time_labels, ["0–5 min (400 m)", "5–10 min (800 m)", "10–15 min (1200 m)"])
        self.assertIn("15 min", time_none)

        # 4. Verify 4-Tab GUI startup (English default), From/To labels & Nereden/Nereye in TR
        dlg = g.GreenAccessDockWidget(None)
        self.assertEqual(dlg._current_lang, "en")
        self.assertEqual(dlg.windowTitle(), "Accessibility Analysis")
        self.assertEqual(dlg.tabs.count(), 4)
        self.assertIn("From", dlg.lbl_parks.text())
        self.assertIn("To", dlg.lbl_buildings.text())

        tr_idx = dlg.cmb_lang.findData("tr")
        dlg.cmb_lang.setCurrentIndex(tr_idx)
        self.assertIn("Nereye", dlg.lbl_parks.text())
        self.assertIn("Nereden", dlg.lbl_buildings.text())

        p_idx = dlg.cmb_mpyy_preset.findData("primary_school")
        self.assertGreaterEqual(p_idx, 0)
        dlg.cmb_mpyy_preset.setCurrentIndex(p_idx)
        self.assertAlmostEqual(dlg.spn_ref_area.value(), 5000.0, places=1)
        b_idx = dlg.cmb_travel_mode.findData("bike")
        dlg.cmb_travel_mode.setCurrentIndex(b_idx)
        self.assertAlmostEqual(dlg.spn_tt_speed.value(), 15.0, places=1)
        dlg.close()

        # 5. Verify metadata.txt passes strict QGIS ConfigParser interpolation check at v6.2.0
        import configparser
        cp = configparser.ConfigParser()
        meta_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "metadata.txt")
        cp.read(meta_path, encoding="utf-8")
        for sec in cp.sections():
            for _k, _v in cp.items(sec):
                pass
        self.assertEqual(cp.get("general", "name"), "Accessibility Analysis")
        self.assertEqual(cp.get("general", "version"), "6.6.0")
        self.assertEqual(cp.get("general", "supportsQt6"), "True")


if __name__ == "__main__":
    unittest.main()
