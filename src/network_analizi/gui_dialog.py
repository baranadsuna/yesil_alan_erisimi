# -*- coding: utf-8 -*-
"""
Dockable 4-page studio GUI for Network Accessibility Analysis v6.6.0.
Author / Developer: Baran Adsuna (https://github.com/baranadsuna)
CRS Standard: EPSG:5253 (TUREF / TM30)
Dual Compatible: QGIS 3.22+ and QGIS 4.x (Qt5 & Qt6)

Layout:
  - Header card (title, version / CRS pills, language, dock controls)
  - Shared road network card with live feature count and CRS check
  - Page 1 (Route): From -> To street-network route accessibility
  - Page 2 (Capacity): MPYY EK-2 / dynamic capacity and E2SFCA adequacy
  - Page 3 (Time): outward 5 / 10 / 15-min travel-time isochrones
  - Page 4 (Settings): shared network topology, snapping and field overrides
  - Sticky footer: progress, status, report, and one context-aware run button
"""
from __future__ import annotations

import os
import re
import time
from typing import Any, List, Optional, Sequence, Tuple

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
    QGridLayout,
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
from .compat import align_center, align_right, align_top, dock_left, dock_left_right, dock_none, dock_right, layer_filter
from .outputs import build_layers

PLUGIN_VERSION = "6.6.0"
SETTINGS_PREFIX = "UrbanAccessibilityAnalysis_v61/"
MAX_THRESHOLDS = 10
SNAP_EDGE_MARGIN_PX = 18  # Only snap when dragged within 18px of the outer left/right edge

TAB_ROUTE, TAB_CAPACITY, TAB_TIME, TAB_SETTINGS = 0, 1, 2, 3
TAB_ACCENTS = {TAB_ROUTE: "route", TAB_CAPACITY: "capacity", TAB_TIME: "time"}
TAB_MODES = {TAB_ROUTE: "route_access", TAB_CAPACITY: "capacity_only", TAB_TIME: "travel_time"}

# ----------------------------------------------------------------------
# Design tokens
#   ink #0f172a · body #334155 · muted #64748b · line #e2e8f0 · canvas #f1f5f9
#   primary teal #0f766e · route blue #2563eb · capacity amber #d97706
#   time emerald #059669 · danger #dc2626
# @UI@ is replaced at runtime with the absolute path of the ui/ icon folder.
# ----------------------------------------------------------------------
STYLE = """
QWidget#dockBody, QWidget#pageBody, QScrollArea#pageScroll, QWidget#qt_scrollarea_viewport {
    background: #f1f5f9;
}
QWidget {
    font-family: "Segoe UI", "Inter", Arial, sans-serif;
    font-size: 12px;
    color: #334155;
}
QDockWidget::title {
    text-align: left;
    background: #0f172a;
    color: #e2e8f0;
    padding: 6px 10px;
}
QScrollArea#pageScroll { border: none; }

/* ---------- Header ---------- */
QFrame#header {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0f172a, stop:1 #134e4a);
    border-radius: 12px;
}
QLabel#appTitle { color: #ffffff; font-size: 15px; font-weight: 700; background: transparent; }
QLabel#appSubtitle { color: #99f6e4; font-size: 11px; background: transparent; }
QLabel#pill {
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #e2e8f0;
    border-radius: 9px;
    padding: 1px 8px;
    font-size: 10px;
    font-weight: 600;
}
QLabel#pill[tone="crs"] { color: #5eead4; border: 1px solid rgba(94, 234, 212, 0.55); }
QPushButton#dockBtn {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.20);
    border-radius: 6px;
    color: #e2e8f0;
    min-width: 26px; max-width: 26px;
    min-height: 22px; max-height: 22px;
    padding: 0px;
    font-size: 12px;
}
QPushButton#dockBtn:hover { background: rgba(255, 255, 255, 0.22); color: #ffffff; }
QComboBox#langSelector {
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.25);
    color: #f8fafc;
    border-radius: 7px;
    padding: 2px 22px 2px 8px;
    min-height: 20px;
    font-size: 11px;
    font-weight: 600;
}
QComboBox#langSelector::down-arrow { image: url("@UI@/chevron-down-light.svg"); width: 10px; height: 10px; }

/* ---------- Tabs (underline navigation) ---------- */
QTabWidget::pane { border: none; top: 0px; background: #f1f5f9; }
QTabBar::tab {
    background: transparent;
    color: #64748b;
    border: none;
    border-bottom: 2px solid #e2e8f0;
    padding: 7px 6px;
    font-weight: 600;
}
QTabBar::tab:hover { color: #0f172a; border-bottom: 2px solid #cbd5e1; }
QTabBar::tab:selected { color: #0f766e; border-bottom: 2px solid #0f766e; }

/* ---------- Cards ---------- */
QFrame#card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; }
QLabel#cardTitle { color: #0f172a; font-size: 12px; font-weight: 700; background: transparent; }
QLabel#stepBadge {
    min-width: 20px; max-width: 20px; min-height: 20px; max-height: 20px;
    border-radius: 10px;
    background: #0f766e;
    color: #ffffff;
    font-size: 10px;
    font-weight: 700;
}
QLabel#stepBadge[accent="route"] { background: #2563eb; }
QLabel#stepBadge[accent="capacity"] { background: #d97706; }
QLabel#stepBadge[accent="time"] { background: #059669; }
QLabel#stepBadge[accent="neutral"] { background: #e2e8f0; color: #334155; }
QLabel#fieldLabel { color: #475569; font-size: 11px; font-weight: 600; background: transparent; }
QLabel#hint { color: #64748b; font-size: 11px; background: transparent; }

QLabel#pageIntro { border-radius: 8px; padding: 8px 10px; font-size: 11px; }
QLabel#pageIntro[accent="route"] { background: #eff6ff; color: #1e3a8a; }
QLabel#pageIntro[accent="capacity"] { background: #fffbeb; color: #78350f; }
QLabel#pageIntro[accent="time"] { background: #ecfdf5; color: #065f46; }
QLabel#pageIntro[accent="neutral"] { background: #ffffff; color: #475569; border: 1px solid #e2e8f0; }

QLabel#preview {
    border-radius: 8px;
    padding: 7px 9px;
    font-size: 11px;
    background: #f8fafc;
    border: 1px dashed #cbd5e1;
    color: #334155;
}
QLabel#preview[accent="capacity"] { background: #fffbeb; border: 1px dashed #fcd34d; color: #78350f; }
QLabel#preview[accent="time"] { background: #ecfdf5; border: 1px dashed #6ee7b7; color: #065f46; }

QLabel#roadsInfo { font-size: 11px; background: transparent; }
QLabel#roadsInfo[state="ok"] { color: #047857; }
QLabel#roadsInfo[state="warn"] { color: #b45309; }
QLabel#roadsInfo[state="empty"] { color: #64748b; }

/* ---------- Inputs ---------- */
QLineEdit#textInput, QComboBox, QDoubleSpinBox {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 4px 8px;
    min-height: 22px;
    color: #0f172a;
    selection-background-color: #99f6e4;
    selection-color: #0f172a;
}
QComboBox { padding-right: 26px; }
QLineEdit#textInput:hover, QComboBox:hover, QDoubleSpinBox:hover { border: 1px solid #94a3b8; }
QLineEdit#textInput:focus, QComboBox:focus, QDoubleSpinBox:focus { border: 2px solid #0f766e; }
QLineEdit#textInput:disabled, QComboBox:disabled, QDoubleSpinBox:disabled { background: #f1f5f9; color: #94a3b8; }
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
}
QComboBox::down-arrow { image: url("@UI@/chevron-down.svg"); width: 11px; height: 11px; }
QComboBox QAbstractItemView {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    color: #0f172a;
    selection-background-color: #ccfbf1;
    selection-color: #0f172a;
    outline: 0px;
}
QDoubleSpinBox { padding-right: 24px; }
QDoubleSpinBox::up-button {
    subcontrol-origin: padding; subcontrol-position: top right;
    width: 22px; height: 15px;
    border: none; border-left: 1px solid #e2e8f0;
    background: #f8fafc; border-top-right-radius: 7px;
}
QDoubleSpinBox::down-button {
    subcontrol-origin: padding; subcontrol-position: bottom right;
    width: 22px; height: 15px;
    border: none; border-left: 1px solid #e2e8f0;
    background: #f8fafc; border-bottom-right-radius: 7px;
}
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover { background: #e2e8f0; }
QDoubleSpinBox::up-arrow { image: url("@UI@/chevron-up.svg"); width: 9px; height: 9px; }
QDoubleSpinBox::down-arrow { image: url("@UI@/chevron-down.svg"); width: 9px; height: 9px; }

QCheckBox { spacing: 8px; color: #334155; background: transparent; }
QCheckBox::indicator {
    width: 16px; height: 16px;
    border: 1px solid #94a3b8;
    border-radius: 4px;
    background: #ffffff;
}
QCheckBox::indicator:hover { border: 1px solid #0f766e; }
QCheckBox::indicator:checked { background: #0f766e; border: 1px solid #0f766e; image: url("@UI@/check.svg"); }
QCheckBox::indicator:disabled { background: #f1f5f9; border: 1px solid #cbd5e1; }

/* ---------- Preset chips ---------- */
QPushButton#chip {
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 9px;
    padding: 3px 8px;
    min-height: 18px;
    font-size: 11px;
    color: #334155;
}
QPushButton#chip:hover { border: 1px solid #64748b; color: #0f172a; }
QPushButton#chip:checked { background: #0f766e; border: 1px solid #0f766e; color: #ffffff; }
QPushButton#chip[accent="route"]:checked { background: #2563eb; border: 1px solid #2563eb; }
QPushButton#chip[accent="time"]:checked { background: #059669; border: 1px solid #059669; }

/* ---------- Footer ---------- */
QFrame#footer { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; }
QProgressBar {
    border: none;
    background: #e2e8f0;
    border-radius: 3px;
    min-height: 6px; max-height: 6px;
}
QProgressBar::chunk { background: #0f766e; border-radius: 3px; }
QLabel#statusLine { color: #475569; font-size: 11px; background: transparent; }
QPushButton#ghostBtn {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 7px 10px;
    color: #334155;
    font-weight: 600;
}
QPushButton#ghostBtn:hover { background: #f1f5f9; border: 1px solid #cbd5e1; color: #0f172a; }
QPushButton#runButton {
    background: #0f766e;
    color: #ffffff;
    font-size: 12px;
    font-weight: 700;
    padding: 8px 14px;
    border: none;
    border-radius: 8px;
}
QPushButton#runButton:hover { background: #115e59; }
QPushButton#runButton[accent="route"] { background: #2563eb; }
QPushButton#runButton[accent="route"]:hover { background: #1d4ed8; }
QPushButton#runButton[accent="capacity"] { background: #d97706; }
QPushButton#runButton[accent="capacity"]:hover { background: #b45309; }
QPushButton#runButton[accent="time"] { background: #059669; }
QPushButton#runButton[accent="time"]:hover { background: #047857; }
QPushButton#runButton[running="true"] { background: #dc2626; }
QPushButton#runButton[running="true"]:hover { background: #b91c1c; }

/* ---------- Report dialog ---------- */
QDialog#reportDialog { background: #f1f5f9; }
QDialog#reportDialog QTextBrowser {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 6px;
}
QCheckBox#bareCheck { spacing: 0px; }
QLabel#checkLabel { color: #334155; background: transparent; }
QLabel#checkLabel:disabled { color: #94a3b8; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px 1px 2px 2px; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 3px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #94a3b8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { background: #0f172a; color: #f8fafc; border: none; padding: 5px 7px; }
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


def _repolish(widget: QWidget) -> None:
    """Re-applies the stylesheet after a dynamic property change."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _field_on(layer: Any, field: Optional[str]) -> str:
    """Returns `field` only when it exists on `layer` (layers may differ per page)."""
    if not field or layer is None:
        return ""
    try:
        return field if layer.fields().indexFromName(field) >= 0 else ""
    except Exception:
        return ""


class _ClickLabel(QLabel):
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802 (Qt override)
        super(_ClickLabel, self).mouseReleaseEvent(event)
        if self.isEnabled():
            self.clicked.emit()


class WrapCheckBox(QWidget):
    """
    Checkbox whose caption word-wraps, so long translated captions never force the
    narrow dock wider than the screen. Mirrors the QCheckBox API the dock uses.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super(WrapCheckBox, self).__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 1, 0, 1)
        lay.setSpacing(6)
        self.box = QCheckBox()
        self.box.setObjectName("bareCheck")
        self.label = _ClickLabel()
        self.label.setObjectName("checkLabel")
        self.label.setWordWrap(True)
        self.label.clicked.connect(self.box.toggle)
        lay.addWidget(self.box, 0, align_top())
        lay.addWidget(self.label, 1)

    @property
    def toggled(self) -> Any:
        return self.box.toggled

    def setText(self, text: str) -> None:
        self.label.setText(text)

    def text(self) -> str:
        return self.label.text()

    def setToolTip(self, text: str) -> None:
        self.box.setToolTip(text)
        self.label.setToolTip(text)

    def isChecked(self) -> bool:
        return self.box.isChecked()

    def setChecked(self, checked: bool) -> None:
        self.box.setChecked(bool(checked))


class SectionCard(QFrame):
    """White rounded card with an optional numbered badge and a title row."""

    def __init__(self, step: str = "", accent: str = "neutral", parent: Optional[QWidget] = None):
        super(SectionCard, self).__init__(parent)
        self.setObjectName("card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 12)
        outer.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(8)
        self._badge = QLabel(step)
        self._badge.setObjectName("stepBadge")
        self._badge.setProperty("accent", accent)
        self._badge.setAlignment(align_center())
        self._badge.setVisible(bool(step))
        self._title = QLabel()
        self._title.setObjectName("cardTitle")
        self._title.setWordWrap(True)
        head.addWidget(self._badge)
        head.addWidget(self._title, 1)
        outer.addLayout(head)

        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        outer.addLayout(self.body)

    def setTitle(self, text: str) -> None:
        self._title.setText(text)

    def title(self) -> str:
        return self._title.text()


class GreenAccessDockWidget(QDockWidget):
    """
    4-page studio for Route Access, MPYY Capacity, and Travel-Time analyses.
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
        self._last_result: Optional[dict] = None
        self._last_elapsed = 0.0
        self._report_html = ""
        self._current_lang = "en"
        self._last_analysis_tab = TAB_ROUTE
        self._plugin_dir = os.path.dirname(os.path.abspath(__file__))
        self._cap_origin_custom = False
        self._cap_dest_custom = False
        self._tt_origin_custom = False
        self._tt_dest_custom = False
        self._report_dlg: Optional[QDialog] = None
        self._dist_chips: List[Tuple[QPushButton, str]] = []
        self._time_chips: List[Tuple[QPushButton, str]] = []

        self._build_ui()
        self._load_settings()
        self._apply_translations()

    def _tr(self, key: str, *args, **kwargs) -> str:
        return i18n.tr(key, self._current_lang, *args, **kwargs)

    # ==================================================================
    # Reduced snap threshold & explicit dock controls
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
            w = max(self.width(), 420)
            h = max(self.height(), 640)
            self.setGeometry(mw.center().x() - w // 2, mw.center().y() - h // 2, w, h)
        self.show()
        self.raise_()

    def _dock_to_right(self) -> None:
        self.setAllowedAreas(dock_left_right())
        self.setFloating(False)
        if self.iface:
            self.iface.addDockWidget(dock_right(), self)
        self.show()

    # ==================================================================
    # Widget factories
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
        s.setMinimumWidth(118)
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

    @staticmethod
    def _field_label() -> QLabel:
        lbl = QLabel()
        lbl.setObjectName("fieldLabel")
        lbl.setWordWrap(True)
        return lbl

    @staticmethod
    def _labeled(layout: QVBoxLayout, label: QLabel, widget: QWidget) -> None:
        """Label stacked above its input (best fit for narrow docks)."""
        box = QVBoxLayout()
        box.setSpacing(3)
        box.addWidget(label)
        box.addWidget(widget)
        layout.addLayout(box)

    @staticmethod
    def _inline(layout: QVBoxLayout, label: QLabel, widget: QWidget) -> None:
        """Label on the left, compact numeric input on the right."""
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(label, 1)
        row.addWidget(widget)
        layout.addLayout(row)

    @staticmethod
    def _intro(accent: str) -> QLabel:
        lbl = QLabel()
        lbl.setObjectName("pageIntro")
        lbl.setProperty("accent", accent)
        lbl.setWordWrap(True)
        return lbl

    @staticmethod
    def _page() -> Tuple[QScrollArea, QVBoxLayout]:
        """Each page scrolls on its own so the tab bar and footer stay fixed."""
        scroll = QScrollArea()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame if hasattr(QFrame, "Shape") else QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff if hasattr(Qt, "ScrollBarPolicy") else Qt.ScrollBarAlwaysOff
        )
        body = QWidget()
        body.setObjectName("pageBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 10, 4, 10)
        lay.setSpacing(10)
        scroll.setWidget(body)
        return scroll, lay

    def _chip_grid(
        self,
        presets: Sequence[Tuple[str, str]],
        target: QLineEdit,
        accent: str,
        store: List[Tuple[QPushButton, str]],
    ) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(5)
        grid.setVerticalSpacing(5)
        for i, (label, text) in enumerate(presets):
            b = QPushButton(label)
            b.setObjectName("chip")
            b.setProperty("accent", accent)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor if hasattr(Qt, "CursorShape") else Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=text: target.setText(t))
            grid.addWidget(b, i // 2, i % 2)
            store.append((b, text))
        target.textChanged.connect(lambda txt, s=store: self._sync_chips(s, txt))
        return grid

    @staticmethod
    def _sync_chips(store: List[Tuple[QPushButton, str]], text: str) -> None:
        """Highlights the preset chip that matches the typed thresholds."""
        try:
            current = parse_thresholds(text)
        except ValueError:
            current = []
        for btn, preset in store:
            try:
                btn.setChecked(parse_thresholds(preset) == current)
            except ValueError:
                btn.setChecked(False)

    # ==================================================================
    # Main layout
    # ==================================================================
    def _build_ui(self) -> None:
        ui_dir = os.path.join(self._plugin_dir, "ui").replace("\\", "/")
        self.setStyleSheet(STYLE.replace("@UI@", ui_dir))

        outer = QWidget()
        outer.setObjectName("dockBody")
        root = QVBoxLayout(outer)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        root.addWidget(self._build_header())
        root.addWidget(self._build_road_card())

        # --- 4 independent pages ---
        self.tabs = QTabWidget()
        self.tabs.setObjectName("modernTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(False)
        self.tabs.tabBar().setExpanding(True)
        self.tabs.tabBar().setDrawBase(False)

        self.tab_route = self._create_route_tab()
        self.tab_capacity = self._create_capacity_tab()
        self.tab_time = self._create_travel_time_tab()
        self.tab_adv = self._create_settings_tab()

        self.tabs.addTab(self.tab_route, "Route")
        self.tabs.addTab(self.tab_capacity, "Capacity")
        self.tabs.addTab(self.tab_time, "Time")
        self.tabs.addTab(self.tab_adv, "Settings")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

        root.addWidget(self._build_footer())

        self.setWidget(outer)
        self._build_report_dialog()

        # Auto-detect layers and keep sub-page combos synced initially
        self._guess_layers()
        self._sync_subpage_layers_from_route()
        self._update_roads_info()
        self._update_capacity_preview()
        self._update_tt_preview()

    def _build_header(self) -> QFrame:
        self.header_card = QFrame()
        self.header_card.setObjectName("header")
        h_lay = QVBoxLayout(self.header_card)
        h_lay.setContentsMargins(12, 10, 12, 10)
        h_lay.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        self.lbl_icon = QLabel()
        self.lbl_icon.setStyleSheet("background: transparent;")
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
        self.lbl_app_subtitle = QLabel()
        self.lbl_app_subtitle.setObjectName("appSubtitle")
        self.lbl_app_subtitle.setWordWrap(True)
        title_vbox.addWidget(self.lbl_app_title)
        title_vbox.addWidget(self.lbl_app_subtitle)
        top_row.addLayout(title_vbox, 1)
        h_lay.addLayout(top_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(5)
        fixed_pol = QSizePolicy.Policy.Maximum if hasattr(QSizePolicy, "Policy") else QSizePolicy.Maximum
        self.badge_ver = QLabel(f"v{PLUGIN_VERSION}")
        self.badge_ver.setObjectName("pill")
        self.badge_ver.setSizePolicy(fixed_pol, fixed_pol)
        self.badge_crs = QLabel("EPSG:5253")
        self.badge_crs.setObjectName("pill")
        self.badge_crs.setProperty("tone", "crs")
        self.badge_crs.setSizePolicy(fixed_pol, fixed_pol)
        meta_row.addWidget(self.badge_ver)
        meta_row.addWidget(self.badge_crs)
        meta_row.addStretch(1)

        self.cmb_lang = QComboBox()
        self.cmb_lang.setObjectName("langSelector")
        self.cmb_lang.setSizePolicy(fixed_pol, fixed_pol)
        for code, label in i18n.LANGUAGES.items():
            self.cmb_lang.addItem(label, code)
        self.cmb_lang.currentIndexChanged.connect(self._on_language_changed)
        meta_row.addWidget(self.cmb_lang)

        self.btn_dock_l = QPushButton("←")
        self.btn_dock_f = QPushButton("⤢")
        self.btn_dock_r = QPushButton("→")
        for btn, slot in (
            (self.btn_dock_l, self._dock_to_left),
            (self.btn_dock_f, self._undock_free),
            (self.btn_dock_r, self._dock_to_right),
        ):
            btn.setObjectName("dockBtn")
            btn.clicked.connect(slot)
            meta_row.addWidget(btn)
        h_lay.addLayout(meta_row)
        return self.header_card

    def _build_road_card(self) -> QFrame:
        self.road_bar = QFrame()
        self.road_bar.setObjectName("card")
        rb = QVBoxLayout(self.road_bar)
        rb.setContentsMargins(12, 9, 12, 10)
        rb.setSpacing(5)

        self.lbl_roads = QLabel()
        self.lbl_roads.setObjectName("cardTitle")
        self.cmb_roads = QgsMapLayerComboBox()
        self.cmb_roads.setFilters(layer_filter("LineLayer"))
        self._combo_policy(self.cmb_roads)
        self.lbl_roads_info = QLabel()
        self.lbl_roads_info.setObjectName("roadsInfo")
        self.lbl_roads_info.setWordWrap(True)

        rb.addWidget(self.lbl_roads)
        rb.addWidget(self.cmb_roads)
        rb.addWidget(self.lbl_roads_info)
        self.cmb_roads.layerChanged.connect(self._update_roads_info)
        return self.road_bar

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("footer")
        f_lay = QVBoxLayout(footer)
        f_lay.setContentsMargins(10, 9, 10, 10)
        f_lay.setSpacing(7)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        f_lay.addWidget(self.progress)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("statusLine")
        self.lbl_status.setWordWrap(True)
        f_lay.addWidget(self.lbl_status)

        action_row = QHBoxLayout()
        action_row.setSpacing(6)
        self.btn_about = QPushButton()
        self.btn_about.setObjectName("ghostBtn")
        self.btn_about.clicked.connect(self._on_about_clicked)

        self.btn_report = QPushButton()
        self.btn_report.setObjectName("ghostBtn")
        self.btn_report.clicked.connect(self._show_report_dialog)

        self.btn_run = QPushButton()
        self.btn_run.setObjectName("runButton")
        self.btn_run.setProperty("running", False)
        self.btn_run.setProperty("accent", "route")
        self.btn_run.setCursor(
            Qt.CursorShape.PointingHandCursor if hasattr(Qt, "CursorShape") else Qt.PointingHandCursor
        )
        self.btn_run.clicked.connect(self._on_run_clicked)

        action_row.addWidget(self.btn_about)
        action_row.addWidget(self.btn_report)
        action_row.addWidget(self.btn_run, 1)
        f_lay.addLayout(action_row)
        return footer

    def _build_report_dialog(self) -> None:
        self._report_dlg = QDialog(self)
        self._report_dlg.setObjectName("reportDialog")
        self._report_dlg.resize(720, 600)
        lay = QVBoxLayout(self._report_dlg)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(10)
        self.txt_report = QTextBrowser()
        self.txt_report.setOpenExternalLinks(True)
        lay.addWidget(self.txt_report, 1)

        btn_row = QHBoxLayout()
        self.btn_save_report = QPushButton()
        self.btn_save_report.setObjectName("ghostBtn")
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
    # Page 1: Route access (From -> To street-network distances)
    # ==================================================================
    def _create_route_tab(self) -> QWidget:
        page, lay = self._page()
        self.lbl_route_intro = self._intro("route")
        lay.addWidget(self.lbl_route_intro)

        self.grp_layers = SectionCard("1", "route")
        f = self.grp_layers.body
        self.cmb_parks = QgsMapLayerComboBox()
        self.cmb_parks.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_buildings = QgsMapLayerComboBox()
        self.cmb_buildings.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_buildings.setAllowEmptyLayer(True)
        self.cmb_bldg_mode = QComboBox()
        self.cmb_bldg_mode.addItem("Closest road-facing facade to From", "facade")
        self.cmb_bldg_mode.addItem("Polygon centroid", "centroid")
        self.chk_selected = WrapCheckBox()

        self.lbl_parks = self._field_label()
        self.lbl_buildings = self._field_label()
        self.lbl_bldg_mode = self._field_label()
        for lbl, wdg in (
            (self.lbl_parks, self.cmb_parks),
            (self.lbl_buildings, self.cmb_buildings),
            (self.lbl_bldg_mode, self.cmb_bldg_mode),
        ):
            self._combo_policy(wdg)
            self._labeled(f, lbl, wdg)
        f.addWidget(self.chk_selected)
        lay.addWidget(self.grp_layers)

        self.grp_thresholds = SectionCard("2", "route")
        v = self.grp_thresholds.body
        self.txt_distances = QLineEdit("500, 750, 1000")
        self.txt_distances.setObjectName("textInput")
        v.addWidget(self.txt_distances)
        v.addLayout(
            self._chip_grid(
                (
                    ("250 · 500", "250, 500"),
                    ("500 · 750 · 1000", "500, 750, 1000"),
                    ("300 · 500 · 1000", "300, 500, 1000"),
                    ("400 · 800 · 1200", "400, 800, 1200"),
                ),
                self.txt_distances,
                "route",
                self._dist_chips,
            )
        )
        self.lbl_thresholds_hint = QLabel()
        self.lbl_thresholds_hint.setObjectName("hint")
        self.lbl_thresholds_hint.setWordWrap(True)
        v.addWidget(self.lbl_thresholds_hint)

        # Optional geometry extras (off by default so Route outputs stay tidy)
        self.chk_poly = WrapCheckBox()
        self.chk_circ = WrapCheckBox()
        v.addWidget(self.chk_poly)
        v.addWidget(self.chk_circ)
        lay.addWidget(self.grp_thresholds)
        lay.addStretch(1)

        self.cmb_parks.layerChanged.connect(self._on_route_from_changed)
        self.cmb_buildings.layerChanged.connect(self._on_route_to_changed)
        return page

    # ==================================================================
    # Page 2: MPYY & dynamic capacity analysis
    # ==================================================================
    def _create_capacity_tab(self) -> QWidget:
        page, lay = self._page()
        self.lbl_cap_intro = self._intro("capacity")
        lay.addWidget(self.lbl_cap_intro)

        self.grp_cap_layers = SectionCard("1", "capacity")
        f_cl = self.grp_cap_layers.body
        self.lbl_cap_from = self._field_label()
        self.cmb_cap_origin = QgsMapLayerComboBox()
        self.cmb_cap_origin.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self._combo_policy(self.cmb_cap_origin)
        self.lbl_cap_to = self._field_label()
        self.cmb_cap_dest = QgsMapLayerComboBox()
        self.cmb_cap_dest.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_cap_dest.setAllowEmptyLayer(True)
        self._combo_policy(self.cmb_cap_dest)
        self.lbl_cap_dist = self._field_label()
        self.spn_cap_dist = self._spin(50, 10000, 500, 0, " m", 50)

        self._labeled(f_cl, self.lbl_cap_from, self.cmb_cap_origin)
        self._labeled(f_cl, self.lbl_cap_to, self.cmb_cap_dest)
        self._inline(f_cl, self.lbl_cap_dist, self.spn_cap_dist)
        lay.addWidget(self.grp_cap_layers)

        self.grp_capacity = SectionCard("2", "capacity")
        c_lay = self.grp_capacity.body
        self.lbl_total_pop = self._field_label()
        self.spn_population = self._spin(0, 100000000, 0, 0, "", 1000)
        self._labeled(c_lay, self.lbl_total_pop, self.spn_population)

        self.lbl_mpyy_preset = self._field_label()
        self.cmb_mpyy_preset = QComboBox()
        self._combo_policy(self.cmb_mpyy_preset)
        for key in mpyy_standards.MPYY_PRESETS.keys():
            self.cmb_mpyy_preset.addItem(key, key)
        self._labeled(c_lay, self.lbl_mpyy_preset, self.cmb_mpyy_preset)

        self.lbl_ref_baseline = self._field_label()
        c_lay.addWidget(self.lbl_ref_baseline)
        ref_row = QHBoxLayout()
        ref_row.setSpacing(6)
        self.spn_ref_area = self._spin(1, 1000000, 500, 0, " m²", 50)
        self.lbl_ref_eq = QLabel("=")
        self.lbl_ref_eq.setObjectName("cardTitle")
        self.spn_ref_cap = self._spin(1, 1000000, 100, 0, "", 10)
        ref_row.addWidget(self.spn_ref_area, 1)
        ref_row.addWidget(self.lbl_ref_eq)
        ref_row.addWidget(self.spn_ref_cap, 1)
        c_lay.addLayout(ref_row)

        self.lbl_cap_preview = QLabel()
        self.lbl_cap_preview.setObjectName("preview")
        self.lbl_cap_preview.setProperty("accent", "capacity")
        self.lbl_cap_preview.setWordWrap(True)
        c_lay.addWidget(self.lbl_cap_preview)
        lay.addWidget(self.grp_capacity)
        lay.addStretch(1)

        self.cmb_cap_origin.activated.connect(self._mark_cap_origin_custom)
        self.cmb_cap_dest.activated.connect(self._mark_cap_dest_custom)
        self.cmb_cap_dest.layerChanged.connect(self._update_capacity_preview)
        self.cmb_mpyy_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.spn_population.valueChanged.connect(self._on_total_pop_changed)
        self.spn_ref_area.valueChanged.connect(self._on_manual_baseline_edited)
        self.spn_ref_cap.valueChanged.connect(self._on_manual_baseline_edited)
        return page

    # ==================================================================
    # Page 3: Outward travel-time (5 / 10 / 15 min)
    # ==================================================================
    def _create_travel_time_tab(self) -> QWidget:
        page, lay = self._page()
        self.lbl_tt_banner = self._intro("time")
        lay.addWidget(self.lbl_tt_banner)

        self.grp_tt_layers = SectionCard("1", "time")
        f_tl = self.grp_tt_layers.body
        self.lbl_tt_origin = self._field_label()
        self.cmb_tt_origin = QgsMapLayerComboBox()
        self.cmb_tt_origin.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self._combo_policy(self.cmb_tt_origin)
        self.lbl_tt_dest = self._field_label()
        self.cmb_tt_dest = QgsMapLayerComboBox()
        self.cmb_tt_dest.setFilters(layer_filter("PolygonLayer", "PointLayer"))
        self.cmb_tt_dest.setAllowEmptyLayer(True)
        self._combo_policy(self.cmb_tt_dest)
        self._labeled(f_tl, self.lbl_tt_origin, self.cmb_tt_origin)
        self._labeled(f_tl, self.lbl_tt_dest, self.cmb_tt_dest)
        lay.addWidget(self.grp_tt_layers)

        self.grp_tt_params = SectionCard("2", "time")
        f_tp = self.grp_tt_params.body
        self.lbl_tt_intervals = self._field_label()
        self.txt_time_intervals = QLineEdit("5, 10, 15")
        self.txt_time_intervals.setObjectName("textInput")
        self._labeled(f_tp, self.lbl_tt_intervals, self.txt_time_intervals)
        f_tp.addLayout(
            self._chip_grid(
                (
                    ("5 · 10 · 15", "5, 10, 15"),
                    ("3 · 5 · 10", "3, 5, 10"),
                    ("5 · 10 · 15 · 20", "5, 10, 15, 20"),
                    ("10 · 20 · 30", "10, 20, 30"),
                ),
                self.txt_time_intervals,
                "time",
                self._time_chips,
            )
        )

        self.lbl_travel_mode = self._field_label()
        self.cmb_travel_mode = QComboBox()
        self._combo_policy(self.cmb_travel_mode)
        for mode_k in ("walk", "bike", "drive", "custom"):
            self.cmb_travel_mode.addItem(mode_k, mode_k)
        self._labeled(f_tp, self.lbl_travel_mode, self.cmb_travel_mode)

        self.lbl_tt_speed = self._field_label()
        self.spn_tt_speed = self._spin(1.0, 120.0, 4.8, 1, " km/h", 0.5)
        self._inline(f_tp, self.lbl_tt_speed, self.spn_tt_speed)

        self.lbl_tt_preview = QLabel()
        self.lbl_tt_preview.setObjectName("preview")
        self.lbl_tt_preview.setProperty("accent", "time")
        self.lbl_tt_preview.setWordWrap(True)
        f_tp.addWidget(self.lbl_tt_preview)

        self.chk_tt_iso = WrapCheckBox()
        self.chk_tt_iso.setChecked(True)
        self.chk_tt_circ = WrapCheckBox()
        f_tp.addWidget(self.chk_tt_iso)
        f_tp.addWidget(self.chk_tt_circ)
        lay.addWidget(self.grp_tt_params)
        lay.addStretch(1)

        self.cmb_tt_origin.activated.connect(self._mark_tt_origin_custom)
        self.cmb_tt_dest.activated.connect(self._mark_tt_dest_custom)
        self.cmb_travel_mode.currentIndexChanged.connect(self._on_travel_mode_changed)
        self.spn_tt_speed.valueChanged.connect(self._on_tt_speed_edited)
        self.txt_time_intervals.textChanged.connect(self._update_tt_preview)
        return page

    # ==================================================================
    # Page 4: Shared network settings & field overrides
    # ==================================================================
    def _create_settings_tab(self) -> QWidget:
        page, lay = self._page()
        self.lbl_settings_intro = self._intro("neutral")
        lay.addWidget(self.lbl_settings_intro)

        self.grp_repair = SectionCard("A", "neutral")
        f_rep = self.grp_repair.body
        self.spn_gap = self._spin(0, 100, 15, 0, " m")
        self.chk_node = WrapCheckBox()
        self.chk_node.setChecked(True)
        self.chk_disc = WrapCheckBox()
        self.lbl_gap = self._field_label()
        self._inline(f_rep, self.lbl_gap, self.spn_gap)
        f_rep.addWidget(self.chk_node)
        f_rep.addWidget(self.chk_disc)
        lay.addWidget(self.grp_repair)

        self.grp_entry = SectionCard("B", "neutral")
        f_ent = self.grp_entry.body
        self.cmb_origin = QComboBox()
        self._combo_policy(self.cmb_origin)
        self.cmb_origin.addItem("All facades / boundary", "boundary")
        self.cmb_origin.addItem("Centroid", "centroid")
        self.spn_snap = self._spin(10, 2000, 200, 0, " m")
        self.spn_area = self._spin(0, 1e7, 0, 0, " m²", 100)
        self.spn_fca_decay = self._spin(0.0, 5.0, 0.0, 2, "", 0.1)
        self.chk_offset = WrapCheckBox()

        self.lbl_entry_mode = self._field_label()
        self.lbl_snap = self._field_label()
        self.lbl_area = self._field_label()
        self.lbl_fca_decay = self._field_label()
        self._labeled(f_ent, self.lbl_entry_mode, self.cmb_origin)
        for lbl, spn in (
            (self.lbl_snap, self.spn_snap),
            (self.lbl_area, self.spn_area),
            (self.lbl_fca_decay, self.spn_fca_decay),
        ):
            self._inline(f_ent, lbl, spn)
        f_ent.addWidget(self.chk_offset)
        lay.addWidget(self.grp_entry)

        self.grp_attrs = SectionCard("C", "neutral")
        f_att = self.grp_attrs.body
        self.lbl_weight = self._field_label()
        self.cmb_weight = QgsFieldComboBox()
        self.cmb_weight.setAllowEmptyFieldName(True)
        self.cmb_buildings.layerChanged.connect(self.cmb_weight.setLayer)
        self.cmb_weight.setLayer(self.cmb_buildings.currentLayer())

        self.lbl_cap_field = self._field_label()
        self.cmb_cap_field = QgsFieldComboBox()
        self.cmb_cap_field.setAllowEmptyFieldName(True)
        self.cmb_parks.layerChanged.connect(self.cmb_cap_field.setLayer)
        self.cmb_cap_field.setLayer(self.cmb_parks.currentLayer())

        self.lbl_name_field = self._field_label()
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
            self._labeled(f_att, lbl, wdg)
        lay.addWidget(self.grp_attrs)

        self.grp_outputs = SectionCard("D", "neutral")
        f_out = self.grp_outputs.body
        self.spn_buf = self._spin(1, 500, 28, 0, " m")
        self.spn_speed = self._spin(1.0, 60.0, 4.8, 1, " km/h", 0.5)
        self.chk_debug = WrapCheckBox()
        self.lbl_buf = self._field_label()
        self.lbl_speed = self._field_label()
        self._inline(f_out, self.lbl_buf, self.spn_buf)
        self._inline(f_out, self.lbl_speed, self.spn_speed)
        f_out.addWidget(self.chk_debug)
        lay.addWidget(self.grp_outputs)
        lay.addStretch(1)
        return page

    # ==================================================================
    # Layer syncing & live previews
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

    def _update_roads_info(self, *_args: Any) -> None:
        lyr = self.cmb_roads.currentLayer()
        if lyr is None or not lyr.isValid():
            state, text = "empty", self._tr("roads_info_empty")
        else:
            crs = lyr.crs()
            auth = crs.authid() if crs.isValid() else "?"
            n = report.fmt_num(int(lyr.featureCount()), 0, lang=self._current_lang)
            if auth.upper() == "EPSG:5253":
                state, text = "ok", "● " + self._tr("roads_info", n, auth)
            else:
                state, text = "warn", "▲ " + self._tr("roads_info_warn", n, auth)
        self.lbl_roads_info.setText(text)
        if self.lbl_roads_info.property("state") != state:
            self.lbl_roads_info.setProperty("state", state)
            _repolish(self.lbl_roads_info)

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
            f"{report.fmt_m(m)} {unit_min} → {report.fmt_num(round(d), 0, lang=self._current_lang)} m"
            for m, d in zip(mins, dists)
        ]
        self.lbl_tt_preview.setText("⏱  " + "   ·   ".join(parts))

    # ==================================================================
    # Context-aware run button
    # ==================================================================
    def _active_analysis_tab(self) -> int:
        idx = self.tabs.currentIndex()
        return idx if idx in TAB_MODES else self._last_analysis_tab

    def _on_tab_changed(self, idx: int) -> None:
        if idx in TAB_MODES:
            self._last_analysis_tab = idx
        self._update_bottom_run_text()

    def _update_bottom_run_text(self) -> None:
        is_running = bool(self.btn_run.property("running"))
        if is_running:
            self.btn_run.setText(f"■  {self._tr('btn_cancel')}")
            return
        tab = self._active_analysis_tab()
        label = {
            TAB_ROUTE: f"▶  {self._tr('btn_run_route')}",
            TAB_CAPACITY: f"▶  {self._tr('btn_run_cap')}",
            TAB_TIME: f"▶  {self._tr('btn_run_tt')}",
        }[tab]
        self.btn_run.setText(label)
        self.btn_run.setToolTip(label.replace("▶  ", ""))
        accent = TAB_ACCENTS[tab]
        if self.btn_run.property("accent") != accent:
            self.btn_run.setProperty("accent", accent)
            _repolish(self.btn_run)

    # ==================================================================
    # Multilingual updates
    # ==================================================================
    def _on_language_changed(self, index: int) -> None:
        self._current_lang = self.cmb_lang.itemData(index)
        self._apply_translations()
        self._refresh_report()

    def _refresh_report(self) -> None:
        if self._last_result is not None:
            self._report_html = report.build_report_html(
                self._last_result,
                self._params or {},
                self._last_elapsed,
                self._crs_note,
                lang=self._current_lang,
            )
            self.txt_report.setHtml(self._report_html)
        else:
            self._report_html = ""
            self.txt_report.setHtml(self._tr("no_report_yet"))

    def _apply_translations(self) -> None:
        _t = self._tr
        self.setWindowTitle(_t("plugin_title"))
        self.lbl_app_title.setText(_t("plugin_title"))
        self.lbl_app_subtitle.setText(_t("plugin_subtitle"))
        self.lbl_roads.setText(_t("roads_layer").rstrip(":： "))
        self._update_roads_info()

        self.btn_dock_l.setToolTip(_t("btn_dock_left"))
        self.btn_dock_f.setToolTip(_t("btn_dock_float"))
        self.btn_dock_r.setToolTip(_t("btn_dock_right"))

        self.tabs.setTabText(TAB_ROUTE, _t("tab_route"))
        self.tabs.setTabText(TAB_CAPACITY, _t("tab_capacity"))
        self.tabs.setTabText(TAB_TIME, _t("tab_time"))
        self.tabs.setTabText(TAB_SETTINGS, _t("tab_advanced"))

        # Page 1: Route
        self.lbl_route_intro.setText(_t("intro_route"))
        self.grp_layers.setTitle(_t("layers_group"))
        self.lbl_parks.setText(_t("parks_layer"))
        self.lbl_buildings.setText(_t("buildings_layer"))
        self.lbl_bldg_mode.setText(_t("bldg_mode_label"))
        cur_bmode = self.cmb_bldg_mode.currentData() or "facade"
        self.cmb_bldg_mode.clear()
        self.cmb_bldg_mode.addItem(_t("bldg_mode_facade"), "facade")
        self.cmb_bldg_mode.addItem(_t("bldg_mode_centroid"), "centroid")
        self.cmb_bldg_mode.setCurrentIndex(max(0, self.cmb_bldg_mode.findData(cur_bmode)))
        self.chk_selected.setText(_t("use_selected"))
        self.grp_thresholds.setTitle(_t("thresholds_group"))
        self.lbl_thresholds_hint.setText(_t("thresholds_tip"))
        self.chk_poly.setText(_t("generate_polygons"))
        self.chk_circ.setText(_t("generate_circles"))

        # Page 2: Capacity
        self.lbl_cap_intro.setText(_t("intro_capacity"))
        self.grp_cap_layers.setTitle(_t("cap_layers_group"))
        self.lbl_cap_from.setText(_t("cap_from_label"))
        self.lbl_cap_to.setText(_t("cap_to_label"))
        self.lbl_cap_dist.setText(_t("cap_dist_label"))
        self.grp_capacity.setTitle(_t("capacity_group"))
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

        # Page 3: Travel-time
        self.lbl_tt_banner.setText(_t("tt_outward_banner"))
        self.grp_tt_layers.setTitle(_t("tt_layers_group"))
        self.lbl_tt_origin.setText(_t("tt_origin_label"))
        self.lbl_tt_dest.setText(_t("tt_dest_label"))
        self.grp_tt_params.setTitle(_t("tt_params_group"))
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
        self._update_tt_preview()

        # Page 4: Settings
        self.lbl_settings_intro.setText(_t("intro_settings"))
        self.grp_repair.setTitle(_t("network_repair_group"))
        self.lbl_gap.setText(_t("gap_tolerance"))
        self.spn_gap.setToolTip(_t("gap_tolerance_tip"))
        self.chk_disc.setText(_t("only_disconnected"))
        self.chk_disc.setToolTip(_t("only_disconnected_tip"))
        self.chk_node.setText(_t("node_crossings"))
        self.chk_node.setToolTip(_t("node_crossings_tip"))

        self.grp_entry.setTitle(_t("park_entry_group"))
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

        self.grp_attrs.setTitle(_t("attrs_group"))
        self.lbl_weight.setText(_t("weight_field"))
        self.cmb_weight.setToolTip(_t("weight_field_tip"))
        self.lbl_cap_field.setText(_t("cap_field_label"))
        self.cmb_cap_field.setToolTip(_t("cap_field_tip"))
        self.lbl_name_field.setText(_t("name_field_label"))
        self.cmb_name_field.setToolTip(_t("name_field_tip"))

        self.grp_outputs.setTitle(_t("outputs_group"))
        self.lbl_buf.setText(_t("polygon_buffer"))
        self.spn_buf.setToolTip(_t("polygon_buffer_tip"))
        self.lbl_speed.setText(_t("walking_speed"))
        self.chk_debug.setText(_t("add_debug"))

        # Footer & report dialog
        self.btn_about.setText("ⓘ")
        self.btn_about.setToolTip(_t("btn_about"))
        self.btn_report.setText(f"📑  {_t('btn_open_report')}")
        self.btn_save_report.setText(f"💾  {_t('btn_save_report')}")
        if self._report_dlg is not None:
            self._report_dlg.setWindowTitle(_t("report_dialog_title"))

        self._update_bottom_run_text()
        if not bool(self.btn_run.property("running")):
            self.lbl_status.setText(f"● {_t('status_ready')}")
        if self._last_result is None:
            self.txt_report.setHtml(_t("no_report_yet"))

    # ==================================================================
    # Layer auto-detection & QSettings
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
            self.cmb_lang.blockSignals(True)
            self.cmb_lang.setCurrentIndex(idx)
            self.cmb_lang.blockSignals(False)
            self._current_lang = saved_lang

        self.txt_distances.setText(str(g("distances", "500, 750, 1000")))
        self._sync_chips(self._dist_chips, self.txt_distances.text())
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

        o_idx = self.cmb_origin.findData(str(g("origin", "boundary")))
        if o_idx >= 0:
            self.cmb_origin.setCurrentIndex(o_idx)
        b_idx = self.cmb_bldg_mode.findData(str(g("bldg_mode", "facade")))
        if b_idx >= 0:
            self.cmb_bldg_mode.setCurrentIndex(b_idx)

        self.spn_snap.setValue(float(g("snap", 200)))
        self.spn_area.setValue(float(g("min_area", 0)))
        self.spn_fca_decay.setValue(float(g("fca_decay", 0.0)))
        self.chk_offset.setChecked(str(g("offset", "true")).lower() == "true")
        self.spn_buf.setValue(float(g("buf", 28)))
        self.chk_debug.setChecked(str(g("debug", "false")).lower() == "true")
        self.spn_speed.setValue(float(g("speed", 4.8)))

        self.txt_time_intervals.setText(str(g("tt_intervals", "5, 10, 15")))
        self._sync_chips(self._time_chips, self.txt_time_intervals.text())
        tm_idx = self.cmb_travel_mode.findData(str(g("tt_mode", "walk")))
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
        QMessageBox.information(self, self._tr("about_title"), self._tr("about_body", PLUGIN_VERSION))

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
                    # Write the original report fragment (not Qt's re-serialised rich text)
                    body = self._report_html or self._tr("no_report_yet")
                    fh.write(
                        "<!DOCTYPE html>\n<html><head><meta charset='utf-8'>"
                        f"<title>{self._tr('report_dialog_title')}</title></head>"
                        "<body style='font-family:Segoe UI,Arial,sans-serif;max-width:960px;margin:24px auto'>"
                        f"{body}</body></html>\n"
                    )
        except OSError as exc:
            self._warn(f"Failed to save report:\n{exc}")

    def _set_running(self, running: bool) -> None:
        self.btn_run.setProperty("running", running)
        _repolish(self.btn_run)
        self._update_bottom_run_text()
        self.tabs.setEnabled(not running)
        self.road_bar.setEnabled(not running)
        self.cmb_lang.setEnabled(not running)

    def cancel_running(self) -> None:
        if self._task is not None:
            self._task.cancel()

    # ==================================================================
    # Isolated execution per page (route_access / capacity_only / travel_time)
    # ==================================================================
    def _on_run_clicked(self) -> None:
        if self._task is not None:
            self.lbl_status.setText(f"⏳ {self._tr('status_cancelling')}")
            self._task.cancel()
            return
        self._start(mode=TAB_MODES[self._active_analysis_tab()])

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

        # Field overrides apply to any page whose layer actually carries that field
        # (previously they were silently dropped when a page used a different layer).
        cap_field = _field_on(g_layer, self.cmb_cap_field.currentField())
        name_field = _field_on(g_layer, self.cmb_name_field.currentField())
        weight_field = _field_on(b_layer, self.cmb_weight.currentField())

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
            "has_pop_field": bool(weight_field),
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
                self._last_result = task.result_data
                self._last_elapsed = task.elapsed
                self._refresh_report()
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
