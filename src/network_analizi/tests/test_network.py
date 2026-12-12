# -*- coding: utf-8 -*-
"""Core headless unit tests for RoadNetwork and facade-based accessibility: python -m unittest discover -s tests"""
import os
import sys
import math
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mpyy_standards as M  # noqa: E402
import network as N  # noqa: E402


def grid_roads(n=5, step=100.0):
    lines, rid = [], 0
    for i in range(n):
        lines.append((rid, [(0, i * step), ((n - 1) * step, i * step)])); rid += 1
        lines.append((rid, [(i * step, 0), (i * step, (n - 1) * step)])); rid += 1
    return lines


class TestNetwork(unittest.TestCase):
    def test_grid_distance(self):
        net = N.RoadNetwork()
        net.add_lines(grid_roads(), node_crossings=True)
        self.assertEqual(net.component_count(), 1)
        src = net.add_source_point(0, 0, 10)
        dist, lab = net.dijkstra([(src[0], 0.0, "P")], 1000)
        c, l, _ = net.evaluate_point(300, 300, dist, lab, 10)
        self.assertAlmostEqual(c, 600.0, places=3)
        self.assertEqual(l, "P")

    def test_no_noding_means_no_junction(self):
        net = N.RoadNetwork()
        net.add_lines(grid_roads(), node_crossings=False)
        self.assertGreater(net.component_count(), 1)  # no junction node at crossing

    def test_mid_edge_source_exact(self):
        net = N.RoadNetwork()
        net.add_lines([(1, [(0, 0), (1000, 0)])])
        src = net.add_source_point(500, 30, 100)       # mid-edge, 30 m lateral offset
        self.assertAlmostEqual(src[1], 30.0)
        dist, lab = net.dijkstra([(src[0], 0.0, "P")], 1000)
        c, _, _ = net.evaluate_point(700, 0, dist, lab, 10)
        self.assertAlmostEqual(c, 200.0, places=3)
        pieces, tot = net.service_pieces(dist, lab, [100])
        self.assertAlmostEqual(tot[100], 200.0, places=3)  # 100 left + 100 right

    def test_gap_node_bridge(self):
        net = N.RoadNetwork()
        net.add_lines([(1, [(0, 0), (100, 0)]), (2, [(110, 0), (200, 0)])])
        self.assertEqual(net.component_count(), 2)
        nn, ns = net.heal_gaps(15.0)
        self.assertEqual((nn, ns), (1, 0))
        self.assertEqual(net.component_count(), 1)
        self.assertAlmostEqual(net.bridges[0][4], 10.0)

    def test_gap_too_wide_not_bridged(self):
        net = N.RoadNetwork()
        net.add_lines([(1, [(0, 0), (100, 0)]), (2, [(130, 0), (200, 0)])])
        self.assertEqual(net.heal_gaps(15.0), (0, 0))
        self.assertEqual(net.component_count(), 2)

    def test_gap_t_junction(self):
        net = N.RoadNetwork()
        net.add_lines([(1, [(0, 0), (200, 0)]), (2, [(100, 12), (100, 100)])])
        nn, ns = net.heal_gaps(15.0)
        self.assertEqual((nn, ns), (0, 1))
        self.assertEqual(net.component_count(), 1)
        src = net.add_source_point(100, 100, 5)
        dist, lab = net.dijkstra([(src[0], 0.0, "P")], 1000)
        c, _, _ = net.evaluate_point(0, 0, dist, lab, 5)
        self.assertAlmostEqual(c, 88 + 12 + 100, places=3)

    def test_only_disconnected_avoids_shortcut(self):
        # U-shaped connected network: two vertical arms 10 m apart, but in same component
        roads = [(1, [(0, 0), (0, 100), (10, 100)]), (2, [(10, 100), (10, 0)])]
        a = N.RoadNetwork(); a.add_lines(roads)
        self.assertEqual(a.heal_gaps(15.0, True), (0, 0))
        b = N.RoadNetwork(); b.add_lines(roads)
        self.assertEqual(sum(b.heal_gaps(15.0, False)), 1)

    def test_partial_pieces_and_threshold_clip(self):
        net = N.RoadNetwork()
        net.add_lines([(1, [(0, 0), (300, 0)])])
        s = net.add_source_point(0, 0, 5)
        dist, lab = net.dijkstra([(s[0], 0.0, "P")], 250)
        pieces, tot = net.service_pieces(dist, lab, [100, 250])
        self.assertAlmostEqual(tot[100], 100.0)
        self.assertAlmostEqual(tot[250], 250.0)

    def test_analyze_end_to_end(self):
        roads = grid_roads()
        parks = [{"id": 7, "centroid": (0, 0), "ring": []}]
        blds = [(1, 100, 100, 5.0), (2, 400, 400, 20.0), (3, 5000, 5000, 1.0)]
        r = N.analyze(roads, parks, blds,
                      {"thresholds": [250, 500], "gap_tol": 15, "node_crossings": True,
                       "max_snap": 50, "include_offset": True})
        by = {b[0]: b for b in r["buildings"]}
        self.assertAlmostEqual(by[1][4], 200.0, places=3)
        self.assertIsNone(by[2][4])           # 800 m > 500
        self.assertIsNone(by[3][6])           # unsnapped to road network
        st = r["stats"]
        self.assertEqual(st["buildings_unsnapped"], 1)
        self.assertEqual(st["per_threshold"][250]["buildings"], 1)
        self.assertAlmostEqual(st["per_threshold"][500]["weight"], 5.0)

    def test_cancel(self):
        net = N.RoadNetwork(cancelled=lambda: True)
        with self.assertRaises(N.Cancelled):
            net.add_lines(grid_roads(40))

    def test_facade_closest_road_to_facility(self):
        # Image 2 scenario:
        # School at (0, 104).
        # Top road (y=104) goes directly from school (0,104) to (200,104) -> at x=180, dist=180m (<=250m GREEN).
        # Right road (x=203) goes around a long detour -> dist ~ 350m (>250m YELLOW).
        # Block rectangle: x in [140, 200], y in [0, 100]. Centroid=(170, 50).
        # Centroid (170, 50) is geometrically closer to Right road (33m) than Top road (54m),
        # but the block's top facade (y=100) faces the Top road (4m away, 180m from school)!
        roads = [
            (1, [(0, 104), (200, 104)]),
            (2, [(0, 104), (0, -150), (203, -150), (203, 100)]),
        ]
        parks = [{"id": 1, "centroid": (0, 104), "ring": [(0, 104)]}]
        facade_pts = [
            (140, 0), (170, 0), (200, 0),
            (200, 25), (200, 50), (200, 75), (200, 100),
            (180, 100), (160, 100), (140, 100),
            (140, 75), (140, 50), (140, 25),
        ]
        blds = [(10, 170.0, 50.0, 100.0, facade_pts)]
        r = N.analyze(
            roads,
            parks,
            blds,
            {
                "thresholds": [250, 500],
                "gap_tol": 15,
                "node_crossings": True,
                "max_snap": 100,
                "include_offset": False,
                "bldg_mode": "facade",
            },
        )
        b_res = r["buildings"][0]
        conn = r["building_connectors"][0]
        # Must pick the top facade (fy == 100) facing the top road (y=104) at x=140 -> 140m <= 250m!
        self.assertLessEqual(b_res[4], 250.0)
        self.assertAlmostEqual(b_res[4], 140.0, places=1)
        self.assertAlmostEqual(conn[4], 100.0, places=1)  # fy on top facade
        self.assertAlmostEqual(conn[6], 104.0, places=1)  # qy on top road
        self.assertEqual(r["stats"]["per_threshold"][250]["buildings"], 1)

    def test_equal_population_and_dynamic_capacity_scaling(self):
        # Total population is split equally across destination features, regardless of block size
        pops, mode = M.distribute_population_equal(4, 400.0)
        self.assertEqual(mode, "equal_per_feature")
        self.assertEqual(pops, [100.0, 100.0, 100.0, 100.0])
        self.assertEqual(M.distribute_population_equal(0, 400.0), ([], "none"))

        # Custom reference baseline: 500 m² = 100 persons
        self.assertAlmostEqual(M.scale_facility_capacity(500.0, 500.0, 100.0), 100.0, places=4)
        self.assertAlmostEqual(M.scale_facility_capacity(700.0, 500.0, 100.0), 140.0, places=4)
        self.assertAlmostEqual(M.scale_facility_capacity(2000.0, 500.0, 100.0), 400.0, places=4)

        # MPYY EK-2 primary school across population brackets
        ra0, rc0, m0 = M.preset_baseline("primary_school", 50000.0)
        self.assertEqual((ra0, m0), (5000.0, 2.0))
        self.assertAlmostEqual(rc0, 2500.0, places=4)
        ra3, rc3, m3 = M.preset_baseline("primary_school", 600000.0)
        self.assertEqual((ra3, m3), (5000.0, 2.03))
        self.assertAlmostEqual(rc3, 5000.0 / 2.03, places=2)

    def test_population_field_scaled_and_education_total_preset(self):
        pops, mode = M.distribute_population_by_field([100.0, 300.0], 2000.0)
        self.assertEqual(mode, "field_scaled")
        self.assertEqual(pops, [500.0, 1500.0])
        _ra, _rc, m2pp = M.preset_baseline("education_total", 65000.0)
        self.assertEqual(m2pp, 6.5)
        self.assertAlmostEqual(65000.0 * m2pp, 422500.0, places=3)

    def test_block_adequacy_uses_2sfca_score_not_nearest_load(self):
        # Two schools of 1000 m2 at 2 m2/person -> 500 persons each; 4 blocks x 250 persons = 1000.
        # Every block reaches both schools, so supply exactly meets the standard everywhere, even though
        # nearest-facility assignment sends 3 of the 4 blocks to the left school (750 > 500).
        roads = [(1, [(0, 0), (400, 0)])]
        parks = [
            {"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 1000.0},
            {"id": 2, "centroid": (400, 0), "ring": [(400, 0)], "area_m2": 1000.0},
        ]
        blds = [(10 + k, x, 0.0, 1.0, [(x, 0.0)], 1000.0) for k, x in enumerate((50.0, 100.0, 150.0, 300.0))]
        res = N.analyze(roads, parks, blds, {
            "analysis_mode": "capacity_only", "thresholds": [500], "total_population": 1000.0,
            "mpyy_preset": "custom", "ref_area_m2": 1000.0, "ref_capacity": 500.0,
            "fca_decay": 0.0, "max_snap": 50.0,
        })
        self.assertEqual(res["allocations"][1]["cap_status"], "overcapacity")
        for bid in (10, 11, 12, 13):
            self.assertAlmostEqual(res["building_metrics"][bid]["fca_score"], 1.0, places=6)
            self.assertEqual(res["building_metrics"][bid]["fac_status"], "adequate")
        st = res["stats"]
        self.assertAlmostEqual(st["required_area_m2"], 2000.0, places=3)
        self.assertAlmostEqual(st["supply_area_m2"], 2000.0, places=3)
        self.assertAlmostEqual(st["adequate_pop_share"], 1.0, places=6)

    def test_overcapacity_detection_and_e2sfca_and_tie_splitting(self):
        roads = [(1, [(0, 0), (1000, 0)])]
        # Facility area 500 m² with baseline 500 m² = 100 persons -> cap = 100.0
        parks = [{"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 500.0}]
        # 2 residential blocks (1000 m² and 3000 m²), total_population = 200 -> 100 each (equal split) -> 200 total
        blds = [
            (10, 100.0, 0.0, 1.0, [(100.0, 0.0)], 1000.0),
            (11, 200.0, 0.0, 1.0, [(200.0, 0.0)], 3000.0),
        ]
        res_over = N.analyze(
            roads,
            parks,
            blds,
            {
                "thresholds": [500, 750],
                "enable_capacity": True,
                "mpyy_preset": "custom",
                "ref_area_m2": 500.0,
                "ref_capacity": 100.0,
                "total_population": 200.0,
                "max_snap": 50.0,
            },
        )
        alloc = res_over["allocations"][1]
        self.assertAlmostEqual(alloc["capacity"], 100.0, places=3)
        self.assertAlmostEqual(alloc["weight"], 200.0, places=3)
        self.assertAlmostEqual(alloc["load_ratio"], 2.0, places=3)
        self.assertEqual(alloc["cap_status"], "overcapacity")
        self.assertGreater(alloc["supply_ratio_r"], 0.0)
        self.assertAlmostEqual(res_over["building_metrics"][10]["pop"], 100.0, places=3)
        self.assertAlmostEqual(res_over["building_metrics"][11]["pop"], 100.0, places=3)
        self.assertEqual(res_over["stats"]["pop_distribution_mode"], "equal_per_feature")
        self.assertGreater(res_over["building_metrics"][10]["fca_score"], 0.0)

        # Within capacity check (80 < 100)
        res_ok = N.analyze(
            roads,
            parks,
            blds,
            {
                "thresholds": [500],
                "enable_capacity": True,
                "mpyy_preset": "custom",
                "ref_area_m2": 500.0,
                "ref_capacity": 100.0,
                "total_population": 80.0,
                "max_snap": 50.0,
            },
        )
        self.assertEqual(res_ok["allocations"][1]["cap_status"], "within_capacity")

        # Tie-splitting between 2 equidistant co-located facilities (500 m²=100 cap vs 1500 m²=300 cap)
        co_parks = [
            {"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 500.0},
            {"id": 2, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 1500.0},
        ]
        res_tie = N.analyze(
            roads,
            co_parks,
            [(20, 150.0, 0.0, 1.0, [(150.0, 0.0)], 2000.0)],
            {
                "thresholds": [500],
                "enable_capacity": True,
                "mpyy_preset": "custom",
                "ref_area_m2": 500.0,
                "ref_capacity": 100.0,
                "total_population": 400.0,
                "max_snap": 50.0,
            },
        )
        self.assertAlmostEqual(res_tie["allocations"][1]["weight"], 100.0, places=2)
        self.assertAlmostEqual(res_tie["allocations"][2]["weight"], 300.0, places=2)
        self.assertAlmostEqual(res_tie["allocations"][1]["load_ratio"], 1.0, places=2)
        self.assertAlmostEqual(res_tie["allocations"][2]["load_ratio"], 1.0, places=2)

    def test_beta_zero_is_classic_2sfca(self):
        # beta = 0 must be honoured (classic 2SFCA, w(d) = 1 inside d0), not replaced by a default.
        roads = [(1, [(0, 0), (1000, 0)])]
        parks = [{"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 500.0}]
        blds = [
            (10, 100.0, 0.0, 1.0, [(100.0, 0.0)], 1000.0),
            (11, 400.0, 0.0, 1.0, [(400.0, 0.0)], 3000.0),
        ]
        res = N.analyze(
            roads,
            parks,
            blds,
            {
                "analysis_mode": "capacity_only",
                "thresholds": [500],
                "mpyy_preset": "custom",
                "ref_area_m2": 500.0,
                "ref_capacity": 100.0,
                "total_population": 200.0,
                "max_snap": 50.0,
                "fca_decay": 0.0,
            },
        )
        self.assertEqual(res["stats"]["fca_decay"], 0.0)
        self.assertEqual(res["stats"]["fca_method"], "e2sfca")
        # R_j = S_j / sum_i P_i = 100 / 200
        self.assertAlmostEqual(res["allocations"][1]["supply_ratio_r"], 0.5, places=6)
        # A_i = sum_j R_j (no decay) for both blocks
        self.assertAlmostEqual(res["building_metrics"][10]["fca_score"], 0.5, places=6)
        self.assertAlmostEqual(res["building_metrics"][11]["fca_score"], 0.5, places=6)

    def test_per_facility_catchment_not_partitioned(self):
        # Pedshed is judged per facility: each facility keeps its own full network reach,
        # even where a neighbouring facility is nearer.
        roads = [(1, [(0, 0), (2000, 0)])]
        parks = [
            {"id": 1, "centroid": (900, 0), "ring": [(900, 0)], "area_m2": 0.0},
            {"id": 2, "centroid": (1100, 0), "ring": [(1100, 0)], "area_m2": 0.0},
        ]
        params = {"analysis_mode": "route_access", "thresholds": [500], "max_snap": 50.0}
        res = N.analyze(roads, parks, [], params)
        for pid in (1, 2):
            length = sum(math.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in res["fac_pieces"][pid])
            self.assertAlmostEqual(length, 1000.0, places=3)
        res_cap = N.analyze(roads, parks, [], dict(params, analysis_mode="capacity_only"))
        self.assertEqual(res_cap["fac_pieces"], {})

    def test_outward_travel_time_mode(self):
        roads = [(1, [(0, 0), (2000, 0)])]
        origins = [{"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 400.0}]
        dests = [
            (1, 300.0, 0.0, 1.0),
            (2, 700.0, 0.0, 1.0),
            (3, 1100.0, 0.0, 1.0),
            (4, 1500.0, 0.0, 1.0),
        ]
        res = N.analyze(
            roads,
            origins,
            dests,
            {
                "analysis_mode": "travel_time",
                "time_intervals_min": [5, 10, 15],
                "speed_kmh": 4.8,
                "max_snap": 50.0,
            },
        )
        self.assertEqual(res["thresholds"], [400.0, 800.0, 1200.0])
        self.assertEqual(res["stats"]["per_threshold"][400.0]["buildings"], 1)
        self.assertEqual(res["stats"]["per_threshold"][800.0]["buildings"], 2)
        self.assertEqual(res["stats"]["per_threshold"][1200.0]["buildings"], 3)
        self.assertFalse(res["stats"]["capacity_enabled"])

    def test_isolated_route_access_vs_capacity_only_modes(self):
        roads = [(1, [(0, 0), (500, 0)])]
        parks = [{"id": 1, "centroid": (0, 0), "ring": [(0, 0)], "area_m2": 500.0}]
        blds = [(1, 200.0, 0.0, 1.0, [(200.0, 0.0)], 1000.0)]

        # Pure route_access must ignore capacity scaling even if ref_capacity is supplied
        r_route = N.analyze(
            roads,
            parks,
            blds,
            {"analysis_mode": "route_access", "thresholds": [500], "ref_capacity": 100.0, "max_snap": 50.0},
        )
        self.assertFalse(r_route["stats"]["capacity_enabled"])
        self.assertIsNone(r_route["allocations"][1]["capacity"])

        # Pure capacity_only enables capacity scaling deterministically
        r_cap = N.analyze(
            roads,
            parks,
            blds,
            {
                "analysis_mode": "capacity_only",
                "thresholds": [500],
                "ref_area_m2": 500.0,
                "ref_capacity": 100.0,
                "total_population": 250.0,
                "max_snap": 50.0,
            },
        )
        self.assertTrue(r_cap["stats"]["capacity_enabled"])
        self.assertEqual(r_cap["allocations"][1]["cap_status"], "overcapacity")
        self.assertAlmostEqual(r_cap["allocations"][1]["load_ratio"], 2.5, places=3)


if __name__ == "__main__":
    unittest.main()
