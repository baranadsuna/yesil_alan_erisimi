# -*- coding: utf-8 -*-
"""
4-Tab Modular Dockable Studio GUI for Accessibility Analysis (Erişim Analizi) v6.1.0.
Author / Developer: Baran Adsuna (https://github.com/baranadsuna)
CRS Standard: EPSG:5253 (TUREF / TM30)
Dual Compatible: QGIS 3.22+ and QGIS 4.x (Qt5 & Qt6)

Architecture (Each Analysis Independently Isolated on Its Own Page):
  - Shared Road Network Bar (top)
  - Page 1 (Route): Pure From -> To street-network route accessibility.
  - Page 2 (Capacity): Standalone MPYY EK-2 / dynamic capacity & E2SFCA adequacy.
  - Page 3 (Time): Standalone outward 5 / 10 / 15-min travel-time isochrones.
  - Page 4 (Settings): Shared network topology, snapping, E2SFCA decay & field overrides.
"""
from __future__ import annotations

import os
import re
import time
from typing import Any, List, Optional

from qgis.PyQt.QtCore import QSettings, Qt, pyqtSignal
from qgis.PyQt.QtGui import QCursor, QPixmap
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication, QgsProject, QgsVectorLayerFeatureSource
from qgis.gui import QgsFieldComboBox, QgsMapLayerComboBox

from . import i18n, mpyy_standards, report
from .analysis_task import AnalysisTask, choose_calc_crs, log
from .compat import align_right, dock_left, dock_left_right, dock_none, dock_right, layer_filter
from .outputs import build_layers

PLUGIN_VERSION = "6.1.0"
SETTINGS_PREFIX = "UrbanAccessibilityAnalysis_v61/"
MAX_THRESHOLDS = 10
SNAP_EDGE_MARGIN_PX = 18  # Only snap when dragged within 18px of extreme outer left/right edge

STYLE = """
QDockWidget, QWidget {
    font-family: "Segoe UI", Arial, sans-serif;
    color: #1c1917;
    font-size: 11px;
}
QDockWidget::title {
    text-align: left;
    background: #7c2d12;
    color: #fafaf9;
    padding: 5px 10px;
    font-weight: 600;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QFrame#headerCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #431407, stop:0.5 #7c2d12, stop:1 #c2410c);
    border: 1px solid #ea580c;
    border-radius: 10px;
    padding: 8px 10px;
    margin-bottom: 2px;
}
QFrame#roadBar {
    background: #fff7ed;
    border: 1px solid #fed7aa;
    border-radius: 7px;
    padding: 4px 7px;
}
QLabel#appTitle {
    color: #ffffff;
    font-weight: bold;
    font-size: 14px;
}
QLabel#appSubtitle {
    color: #fed7aa;
    font-size: 10.5px;
}
QLabel#badgePill {
    background: rgba(251, 146, 60, 0.25);
    border: 1px solid #fb923c;
    color: #ffedd5;
    font-size: 9.5px;
    font-weight: bold;
    padding: 2px 7px;
    border-radius: 9px;
}
QLabel#crsPill {
    background: rgba(245, 158, 11, 0.22);
    border: 1px solid #fbbf24;
    color: #fef3c7;
    font-size: 9.5px;
    font-weight: bold;
    padding: 2px 7px;
    border-radius: 9px;
}
QPushButton#dockBtn {
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(254, 215, 170, 0.45);
    border-radius: 6px;
    color: #fff7ed;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 7px;
}
QPushButton#dockBtn:hover {
    background: rgba(251, 146, 60, 0.45);
    border-color: #fdba74;
    color: #ffffff;
}
QComboBox#langSelector {
    background: #fff7ed;
    border: 1px solid #fdba74;
    border-radius: 10px;
    padding: 2px 8px;
    font-weight: bold;
    color: #7c2d12;
    font-size: 10.5px;
}
QTabWidget::pane {
    border: 1px solid #e7e5e4;
    border-radius: 8px;
    background: #ffffff;
    padding: 4px;
}
QTabBar::tab {
    background: #f5f5f4;
    border: 1px solid #e7e5e4;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 5px 8px;
    margin-right: 2px;
    font-size: 10.5px;
    color: #57534e;
}
QTabBar::tab:selected {
    background: #ffffff;
    border-bottom: 2px solid #ea580c;
    color: #9a3412;
    font-weight: bold;
}
QGroupBox {
    font-weight: bold;
    border: 1px solid #e7e5e4;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 9px;
    background-color: #fafaf9;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    color: #292524;
    font-size: 11px;
}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
    border: 1px solid #d6d3d1;
    border-radius: 6px;
    padding: 4px 7px;
    background: #ffffff;
    min-height: 21px;
    color: #1c1917;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus {
    border: 1.5px solid #ea580c;
    background: #ffffff;
}
QPushButton#presetButton {
    background: #fafaf9;
    border: 1px solid #d6d3d1;
    border-radius: 10px;
    padding: 3px 8px;
    font-size: 10px;
    color: #44403c;
}
QPushButton#presetButton:hover {
    background: #fff7ed;
    border-color: #ea580c;
    color: #9a3412;
}
QPushButton#runButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ea580c, stop:1 #c2410c);
    color: #ffffff;
    font-weight: bold;
    font-size: 12px;
    padding: 8px 12px;
    border-radius: 7px;
    border: none;
}
QPushButton#runButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #c2410c, stop:1 #9a3412);
}
QPushButton#runButton[running="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #dc2626, stop:1 #b91c1c);
}
QPushButton#capRunButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #b45309, stop:1 #92400e);
    color: #ffffff;
    font-weight: bold;
    font-size: 11.5px;
    padding: 7px 12px;
    border-radius: 7px;
    border: none;
}
QPushButton#capRunButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #92400e, stop:1 #78350f);
}
QPushButton#ttRunButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #0d9488);
    color: #ffffff;
    font-weight: bold;
    font-size: 11.5px;
    padding: 7px 12px;
    border-radius: 7px;
    border: none;
}
QPushButton#ttRunButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #047857, stop:1 #0f766e);
}
QPushButton#secondaryBtn {
    background: #f5f5f4;
    border: 1px solid #d6d3d1;
    border-radius: 6px;
    padding: 6px 9px;
    font-size: 11px;
    color: #44403c;
}
QPushButton#secondaryBtn:hover {
    background: #e7e5e4;
    color: #1c1917;
}
QProgressBar {
    border: 1px solid #d6d3d1;
    border-radius: 6px;
    text-align: center;
    height: 13px;
    font-size: 9.5px;
    background: #fafaf9;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #fb923c, stop:1 #ea580c);
    border-radius: 5px;
}
QLabel#statusHint {
    color: #57534e;
    font-size: 10.5px;
}
QLabel#previewBox {
    color: #9a3412;
    background: #fff7ed;
    border: 1px solid #fed7aa;
    border-radius: 6px;
    padding: 5px 7px;
    font-size: 10px;
}
QLabel#ttBanner {
    color: #065f46;
    background: #ecfdf5;
    border: 1px solid #a7f3d0;
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 10.5px;
}
"""


def parse_thresholds(text: str) -> List[float]:
    """Parses comma/semicolon-separated distance or minute thresholds."""
    vals = set()
    cleaned = text.replace(";", " ").replace(",", " ")
    for tok in re.findall(r"\d+(?:\.\d+)*", cleaned):
        if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", tok):
            tok = tok.replace(".", "")
        try:
            v = float(tok)
            if v > 0:
                vals.add(v)
        except ValueError:
            continue
    sorted_vals = sorted(vals)
    if not sorted_vals:
        raise ValueError(i18n.tr("msg_enter_thresholds"))
    if len(sorted_vals) > MAX_THRESHOLDS:
        raise ValueError(i18n.tr("msg_max_thresholds", None, MAX_THRESHOLDS))
    return sorted_vals


class GreenAccessDockWidget(QDockWidget):
    """
    4-Tab Independent Analysis Studio for Route Access, MPYY Capacity, and Travel-Time.
    """
    closingPlugin = pyqtSignal()

    def __init__(self, iface: Any, parent: Optional[QWidget] = None):
        super(GreenAccessDockWidget, self).__init__(parent or (iface.mainWindow() if iface else None))
        self.iface = iface
        self.setObjectName("GreenAccessDockWidget")
        self.setAllowedAreas(dock_left_right())
        self.topLevelChanged.connect(self._on_floating_changed)

        self._task: Optional[AnalysisTask] = None
        self._t_start = 0.0
        self._calc_crs = None
        self._crs_note = ""
        self._params: Optional[dict] = None
        self._current_lang = "en"
        self._plugin_dir = os.path.dirname(os.path.abspath(__file__))
        self._cap_origin_custom = False
        self._cap_dest_custom = False
        self._tt_origin_custom = False
        self._tt_dest_custom = False
        self._report_dlg: Optional[QDialog] = None

        self._build_ui()
        self._load_settings()
        self._apply_translations()

    def _tr(self, key: str, *args, **kwargs) -> str:
        return i18n.tr(key, self._current_lang, *args, **kwargs)

    # ==================================================================
    # Reduced Snap Threshold & Explicit Dock Controls
    # ==================================================================
    def _on_floating_changed(self, floating: bool) -> None:
        if floating:
            self.setAllowedAreas(dock_none())

    def moveEvent(self, event: Any) -> None:
        super(GreenAccessDockWidget, self).moveEvent(event)
        if self.isFloating() and self.iface and self.iface.mainWindow():
            try:
                mw_rect = self.iface.mainWindow().frameGeometry()
                cursor_x = QCursor.pos().x()
                if abs(cursor_x - mw_rect.left()) <= SNAP_EDGE_MARGIN_PX:
                    if self.allowedAreas() != dock_left():
                        self.setAllowedAreas(dock_left())
                elif abs(cursor_x - mw_rect.right()) <= SNAP_EDGE_MARGIN_PX:
                    if self.allowedAreas() != dock_right():
                        self.setAllowedAreas(dock_right())
                else:
                    if self.allowedAreas() != dock_none():
                        self.setAllowedAreas(dock_none())
            except Exception:
                pass

    def _dock_to_left(self) -> None:
        self.setAllowedAreas(dock_left_right())
        self.setFloating(False)
        if self.iface:
            self.iface.addDockWidget(dock_left(), self)
        self.show()

    def _undock_free(self) -> None:
        self.setAllowedAreas(dock_none())
        self.setFloating(True)
        if self.iface and self.iface.mainWindow():
            mw = self.iface.mainWindow().geometry()
            w = max(self.width(), 415)
            h = max(self.height(), 600)
            self.setGeometry(
                mw.center().x() - w // 2,
                mw.center().y() - h // 2,
                w,
                h,
            )
        self.show()
        self.raise_()

    def _dock_to_right(self) -> None:
        self.setAllowedAreas(dock_left_right())
        self.setFloating(False)
        if self.iface:
            self.iface.addDockWidget(dock_right(), self)
        self.show()

    # ==================================================================
    # UI Helpers & Layout
    # ==================================================================
    def _spin(
        self,
        lo: float,
        hi: float,
        val: float,
        decimals: int = 0,
        suffix: str = "",
        step: float = 1.0,
    ) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setDecimals(decimals)
        s.setRange(lo, hi)
        s.setValue(val)
        s.setSingleStep(step)
        if suffix:
            s.setSuffix(suffix)
        return s

    def _combo_policy(self, combo: QComboBox) -> None:
        adj_pol = (
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            if hasattr(QComboBox, "SizeAdjustPolicy")
            else QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        combo.setSizeAdjustPolicy(adj_pol)
        combo.setMinimumContentsLength(6)
        combo.setMinimumWidth(80)

    def _build_ui(self) -> None:
        self.setStyleSheet(STYLE)

        outer = QWidget()
        root = QVBoxLayout(outer)
        root.setContentsMargins(7, 7, 7, 7)
        root.setSpacing(5)

        # --- Header Card ---
        self.header_card = QFrame()
        self.header_card.setObjectName("headerCard")
        h_lay = QVBoxLayout(self.header_card)
        h_lay.setContentsMargins(6, 5, 6, 5)
        h_lay.setSpacing(4)

        top_row = QHBoxLayout()
        self.lbl_icon = QLabel()
        icon_path = os.path.join(self._plugin_dir, "icon.png")
        if os.path.exists(icon_path):
            pix = QPixmap(icon_path).scaled(
                34,
                34,
                Qt.AspectRatioMode.KeepAspectRatio if hasattr(Qt, "AspectRatioMode") else Qt.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
                if hasattr(Qt, "TransformationMode")
                else Qt.SmoothTransformation,
            )
            self.lbl_icon.setPixmap(pix)
        top_row.addWidget(self.lbl_icon)

        title_vbox = QVBoxLayout()
        title_vbox.setSpacing(1)
        self.lbl_app_title = QLabel("Accessibility Analysis")
        self.lbl_app_title.setObjectName("appTitle")
        self.lbl_app_subtitle = QLabel("Network Route, MPYY Capacity & Travel-Time Studio")
        self.lbl_app_subtitle.setObjectName("appSubtitle")
        self.lbl_app_subtitle.setWordWrap(True)
        title_vbox.addWidget(self.lbl_app_title)
        title_vbox.addWidget(self.lbl_app_subtitle)
        top_row.addLayout(title_vbox, 1)

        self.cmb_lang = QComboBox()
        self.cmb_lang.setObjectName("langSelector")
        for code, label in i18n.LANGUAGES.items():
            self.cmb_lang.addItem(label, code)
        self.cmb_lang.currentIndexChanged.connect(self._on_language_changed)
        top_row.addWidget(self.cmb_lang)
        h_lay.addLayout(top_row)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(4)
        fixed_pol = QSizePolicy.Policy.Maximum if hasattr(QSizePolicy, "Policy") else QSizePolicy.Maximum
        self.badge_ver = QLabel(f"v{PLUGIN_VERSION}")
        self.badge_ver.setObjectName("badgePill")
        self.badge_ver.setSizePolicy(fixed_pol, fixed_pol)
        self.badge_crs = QLabel("EPSG:5253")
        self.badge_crs.setObjectName("crsPill")
        self.badge_crs.setSizePolicy(fixed_pol, fixed_pol)
        badge_row.addWidget(self.badge_ver)
        badge_row.addWidget(self.badge_crs)
        badge_row.addStretch(1)

        self.btn_dock_l = QPushButton("⬅ Left")
        self.btn_dock_l.setObjectName("dockBtn")
        self.btn_dock_l.clicked.connect(self._dock_to_left)
        self.btn_dock_f = QPushButton("🪟 Float")
        self.btn_dock_f.setObjectName("dockBtn")
        self.btn_dock_f.clicked.connect(self._undock_free)
        self.btn_dock_r = QPushButton("Right ➡")
        self.btn_dock_r.setObjectName("dockBtn")
        self.btn_dock_r.clicked.connect(self._dock_to_right)

        badge_row.addWidget(self.btn_dock_l)
        badge_row.addWidget(self.btn_dock_f)
        badge_row.addWidget(self.btn_dock_r)
        h_lay.addLayout(badge_row)
        root.addWidget(self.header_card)

        # --- Compact Shared Road Network Bar ---
        self.road_bar = QFrame()
        self.road_bar.setObjectName("roadBar")
        rb_lay = QHBoxLayout(self.road_bar)
        rb_lay.setContentsMargins(6, 4, 6, 4)
        rb_lay.setSpacing(6)
        self.lbl_roads = QLabel("Road network:")
        self.lbl_roads.setStyleSheet("font-weight: bold; color: #7c2d12;")
        self.cmb_roads = QgsMapLayerComboBox()
        self.cmb_roads.setFilters(layer_filter("LineLayer"))
        self._combo_policy(self.cmb_roads)
        rb_lay.addWidget(self.lbl_roads)
        rb_lay.addWidget(self.cmb_roads, 1)
        root.addWidget(self.road_bar)

        # --- 4 Independent Pages inside ScrollArea ---
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff if hasattr(Qt, "ScrollBarPolicy") else Qt.ScrollBarAlwaysOff
        )

        self.tabs = QTabWidget()
        self.tabs.setObjectName("modernTabs")

        self.tab_route = self._create_route_tab()
        self.tab_capacity = self._create_capacity_tab()
        self.tab_time = self._create_travel_time_tab()
        self.tab_adv = self._create_settings_tab()

        self.tabs.addTab(self.tab_route, "Route")
        self.tabs.addTab(self.tab_capacity, "Capacity")
        self.tabs.addTab(self.tab_time, "Time")
        self.tabs.addTab(self.tab_adv, "Settings")
        self.tabs.currentChanged.connect(lambda _i: self._update_bottom_run_text())

        self.scroll_area.setWidget(self.tabs)
        root.addWidget(self.scroll_area, 1)

        # --- Progress Bar & Status ---
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        root.addWidget(self.progress)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("statusHint")
        root.addWidget(self.lbl_status)

        # --- Sticky Bottom Action Bar ---
        action_row = QHBoxLayout()
        action_row.setSpacing(4)
        self.btn_about = QPushButton()
        self.btn_about.setObjectName("secondaryBtn")
        self.btn_about.clicked.connect(self._on_about_clicked)

        self.btn_report = QPushButton()
        self.btn_report.setObjectName("secondaryBtn")
        self.btn_report.clicked.connect(self._show_report_dialog)

        self.btn_run = QPushButton()
        self.btn_run.setObjectName("runButton")
        self.btn_run.setProperty("running", False)
        self.btn_run.clicked.connect(self._on_run_clicked)

        action_row.addWidget(self.btn_about)
        action_row.addWidget(self.btn_report)
        action_row.addStretch(1)
        action_row.addWidget(self.btn_run, 2)
        root.addLayout(action_row)

        self.setWidget(outer)
        self._build_report_dialog()

        # Auto-detect layers and keep sub-page combos synced initially
        self._guess_layers()
        self._sync_subpage_layers_from_route()
        self._update_capacity_preview()
        self._update_tt_preview()

    def _build_report_dialog(self) -> None:
        self._report_dlg = QDialog(self)
        self._report_dlg.resize(680, 560)
        lay = QVBoxLayout(self._report_dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)
        self.txt_report = QTextBrowser()
        self.txt_report.setOpenExternalLinks(True)
        lay.addWidget(self.txt_report, 1)

        btn_row = QHBoxLayout()
        self.btn_save_report = QPushButton()
        self.btn_save_report.setObjectName("secondaryBtn")
        self.btn_save_report.clicked.connect(self._save_report)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_save_report, 0, align_right())
        lay.addLayout(btn_row)

    def _show_report_dialog(self) -> None:
        if self._report_dlg is not None:
            self._report_dlg.setWindowTitle(self._tr("report_dialog_title"))
            self._report_dlg.show()
            self._report_dlg.raise_()
            self._report_dlg.activateWindow()

    # ==================================================================
    # Page 1: Route Access (From -> To Street Network Distances Only)
    # ==================================================================
    def _create_route_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.grp_layers = QGroupBox()
        f = QVBoxLayout(self.grp_layers)
        f.setContentsMargins(8, 10, 8, 8)
        f.setSpacing(4)

        self.cmb_parks = QgsMapLayerComboBox()
        self.cmb_parks.setFilters(layer_filter("PolygonLayer", "PointLayer"))

        self.cmb_buildings = QgsMapLayerComboBox()
        self.cmb_buildings.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_buildings.setAllowEmptyLayer(True)

        self.cmb_bldg_mode = QComboBox()
        self.cmb_bldg_mode.addItem("Closest road-facing facade to From", "facade")
        self.cmb_bldg_mode.addItem("Polygon centroid", "centroid")

        self.chk_selected = QCheckBox()

        self.lbl_parks = QLabel()
        self.lbl_buildings = QLabel()
        self.lbl_bldg_mode = QLabel()

        for lbl, wdg in (
            (self.lbl_parks, self.cmb_parks),
            (self.lbl_buildings, self.cmb_buildings),
            (self.lbl_bldg_mode, self.cmb_bldg_mode),
        ):
            self._combo_policy(wdg)
            f.addWidget(lbl)
            f.addWidget(wdg)
        f.addWidget(self.chk_selected)
        lay.addWidget(self.grp_layers)

        self.grp_thresholds = QGroupBox()
        v = QVBoxLayout(self.grp_thresholds)
        v.setContentsMargins(8, 10, 8, 8)
        v.setSpacing(5)

        self.txt_distances = QLineEdit("500, 750, 1000")
        v.addWidget(self.txt_distances)

        pr = QHBoxLayout()
        pr.setSpacing(3)
        for label, text in (
            ("250·500", "250, 500"),
            ("500·750·1000", "500, 750, 1000"),
            ("300·500·1000", "300, 500, 1000"),
            ("400·800·1200", "400, 800, 1200"),
        ):
            b = QPushButton(label)
            b.setObjectName("presetButton")
            b.clicked.connect(lambda _=False, t=text: self.txt_distances.setText(t))
            pr.addWidget(b)
        pr.addStretch(1)
        v.addLayout(pr)

        self.lbl_thresholds_hint = QLabel()
        self.lbl_thresholds_hint.setObjectName("statusHint")
        self.lbl_thresholds_hint.setWordWrap(True)
        v.addWidget(self.lbl_thresholds_hint)

        # Clean optional Route geometry extras (off by default so Route outputs stay tidy)
        self.chk_poly = QCheckBox()
        self.chk_poly.setChecked(False)
        self.chk_circ = QCheckBox()
        self.chk_circ.setChecked(False)
        v.addWidget(self.chk_poly)
        v.addWidget(self.chk_circ)
        lay.addWidget(self.grp_thresholds)

        self.btn_run_route = QPushButton()
        self.btn_run_route.setObjectName("runButton")
        self.btn_run_route.clicked.connect(lambda: self._start(mode="route_access"))
        lay.addWidget(self.btn_run_route)
        lay.addStretch(1)

        self.cmb_parks.layerChanged.connect(self._on_route_from_changed)
        self.cmb_buildings.layerChanged.connect(self._on_route_to_changed)
        return w

    # ==================================================================
    # Page 2: Standalone MPYY & Dynamic Capacity Analysis
    # ==================================================================
    def _create_capacity_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.grp_cap_layers = QGroupBox()
        f_cl = QVBoxLayout(self.grp_cap_layers)
        f_cl.setContentsMargins(8, 10, 8, 8)
        f_cl.setSpacing(4)

        self.lbl_cap_from = QLabel()
        self.cmb_cap_origin = QgsMapLayerComboBox()
        self.cmb_cap_origin.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self._combo_policy(self.cmb_cap_origin)

        self.lbl_cap_to = QLabel()
        self.cmb_cap_dest = QgsMapLayerComboBox()
        self.cmb_cap_dest.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_cap_dest.setAllowEmptyLayer(True)
        self._combo_policy(self.cmb_cap_dest)

        self.lbl_cap_dist = QLabel()
        self.spn_cap_dist = self._spin(50, 10000, 500, 0, " m", 50)
        row_cd = QHBoxLayout()
        row_cd.addWidget(self.lbl_cap_dist, 1)
        row_cd.addWidget(self.spn_cap_dist)

        f_cl.addWidget(self.lbl_cap_from)
        f_cl.addWidget(self.cmb_cap_origin)
        f_cl.addWidget(self.lbl_cap_to)
        f_cl.addWidget(self.cmb_cap_dest)
        f_cl.addLayout(row_cd)
        lay.addWidget(self.grp_cap_layers)

        self.grp_capacity = QGroupBox()
        c_lay = QVBoxLayout(self.grp_capacity)
        c_lay.setContentsMargins(8, 10, 8, 8)
        c_lay.setSpacing(4)

        self.lbl_total_pop = QLabel()
        self.spn_population = self._spin(0, 100000000, 0, 0, "", 1000)
        c_lay.addWidget(self.lbl_total_pop)
        c_lay.addWidget(self.spn_population)

        self.lbl_mpyy_preset = QLabel()
        self.cmb_mpyy_preset = QComboBox()
        self._combo_policy(self.cmb_mpyy_preset)
        for key in mpyy_standards.MPYY_PRESETS.keys():
            self.cmb_mpyy_preset.addItem(key, key)
        c_lay.addWidget(self.lbl_mpyy_preset)
        c_lay.addWidget(self.cmb_mpyy_preset)

        self.lbl_ref_baseline = QLabel()
        c_lay.addWidget(self.lbl_ref_baseline)
        ref_row = QHBoxLayout()
        ref_row.setSpacing(4)
        self.spn_ref_area = self._spin(1, 1000000, 500, 0, " m²", 50)
        self.lbl_ref_eq = QLabel("=")
        self.spn_ref_cap = self._spin(1, 1000000, 100, 0, "", 10)
        ref_row.addWidget(self.spn_ref_area, 1)
        ref_row.addWidget(self.lbl_ref_eq)
        ref_row.addWidget(self.spn_ref_cap, 1)
        c_lay.addLayout(ref_row)

        self.lbl_cap_preview = QLabel()
        self.lbl_cap_preview.setObjectName("previewBox")
        self.lbl_cap_preview.setWordWrap(True)
        c_lay.addWidget(self.lbl_cap_preview)
        lay.addWidget(self.grp_capacity)

        self.btn_run_cap = QPushButton()
        self.btn_run_cap.setObjectName("capRunButton")
        self.btn_run_cap.clicked.connect(lambda: self._start(mode="capacity_only"))
        lay.addWidget(self.btn_run_cap)
        lay.addStretch(1)

        self.cmb_cap_origin.activated.connect(self._mark_cap_origin_custom)
        self.cmb_cap_dest.activated.connect(self._mark_cap_dest_custom)
        self.cmb_cap_dest.layerChanged.connect(self._update_capacity_preview)
        self.cmb_mpyy_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.spn_population.valueChanged.connect(self._on_total_pop_changed)
        self.spn_ref_area.valueChanged.connect(self._on_manual_baseline_edited)
        self.spn_ref_cap.valueChanged.connect(self._on_manual_baseline_edited)
        return w

    # ==================================================================
    # Page 3: Standalone Outward Travel-Time (5 / 10 / 15 min)
    # ==================================================================
    def _create_travel_time_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.lbl_tt_banner = QLabel()
        self.lbl_tt_banner.setObjectName("ttBanner")
        self.lbl_tt_banner.setWordWrap(True)
        lay.addWidget(self.lbl_tt_banner)

        self.grp_tt_layers = QGroupBox()
        f_tl = QVBoxLayout(self.grp_tt_layers)
        f_tl.setContentsMargins(8, 10, 8, 8)
        f_tl.setSpacing(4)

        self.lbl_tt_origin = QLabel()
        self.cmb_tt_origin = QgsMapLayerComboBox()
        self.cmb_tt_origin.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self._combo_policy(self.cmb_tt_origin)

        self.lbl_tt_dest = QLabel()
        self.cmb_tt_dest = QgsMapLayerComboBox()
        self.cmb_tt_dest.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_tt_dest.setAllowEmptyLayer(True)
        self._combo_policy(self.cmb_tt_dest)

        f_tl.addWidget(self.lbl_tt_origin)
        f_tl.addWidget(self.cmb_tt_origin)
        f_tl.addWidget(self.lbl_tt_dest)
        f_tl.addWidget(self.cmb_tt_dest)
        lay.addWidget(self.grp_tt_layers)

        self.grp_tt_params = QGroupBox()
        f_tp = QVBoxLayout(self.grp_tt_params)
        f_tp.setContentsMargins(8, 10, 8, 8)
        f_tp.setSpacing(5)

        self.lbl_tt_intervals = QLabel()
        self.txt_time_intervals = QLineEdit("5, 10, 15")
        f_tp.addWidget(self.lbl_tt_intervals)
        f_tp.addWidget(self.txt_time_intervals)

        pr_tt = QHBoxLayout()
        pr_tt.setSpacing(3)
        for label, text in (
            ("5·10·15", "5, 10, 15"),
            ("3·5·10", "3, 5, 10"),
            ("5·10·15·20", "5, 10, 15, 20"),
            ("10·20·30", "10, 20, 30"),
        ):
            b = QPushButton(label)
            b.setObjectName("presetButton")
            b.clicked.connect(lambda _=False, t=text: self.txt_time_intervals.setText(t))
            pr_tt.addWidget(b)
        pr_tt.addStretch(1)
        f_tp.addLayout(pr_tt)

        self.lbl_travel_mode = QLabel()
        self.cmb_travel_mode = QComboBox()
        self._combo_policy(self.cmb_travel_mode)
        for mode_k in ("walk", "bike", "drive", "custom"):
            self.cmb_travel_mode.addItem(mode_k, mode_k)
        f_tp.addWidget(self.lbl_travel_mode)
        f_tp.addWidget(self.cmb_travel_mode)

        self.lbl_tt_speed = QLabel()
        self.spn_tt_speed = self._spin(1.0, 120.0, 4.8, 1, " km/h", 0.5)
        row_sp = QHBoxLayout()
        row_sp.addWidget(self.lbl_tt_speed, 1)
        row_sp.addWidget(self.spn_tt_speed)
        f_tp.addLayout(row_sp)

        self.lbl_tt_preview = QLabel()
        self.lbl_tt_preview.setObjectName("previewBox")
        self.lbl_tt_preview.setWordWrap(True)
        f_tp.addWidget(self.lbl_tt_preview)

        self.chk_tt_iso = QCheckBox()
        self.chk_tt_iso.setChecked(True)
        self.chk_tt_circ = QCheckBox()
        self.chk_tt_circ.setChecked(False)
        f_tp.addWidget(self.chk_tt_iso)
        f_tp.addWidget(self.chk_tt_circ)
        lay.addWidget(self.grp_tt_params)

        self.btn_run_tt = QPushButton()
        self.btn_run_tt.setObjectName("ttRunButton")
        self.btn_run_tt.clicked.connect(lambda: self._start(mode="travel_time"))
        lay.addWidget(self.btn_run_tt)
        lay.addStretch(1)

        self.cmb_tt_origin.activated.connect(self._mark_tt_origin_custom)
        self.cmb_tt_dest.activated.connect(self._mark_tt_dest_custom)
        self.cmb_travel_mode.currentIndexChanged.connect(self._on_travel_mode_changed)
        self.spn_tt_speed.valueChanged.connect(self._on_tt_speed_edited)
        self.txt_time_intervals.textChanged.connect(self._update_tt_preview)
        return w

    # ==================================================================
    # Page 4: Shared Network Settings & Field Overrides
    # ==================================================================
    def _create_settings_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)

        self.grp_repair = QGroupBox()
        f_rep = QVBoxLayout(self.grp_repair)
        f_rep.setContentsMargins(8, 10, 8, 8)
        f_rep.setSpacing(4)
        self.spn_gap = self._spin(0, 100, 15, 0, " m")
        self.chk_node = QCheckBox()
        self.chk_node.setChecked(True)
        self.chk_disc = QCheckBox()
        self.chk_disc.setChecked(False)
        self.lbl_gap = QLabel()
        row_gap = QHBoxLayout()
        row_gap.addWidget(self.lbl_gap, 1)
        row_gap.addWidget(self.spn_gap)
        f_rep.addLayout(row_gap)
        f_rep.addWidget(self.chk_node)
        f_rep.addWidget(self.chk_disc)
        lay.addWidget(self.grp_repair)

        self.grp_entry = QGroupBox()
        f_ent = QVBoxLayout(self.grp_entry)
        f_ent.setContentsMargins(8, 10, 8, 8)
        f_ent.setSpacing(4)
        self.cmb_origin = QComboBox()
        self._combo_policy(self.cmb_origin)
        self.cmb_origin.addItem("All facades / boundary", "boundary")
        self.cmb_origin.addItem("Centroid", "centroid")
        self.spn_snap = self._spin(10, 2000, 200, 0, " m")
        self.spn_area = self._spin(0, 1e7, 0, 0, " m²", 100)
        self.spn_fca_decay = self._spin(0.1, 5.0, 1.5, 2, "", 0.1)
        self.chk_offset = QCheckBox()
        self.chk_offset.setChecked(False)

        self.lbl_entry_mode = QLabel()
        self.lbl_snap = QLabel()
        self.lbl_area = QLabel()
        self.lbl_fca_decay = QLabel()

        f_ent.addWidget(self.lbl_entry_mode)
        f_ent.addWidget(self.cmb_origin)
        for lbl, spn in (
            (self.lbl_snap, self.spn_snap),
            (self.lbl_area, self.spn_area),
            (self.lbl_fca_decay, self.spn_fca_decay),
        ):
            r = QHBoxLayout()
            r.addWidget(lbl, 1)
            r.addWidget(spn)
            f_ent.addLayout(r)
        f_ent.addWidget(self.chk_offset)
        lay.addWidget(self.grp_entry)

        self.grp_attrs = QGroupBox()
        f_att = QVBoxLayout(self.grp_attrs)
        f_att.setContentsMargins(8, 10, 8, 8)
        f_att.setSpacing(4)

        self.lbl_weight = QLabel()
        self.cmb_weight = QgsFieldComboBox()
        self.cmb_weight.setAllowEmptyFieldName(True)
        self.cmb_buildings.layerChanged.connect(self.cmb_weight.setLayer)
        self.cmb_weight.setLayer(self.cmb_buildings.currentLayer())

        self.lbl_cap_field = QLabel()
        self.cmb_cap_field = QgsFieldComboBox()
        self.cmb_cap_field.setAllowEmptyFieldName(True)
        self.cmb_parks.layerChanged.connect(self.cmb_cap_field.setLayer)
        self.cmb_cap_field.setLayer(self.cmb_parks.currentLayer())

        self.lbl_name_field = QLabel()
        self.cmb_name_field = QgsFieldComboBox()
        self.cmb_name_field.setAllowEmptyFieldName(True)
        self.cmb_parks.layerChanged.connect(self.cmb_name_field.setLayer)
        self.cmb_name_field.setLayer(self.cmb_parks.currentLayer())

        for lbl, wdg in (
            (self.lbl_weight, self.cmb_weight),
            (self.lbl_cap_field, self.cmb_cap_field),
            (self.lbl_name_field, self.cmb_name_field),
        ):
            self._combo_policy(wdg)
            f_att.addWidget(lbl)
            f_att.addWidget(wdg)
        lay.addWidget(self.grp_attrs)

        self.grp_outputs = QGroupBox()
        f_out = QVBoxLayout(self.grp_outputs)
        f_out.setContentsMargins(8, 10, 8, 8)
        f_out.setSpacing(4)
        self.spn_buf = self._spin(1, 500, 28, 0, " m")
        self.spn_speed = self._spin(1.0, 60.0, 4.8, 1, " km/h", 0.5)
        self.chk_debug = QCheckBox()
        self.chk_debug.setChecked(False)

        self.lbl_buf = QLabel()
        self.lbl_speed = QLabel()
        row_buf = QHBoxLayout()
        row_buf.addWidget(self.lbl_buf, 1)
        row_buf.addWidget(self.spn_buf)
        f_out.addLayout(row_buf)
        row_spd = QHBoxLayout()
        row_spd.addWidget(self.lbl_speed, 1)
        row_spd.addWidget(self.spn_speed)
        f_out.addLayout(row_spd)
        f_out.addWidget(self.chk_debug)
        lay.addWidget(self.grp_outputs)

        lay.addStretch(1)
        return w

    # ==================================================================
    # Layer Syncing & Interactive Live Previews
    # ==================================================================
    def _mark_cap_origin_custom(self) -> None:
        self._cap_origin_custom = True

    def _mark_cap_dest_custom(self) -> None:
        self._cap_dest_custom = True

    def _mark_tt_origin_custom(self) -> None:
        self._tt_origin_custom = True

    def _mark_tt_dest_custom(self) -> None:
        self._tt_dest_custom = True

    def _sync_subpage_layers_from_route(self) -> None:
        from_lyr = self.cmb_parks.currentLayer()
        to_lyr = self.cmb_buildings.currentLayer()
        if not self._cap_origin_custom and from_lyr is not None:
            self.cmb_cap_origin.blockSignals(True)
            self.cmb_cap_origin.setLayer(from_lyr)
            self.cmb_cap_origin.blockSignals(False)
        if not self._cap_dest_custom:
            self.cmb_cap_dest.blockSignals(True)
            self.cmb_cap_dest.setLayer(to_lyr)
            self.cmb_cap_dest.blockSignals(False)
        if not self._tt_origin_custom and from_lyr is not None:
            self.cmb_tt_origin.blockSignals(True)
            self.cmb_tt_origin.setLayer(from_lyr)
            self.cmb_tt_origin.blockSignals(False)
        if not self._tt_dest_custom:
            self.cmb_tt_dest.blockSignals(True)
            self.cmb_tt_dest.setLayer(to_lyr)
            self.cmb_tt_dest.blockSignals(False)

    def _on_route_from_changed(self, _layer: Any) -> None:
        self._sync_subpage_layers_from_route()
        self._update_capacity_preview()

    def _on_route_to_changed(self, _layer: Any) -> None:
        self._sync_subpage_layers_from_route()
        self._update_capacity_preview()

    def _sync_preset_baseline(self) -> None:
        preset_key = self.cmb_mpyy_preset.currentData() or "custom"
        if preset_key == "custom":
            self._update_capacity_preview()
            return
        pop_val = float(self.spn_population.value())
        ref_a, ref_c, _m2pp = mpyy_standards.preset_baseline(preset_key, pop_val)
        self.spn_ref_area.blockSignals(True)
        self.spn_ref_cap.blockSignals(True)
        self.spn_ref_area.setValue(max(1.0, round(ref_a, 1)))
        self.spn_ref_cap.setValue(max(1.0, round(ref_c, 1)))
        self.spn_ref_area.blockSignals(False)
        self.spn_ref_cap.blockSignals(False)
        self._update_capacity_preview()

    def _on_preset_changed(self, _index: int) -> None:
        self._sync_preset_baseline()

    def _on_total_pop_changed(self, _val: float) -> None:
        if (self.cmb_mpyy_preset.currentData() or "custom") != "custom":
            self._sync_preset_baseline()
        else:
            self._update_capacity_preview()

    def _on_manual_baseline_edited(self, _val: float) -> None:
        idx = self.cmb_mpyy_preset.findData("custom")
        if idx >= 0 and self.cmb_mpyy_preset.currentIndex() != idx:
            self.cmb_mpyy_preset.blockSignals(True)
            self.cmb_mpyy_preset.setCurrentIndex(idx)
            self.cmb_mpyy_preset.blockSignals(False)
        self._update_capacity_preview()

    def _update_capacity_preview(self, *_args: Any) -> None:
        pop_val = float(self.spn_population.value())
        ref_a = max(1.0, float(self.spn_ref_area.value()))
        ref_c = max(1.0, float(self.spn_ref_cap.value()))
        m2pp = ref_a / ref_c
        bracket = mpyy_standards.population_bracket_label(pop_val)

        b_lyr = self.cmb_cap_dest.currentLayer() or self.cmb_buildings.currentLayer()
        n_b = int(b_lyr.featureCount()) if (b_lyr is not None and b_lyr.isValid()) else 0
        c500 = round(mpyy_standards.scale_facility_capacity(500.0, ref_a, ref_c))
        c700 = round(mpyy_standards.scale_facility_capacity(700.0, ref_a, ref_c))
        c2000 = round(mpyy_standards.scale_facility_capacity(2000.0, ref_a, ref_c))

        pop_str = (
            report.fmt_num(pop_val, 0, lang=self._current_lang)
            if pop_val > 0
            else self._tr("cap_pop_auto_field")
        )
        self.lbl_cap_preview.setText(
            self._tr(
                "cap_preview_dynamic",
                bracket,
                report.fmt_num(m2pp, 2, lang=self._current_lang),
                pop_str,
                report.fmt_num(n_b, 0, lang=self._current_lang),
                report.fmt_num(c500, 0, lang=self._current_lang),
                report.fmt_num(c700, 0, lang=self._current_lang),
                report.fmt_num(c2000, 0, lang=self._current_lang),
            )
        )

    def _on_travel_mode_changed(self, _index: int) -> None:
        mode = self.cmb_travel_mode.currentData() or "walk"
        if mode in ("walk", "bike", "drive"):
            self.spn_tt_speed.blockSignals(True)
            self.spn_tt_speed.setValue(mpyy_standards.TRAVEL_MODES[mode])
            self.spn_tt_speed.blockSignals(False)
        self._update_tt_preview()

    def _on_tt_speed_edited(self, val: float) -> None:
        matched = None
        for mkey in ("walk", "bike", "drive"):
            if abs(val - mpyy_standards.TRAVEL_MODES[mkey]) < 0.05:
                matched = mkey
                break
        target = matched or "custom"
        idx = self.cmb_travel_mode.findData(target)
        if idx >= 0 and self.cmb_travel_mode.currentIndex() != idx:
            self.cmb_travel_mode.blockSignals(True)
            self.cmb_travel_mode.setCurrentIndex(idx)
            self.cmb_travel_mode.blockSignals(False)
        self._update_tt_preview()

    def _update_tt_preview(self, *_args: Any) -> None:
        try:
            mins = parse_thresholds(self.txt_time_intervals.text())
        except ValueError:
            self.lbl_tt_preview.setText(self._tr("tt_preview_invalid"))
            return
        spd = float(self.spn_tt_speed.value())
        dists = mpyy_standards.minutes_to_meters(mins, spd)
        unit_min = {"en": "min", "tr": "dk", "zh": "分钟", "es": "min", "id": "mnt"}.get(
            self._current_lang, "min"
        )
        parts = [
            f"{report.fmt_m(m)} {unit_min} = {report.fmt_num(round(d), 0, lang=self._current_lang)} m"
            for m, d in zip(mins, dists)
        ]
        self.lbl_tt_preview.setText("⏱ " + "  |  ".join(parts))

    def _update_bottom_run_text(self) -> None:
        is_running = bool(self.btn_run.property("running"))
        if is_running:
            self.btn_run.setText(self._tr("btn_cancel"))
            return
        idx = self.tabs.currentIndex()
        if idx == 1:
            self.btn_run.setText(f"🏛️ {self._tr('btn_run_cap')}")
        elif idx == 2:
            self.btn_run.setText(f"⏱️ {self._tr('btn_run_tt')}")
        else:
            self.btn_run.setText(f"▶ {self._tr('btn_run_route')}")

    # ==================================================================
    # Multilingual & Translation Updates
    # ==================================================================
    def _on_language_changed(self, index: int) -> None:
        self._current_lang = self.cmb_lang.itemData(index)
        self._apply_translations()
        if self._task is not None and self._task.result_data is not None:
            html = report.build_report_html(
                self._task.result_data,
                self._params or {},
                self._task.elapsed,
                self._crs_note,
                lang=self._current_lang,
            )
            self.txt_report.setHtml(html)
        elif not self.txt_report.toPlainText().strip() or "Henüz" in self.txt_report.toPlainText() or "No analysis" in self.txt_report.toPlainText():
            self.txt_report.setHtml(self._tr("no_report_yet"))

    def _apply_translations(self) -> None:
        _t = self._tr
        self.setWindowTitle(_t("plugin_title"))
        self.lbl_app_title.setText(_t("plugin_title"))
        self.lbl_app_subtitle.setText(_t("plugin_subtitle"))
        self.lbl_roads.setText(_t("roads_layer"))

        self.btn_dock_l.setText(_t("btn_dock_left"))
        self.btn_dock_f.setText(_t("btn_dock_float"))
        self.btn_dock_r.setText(_t("btn_dock_right"))

        # 4 Tabs
        self.tabs.setTabText(0, f"🗺️ {_t('tab_route')}")
        self.tabs.setTabText(1, f"🏛️ {_t('tab_capacity')}")
        self.tabs.setTabText(2, f"⏱️ {_t('tab_time')}")
        self.tabs.setTabText(3, f"⚙️ {_t('tab_advanced')}")

        # Page 1: Route Access (From -> To)
        self.grp_layers.setTitle(f"🧭 {_t('layers_group')}")
        self.lbl_parks.setText(_t("parks_layer"))
        self.lbl_buildings.setText(_t("buildings_layer"))
        self.lbl_bldg_mode.setText(_t("bldg_mode_label"))
        cur_bmode = self.cmb_bldg_mode.currentData() or "facade"
        self.cmb_bldg_mode.clear()
        self.cmb_bldg_mode.addItem(_t("bldg_mode_facade"), "facade")
        self.cmb_bldg_mode.addItem(_t("bldg_mode_centroid"), "centroid")
        self.cmb_bldg_mode.setCurrentIndex(max(0, self.cmb_bldg_mode.findData(cur_bmode)))
        self.chk_selected.setText(_t("use_selected"))
        self.grp_thresholds.setTitle(f"🚶 {_t('thresholds_group')}")
        self.lbl_thresholds_hint.setText(_t("thresholds_tip"))
        self.chk_poly.setText(_t("generate_polygons"))
        self.chk_circ.setText(_t("generate_circles"))
        self.btn_run_route.setText(f"▶ {_t('btn_run_route')}")

        # Page 2: Standalone Capacity
        self.grp_cap_layers.setTitle(f"🧭 {_t('cap_layers_group')}")
        self.lbl_cap_from.setText(_t("cap_from_label"))
        self.lbl_cap_to.setText(_t("cap_to_label"))
        self.lbl_cap_dist.setText(_t("cap_dist_label"))
        self.grp_capacity.setTitle(f"🏛️ {_t('capacity_group')}")
        self.lbl_total_pop.setText(_t("total_pop_label"))
        self.spn_population.setToolTip(_t("total_pop_tip"))
        self.spn_population.setSpecialValueText(_t("pop_auto_off"))
        self.spn_population.setSuffix(_t("unit_persons"))
        self.lbl_mpyy_preset.setText(_t("mpyy_preset_label"))
        cur_preset = self.cmb_mpyy_preset.currentData() or "custom"
        self.cmb_mpyy_preset.blockSignals(True)
        self.cmb_mpyy_preset.clear()
        for pk in mpyy_standards.MPYY_PRESETS.keys():
            self.cmb_mpyy_preset.addItem(_t(f"mpyy_preset_{pk}"), pk)
        self.cmb_mpyy_preset.setCurrentIndex(max(0, self.cmb_mpyy_preset.findData(cur_preset)))
        self.cmb_mpyy_preset.blockSignals(False)
        self.lbl_ref_baseline.setText(_t("ref_baseline_label"))
        self.spn_ref_cap.setSuffix(_t("unit_persons"))
        self._update_capacity_preview()
        self.btn_run_cap.setText(f"🏛️ {_t('btn_run_cap')}")

        # Page 3: Standalone Travel-Time
        self.lbl_tt_banner.setText(_t("tt_outward_banner"))
        self.grp_tt_layers.setTitle(f"🧭 {_t('tt_layers_group')}")
        self.lbl_tt_origin.setText(_t("tt_origin_label"))
        self.lbl_tt_dest.setText(_t("tt_dest_label"))
        self.grp_tt_params.setTitle(f"⏱️ {_t('tt_params_group')}")
        self.lbl_tt_intervals.setText(_t("tt_intervals_label"))
        self.lbl_travel_mode.setText(_t("tt_mode_label"))
        cur_tm = self.cmb_travel_mode.currentData() or "walk"
        self.cmb_travel_mode.blockSignals(True)
        self.cmb_travel_mode.clear()
        for mode_k in ("walk", "bike", "drive", "custom"):
            self.cmb_travel_mode.addItem(_t(f"tt_mode_{mode_k}"), mode_k)
        self.cmb_travel_mode.setCurrentIndex(max(0, self.cmb_travel_mode.findData(cur_tm)))
        self.cmb_travel_mode.blockSignals(False)
        self.lbl_tt_speed.setText(_t("tt_speed_label"))
        self.chk_tt_iso.setText(_t("tt_generate_iso"))
        self.chk_tt_circ.setText(_t("generate_circles"))
        self.btn_run_tt.setText(f"⏱️ {_t('btn_run_tt')}")
        self._update_tt_preview()

        # Page 4: Settings
        self.grp_repair.setTitle(f"🔧 {_t('network_repair_group')}")
        self.lbl_gap.setText(_t("gap_tolerance"))
        self.spn_gap.setToolTip(_t("gap_tolerance_tip"))
        self.chk_disc.setText(_t("only_disconnected"))
        self.chk_disc.setToolTip(_t("only_disconnected_tip"))
        self.chk_node.setText(_t("node_crossings"))
        self.chk_node.setToolTip(_t("node_crossings_tip"))

        self.grp_entry.setTitle(f"🎯 {_t('park_entry_group')}")
        self.lbl_entry_mode.setText(_t("entry_mode"))
        cur_origin = self.cmb_origin.currentData() or "boundary"
        self.cmb_origin.clear()
        self.cmb_origin.addItem(_t("entry_boundary"), "boundary")
        self.cmb_origin.addItem(_t("entry_centroid"), "centroid")
        self.cmb_origin.setCurrentIndex(max(0, self.cmb_origin.findData(cur_origin)))
        self.lbl_snap.setText(_t("max_snap"))
        self.spn_snap.setToolTip(_t("max_snap_tip"))
        self.lbl_area.setText(_t("min_park_area"))
        self.spn_area.setToolTip(_t("min_park_area_tip"))
        self.lbl_fca_decay.setText(_t("fca_decay_label"))
        self.spn_fca_decay.setToolTip(_t("fca_decay_tip"))
        self.chk_offset.setText(_t("include_snap_offset"))

        self.grp_attrs.setTitle(f"🏷️ {_t('attrs_group')}")
        self.lbl_weight.setText(_t("weight_field"))
        self.cmb_weight.setToolTip(_t("weight_field_tip"))
        self.lbl_cap_field.setText(_t("cap_field_label"))
        self.cmb_cap_field.setToolTip(_t("cap_field_tip"))
        self.lbl_name_field.setText(_t("name_field_label"))
        self.cmb_name_field.setToolTip(_t("name_field_tip"))

        self.grp_outputs.setTitle(f"📐 {_t('outputs_group')}")
        self.lbl_buf.setText(_t("polygon_buffer"))
        self.spn_buf.setToolTip(_t("polygon_buffer_tip"))
        self.lbl_speed.setText(_t("walking_speed"))
        self.chk_debug.setText(_t("add_debug"))

        # Sticky Footer & Report Dialog
        self.btn_about.setText(f"ℹ️ {_t('btn_about')}")
        self.btn_report.setText(f"📑 {_t('btn_open_report')}")
        self.btn_save_report.setText(f"💾 {_t('btn_save_report')}")
        if self._report_dlg is not None:
            self._report_dlg.setWindowTitle(_t("report_dialog_title"))

        self._update_bottom_run_text()
        if not bool(self.btn_run.property("running")):
            self.lbl_status.setText(f"🟠 {_t('status_ready')}")
        if not self.txt_report.toPlainText().strip() or "Henüz" in self.txt_report.toPlainText():
            self.txt_report.setHtml(_t("no_report_yet"))

    # ==================================================================
    # Layer Auto-Detection & QSettings
    # ==================================================================
    def _guess_layers(self) -> None:
        hints = (
            (self.cmb_roads, ("yol", "sokak", "cadde", "road", "street", "highway", "ulasim", "ulaşım", "network")),
            (
                self.cmb_parks,
                (
                    "donati", "donatı", "okul", "egitim", "eğitim", "saglik", "sağlık",
                    "yesil", "yeşil", "park", "istasyon", "durak", "hedef", "facility",
                    "school", "green", "health", "cami", "ibadet", "ticaret",
                ),
            ),
            (self.cmb_buildings, ("ada", "konut", "bina", "parsel", "yapi", "yapı", "building", "block", "residential")),
        )
        for combo, words in hints:
            for i in range(combo.count()):
                lyr = combo.layer(i)
                if lyr is not None and any(k in lyr.name().lower() for k in words):
                    combo.setLayer(lyr)
                    break

    def _load_settings(self) -> None:
        s = QSettings()
        g = lambda k, d: s.value(SETTINGS_PREFIX + k, d)
        saved_lang = str(g("language", s.value("UrbanAccessibilityAnalysis_v60/language", "en")))
        idx = self.cmb_lang.findData(saved_lang)
        if idx >= 0:
            self.cmb_lang.setCurrentIndex(idx)
            self._current_lang = saved_lang

        self.txt_distances.setText(str(g("distances", "500, 750, 1000")))
        self.chk_poly.setChecked(str(g("poly", "false")).lower() == "true")
        self.chk_circ.setChecked(str(g("circ", "false")).lower() == "true")
        self.chk_selected.setChecked(str(g("selected", "false")).lower() == "true")

        self.spn_cap_dist.setValue(float(g("cap_dist", 500)))
        self.spn_population.setValue(float(g("total_population", 0)))
        preset_val = str(g("mpyy_preset", "custom"))
        p_idx = self.cmb_mpyy_preset.findData(preset_val)
        if p_idx >= 0:
            self.cmb_mpyy_preset.blockSignals(True)
            self.cmb_mpyy_preset.setCurrentIndex(p_idx)
            self.cmb_mpyy_preset.blockSignals(False)

        self.spn_ref_area.blockSignals(True)
        self.spn_ref_cap.blockSignals(True)
        self.spn_ref_area.setValue(float(g("ref_area_m2", 500)))
        self.spn_ref_cap.setValue(float(g("ref_capacity", 100)))
        self.spn_ref_area.blockSignals(False)
        self.spn_ref_cap.blockSignals(False)

        self.spn_gap.setValue(float(g("gap", 15)))
        self.chk_disc.setChecked(str(g("only_disc", "false")).lower() == "true")
        self.chk_node.setChecked(str(g("node", "true")).lower() == "true")

        origin_val = str(g("origin", "boundary"))
        o_idx = self.cmb_origin.findData(origin_val)
        if o_idx >= 0:
            self.cmb_origin.setCurrentIndex(o_idx)

        bmode_val = str(g("bldg_mode", "facade"))
        b_idx = self.cmb_bldg_mode.findData(bmode_val)
        if b_idx >= 0:
            self.cmb_bldg_mode.setCurrentIndex(b_idx)

        self.spn_snap.setValue(float(g("snap", 200)))
        self.spn_area.setValue(float(g("min_area", 0)))
        self.spn_fca_decay.setValue(float(g("fca_decay", 1.5)))
        self.chk_offset.setChecked(str(g("offset", "false")).lower() == "true")
        self.spn_buf.setValue(float(g("buf", 28)))
        self.chk_debug.setChecked(str(g("debug", "false")).lower() == "true")
        self.spn_speed.setValue(float(g("speed", 4.8)))

        self.txt_time_intervals.setText(str(g("tt_intervals", "5, 10, 15")))
        tm_val = str(g("tt_mode", "walk"))
        tm_idx = self.cmb_travel_mode.findData(tm_val)
        if tm_idx >= 0:
            self.cmb_travel_mode.blockSignals(True)
            self.cmb_travel_mode.setCurrentIndex(tm_idx)
            self.cmb_travel_mode.blockSignals(False)
        self.spn_tt_speed.blockSignals(True)
        self.spn_tt_speed.setValue(float(g("tt_speed", 4.8)))
        self.spn_tt_speed.blockSignals(False)
        self.chk_tt_iso.setChecked(str(g("tt_iso", "true")).lower() == "true")
        self.chk_tt_circ.setChecked(str(g("tt_circ", "false")).lower() == "true")

    def _save_settings(self) -> None:
        s = QSettings()
        b = lambda v: "true" if v else "false"
        items = (
            ("language", self._current_lang),
            ("distances", self.txt_distances.text()),
            ("poly", b(self.chk_poly.isChecked())),
            ("circ", b(self.chk_circ.isChecked())),
            ("selected", b(self.chk_selected.isChecked())),
            ("cap_dist", self.spn_cap_dist.value()),
            ("total_population", self.spn_population.value()),
            ("mpyy_preset", self.cmb_mpyy_preset.currentData()),
            ("ref_area_m2", self.spn_ref_area.value()),
            ("ref_capacity", self.spn_ref_cap.value()),
            ("gap", self.spn_gap.value()),
            ("only_disc", b(self.chk_disc.isChecked())),
            ("node", b(self.chk_node.isChecked())),
            ("origin", self.cmb_origin.currentData()),
            ("bldg_mode", self.cmb_bldg_mode.currentData()),
            ("snap", self.spn_snap.value()),
            ("min_area", self.spn_area.value()),
            ("fca_decay", self.spn_fca_decay.value()),
            ("offset", b(self.chk_offset.isChecked())),
            ("buf", self.spn_buf.value()),
            ("debug", b(self.chk_debug.isChecked())),
            ("speed", self.spn_speed.value()),
            ("tt_intervals", self.txt_time_intervals.text()),
            ("tt_mode", self.cmb_travel_mode.currentData()),
            ("tt_speed", self.spn_tt_speed.value()),
            ("tt_iso", b(self.chk_tt_iso.isChecked())),
            ("tt_circ", b(self.chk_tt_circ.isChecked())),
        )
        for k, v in items:
            s.setValue(SETTINGS_PREFIX + k, v)

    def _warn(self, text: str) -> None:
        QMessageBox.warning(self, self._tr("plugin_title"), text)

    def _on_about_clicked(self) -> None:
        QMessageBox.information(
            self,
            self._tr("about_title"),
            self._tr("about_body", PLUGIN_VERSION),
        )

    def _save_report(self) -> None:
        path, _flt = QFileDialog.getSaveFileName(
            self,
            self._tr("save_report_title"),
            "accessibility_analysis_report.html",
            self._tr("save_report_filter"),
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                if path.lower().endswith(".txt"):
                    fh.write(self.txt_report.toPlainText())
                else:
                    fh.write(
                        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                        "<title>Accessibility Analysis Report</title></head><body>"
                        f"{self.txt_report.toHtml()}</body></html>"
                    )
        except OSError as exc:
            self._warn(f"Failed to save report:\n{exc}")

    def _set_running(self, running: bool) -> None:
        self.btn_run.setProperty("running", running)
        self.btn_run.style().unpolish(self.btn_run)
        self.btn_run.style().polish(self.btn_run)
        self._update_bottom_run_text()
        self.tabs.setEnabled(not running)
        self.road_bar.setEnabled(not running)
        self.cmb_lang.setEnabled(not running)
        self.btn_run_route.setEnabled(not running)
        self.btn_run_cap.setEnabled(not running)
        self.btn_run_tt.setEnabled(not running)

    def cancel_running(self) -> None:
        if self._task is not None:
            self._task.cancel()

    # ==================================================================
    # Isolated Execution Per Page (route_access / capacity_only / travel_time)
    # ==================================================================
    def _on_run_clicked(self) -> None:
        if self._task is not None:
            self.lbl_status.setText(f"⏳ {self._tr('status_cancelling')}")
            self._task.cancel()
            return
        idx = self.tabs.currentIndex()
        if idx == 1:
            self._start(mode="capacity_only")
        elif idx == 2:
            self._start(mode="travel_time")
        else:
            self._start(mode="route_access")

    def _start(self, mode: str = "route_access") -> None:
        if self._task is not None:
            return
        r_layer = self.cmb_roads.currentLayer()
        time_mins: List[float] = []

        if mode == "travel_time":
            try:
                time_mins = parse_thresholds(self.txt_time_intervals.text())
            except ValueError as exc:
                self._warn(str(exc))
                return
            g_layer = self.cmb_tt_origin.currentLayer() or self.cmb_parks.currentLayer()
            b_layer = self.cmb_tt_dest.currentLayer()
            speed_kmh = float(self.spn_tt_speed.value())
            thresholds = mpyy_standards.minutes_to_meters(time_mins, speed_kmh)
            gen_poly = self.chk_tt_iso.isChecked()
            gen_circ = self.chk_tt_circ.isChecked()
        elif mode == "capacity_only":
            g_layer = self.cmb_cap_origin.currentLayer() or self.cmb_parks.currentLayer()
            b_layer = self.cmb_cap_dest.currentLayer() or self.cmb_buildings.currentLayer()
            speed_kmh = float(self.spn_speed.value())
            thresholds = [float(self.spn_cap_dist.value())]
            gen_poly = False
            gen_circ = False
        else:
            try:
                thresholds = parse_thresholds(self.txt_distances.text())
            except ValueError as exc:
                self._warn(str(exc))
                return
            g_layer = self.cmb_parks.currentLayer()
            b_layer = self.cmb_buildings.currentLayer()
            speed_kmh = float(self.spn_speed.value())
            gen_poly = self.chk_poly.isChecked()
            gen_circ = self.chk_circ.isChecked()

        if r_layer is None or g_layer is None:
            self._warn(self._tr("msg_select_layers"))
            return

        project = QgsProject.instance()
        self._calc_crs, self._crs_note = choose_calc_crs(r_layer, project)

        def make_input(
            layer: Any,
            field: Optional[str] = None,
            cap_field: Optional[str] = None,
            name_field: Optional[str] = None,
        ) -> dict:
            use_sel = self.chk_selected.isChecked() and layer.selectedFeatureCount() > 0
            fields_list = [f for f in (field, cap_field, name_field) if f]
            return {
                "source": QgsVectorLayerFeatureSource(layer),
                "fids": list(layer.selectedFeatureIds()) if use_sel else None,
                "field": field,
                "fields": fields_list,
                "cap_field": cap_field,
                "name_field": name_field,
            }

        cap_field = self.cmb_cap_field.currentField() if g_layer == self.cmb_parks.currentLayer() else ""
        name_field = self.cmb_name_field.currentField() if g_layer == self.cmb_parks.currentLayer() else ""
        weight_field = (
            self.cmb_weight.currentField()
            if (b_layer is not None and b_layer == self.cmb_buildings.currentLayer())
            else ""
        )

        inputs = {
            "roads": make_input(r_layer),
            "parks": make_input(g_layer, cap_field=cap_field or None, name_field=name_field or None),
        }
        if b_layer is not None:
            inputs["buildings"] = make_input(b_layer, field=weight_field or None)

        total_pop_val = float(self.spn_population.value()) if mode == "capacity_only" else 0.0
        params = {
            "analysis_mode": mode,
            "thresholds": thresholds,
            "time_intervals_min": time_mins,
            "gap_tol": self.spn_gap.value(),
            "only_disconnected": self.chk_disc.isChecked(),
            "node_crossings": self.chk_node.isChecked(),
            "origin_mode": self.cmb_origin.currentData() or "boundary",
            "bldg_mode": self.cmb_bldg_mode.currentData() or "facade",
            "max_snap": self.spn_snap.value(),
            "min_area": self.spn_area.value(),
            "include_offset": self.chk_offset.isChecked(),
            "speed_kmh": speed_kmh,
            "generate_polygons": gen_poly,
            "polygon_buffer": self.spn_buf.value(),
            "generate_circles": gen_circ,
            "add_debug": self.chk_debug.isChecked(),
            "enable_capacity": (mode == "capacity_only"),
            "total_population": total_pop_val,
            "mpyy_preset": self.cmb_mpyy_preset.currentData() or "custom",
            "ref_area_m2": self.spn_ref_area.value(),
            "ref_capacity": self.spn_ref_cap.value(),
            "fca_decay": self.spn_fca_decay.value(),
            "use_weight": bool(weight_field) or (total_pop_val > 0.0),
            "weight_label": weight_field or self._tr("pop_default_label"),
        }
        self._params = params
        self._save_settings()

        self._task = AnalysisTask(
            inputs, params, self._calc_crs, project.transformContext(), lang=self._current_lang
        )
        self._task.status_message.connect(self.lbl_status.setText)
        self._task.progressChanged.connect(lambda p: self.progress.setValue(int(p)))
        self._task.finished_signal.connect(self._on_finished)
        self._t_start = time.time()
        self.progress.setValue(0)
        self.lbl_status.setText(f"⏳ {self._tr('status_running')}")
        self._set_running(True)
        QgsApplication.taskManager().addTask(self._task)

    def _on_finished(self, ok: bool) -> None:
        task = self._task
        self._task = None
        self._set_running(False)
        if task is None:
            return

        if ok and task.result_data is not None:
            try:
                self.lbl_status.setText(f"📦 {self._tr('status_generating_layers')}")
                QgsApplication.processEvents()
                mode = (self._params or {}).get("analysis_mode", "route_access")
                if mode == "travel_time":
                    base_title = self._tr("group_tt_prefix")
                elif mode == "capacity_only":
                    base_title = self._tr("group_cap_prefix")
                else:
                    base_title = self._tr("plugin_title")
                group_title = f"{base_title} – {time.strftime('%H:%M:%S')}"
                build_layers(
                    task.result_data,
                    self._params or {},
                    self._calc_crs,
                    QgsProject.instance(),
                    group_title,
                    lang=self._current_lang,
                )
                html = report.build_report_html(
                    task.result_data,
                    self._params or {},
                    task.elapsed,
                    self._crs_note,
                    lang=self._current_lang,
                )
                self.txt_report.setHtml(html)
                self.progress.setValue(100)
                self.lbl_status.setText(f"✅ {self._tr('status_completed', task.elapsed)}")
                if self.iface:
                    self.iface.messageBar().pushSuccess(
                        self._tr("plugin_title"),
                        self._tr("msg_completed_bar", group_title),
                    )
                    self._show_report_dialog()
            except Exception as exc:
                import traceback
                log(traceback.format_exc())
                self.lbl_status.setText(f"❌ {self._tr('status_error')}")
                self._warn(f"Error creating map layers:\n{exc}")
        elif task.isCanceled():
            self.progress.setValue(0)
            self.lbl_status.setText(f"⚠️ {self._tr('status_cancelled')}")
        else:
            self.progress.setValue(0)
            self.lbl_status.setText(f"❌ {self._tr('status_error')}")
            if task.error:
                log(task.error)
                last_line = task.error.strip().splitlines()[-1]
                self._warn(f"Analysis error:\n{last_line}\n\n(See QGIS Log Messages panel)")
            else:
                self._warn(self._tr("status_error"))

    def closeEvent(self, event: Any) -> None:
        if self._report_dlg is not None and self._report_dlg.isVisible():
            self._report_dlg.close()
        self.closingPlugin.emit()
        event.accept()


# Compatibility alias for legacy imports
GreenAccessDialog = GreenAccessDockWidget
