PALETTE = {
    "canvas": "#F3F1EB",
    "surface": "#FBFAF6",
    "surface_alt": "#EEECE5",
    "ink": "#172230",
    "muted": "#66717D",
    "line": "#D8D5CC",
    "navy": "#193A55",
    "navy_hover": "#244B69",
    "amber": "#D98732",
    "amber_soft": "#F5E5D2",
    "green": "#2D765B",
    "green_soft": "#DDECE5",
    "red": "#A64B43",
    "red_soft": "#F3DEDB",
    "blue": "#477C9D",
}


def stylesheet():
    p = PALETTE
    return f"""
    QWidget {{ color: {p["ink"]}; font-family: "Segoe UI Variable", "Aptos", "Segoe UI"; font-size: 10pt; }}
    QMainWindow, QWidget#AppRoot {{ background: {p["canvas"]}; }}
    QLabel, QCheckBox, QRadioButton {{ color: {p["ink"]}; }}
    QWidget#Sidebar {{ background: {p["navy"]}; border: 0; }}
    QLabel#Brand {{ color: #F7F2E8; font-size: 14pt; font-weight: 700; letter-spacing: 0.4px; }}
    QPushButton#NavButton {{ background: transparent; color: #DCE4E8; border: 0; border-radius: 8px; padding: 11px 14px; text-align: left; font-weight: 600; }}
    QPushButton#NavButton:hover {{ background: rgba(255,255,255,0.08); color: white; }}
    QPushButton#NavButton[active="true"] {{ background: {p["canvas"]}; color: {p["navy"]}; }}
    QLabel#Version {{ color: #9FB0BA; font-size: 8pt; }}
    QLabel#PageTitle {{ font-size: 22pt; font-weight: 700; color: {p["ink"]}; }}
    QLabel#PageSubtitle {{ font-size: 10pt; color: {p["muted"]}; }}
    QLabel#SectionTitle {{ font-size: 11pt; font-weight: 700; }}
    QLabel#SectionHint, QLabel#Muted {{ font-size: 9pt; color: {p["muted"]}; }}
    QLabel#MetricValue {{ font-size: 18pt; font-weight: 700; color: {p["navy"]}; }}
    QLabel#MetricLabel {{ font-size: 8pt; color: {p["muted"]}; text-transform: uppercase; }}
    QFrame#Panel {{ background: {p["surface"]}; border: 1px solid {p["line"]}; border-radius: 12px; }}
    QStatusBar {{ background: {p["surface"]}; border-top: 1px solid {p["line"]}; }}
    QToolTip {{ background: {p["ink"]}; color: white; border: 0; padding: 6px; }}
    QPushButton {{ background: {p["surface_alt"]}; color: {p["ink"]}; border: 1px solid {p["line"]}; border-radius: 8px; padding: 8px 13px; font-weight: 600; }}
    QPushButton:hover {{ background: #E6E3DA; }}
    QPushButton:pressed {{ background: #DCD8CE; }}
    QPushButton:disabled {{ color: #9A9EA2; background: #EDEBE5; }}
    QPushButton#PrimaryButton {{ background: {p["navy"]}; color: white; border: 1px solid {p["navy"]}; padding: 9px 16px; }}
    QPushButton#PrimaryButton:hover {{ background: {p["navy_hover"]}; }}
    QPushButton#AccentButton {{ background: {p["amber"]}; color: white; border: 1px solid {p["amber"]}; }}
    QPushButton#DangerButton {{ color: {p["red"]}; }}
    QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {{ background: white; color: {p["ink"]}; border: 1px solid {p["line"]}; border-radius: 7px; padding: 7px 9px; selection-background-color: {p["amber"]}; min-height: 20px; }}
    QComboBox QAbstractItemView {{ background: white; color: {p["ink"]}; selection-background-color: {p["amber_soft"]}; selection-color: {p["ink"]}; }}
    QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {p["blue"]}; }}
    QLineEdit:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled, QComboBox:disabled {{ background: {p["surface_alt"]}; color: #92989D; }}
    QComboBox::drop-down {{ border: 0; width: 24px; }}
    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {p["line"]}; border-radius: 5px; background: white; }}
    QCheckBox::indicator:checked {{ background: {p["navy"]}; border: 1px solid {p["navy"]}; }}
    QProgressBar {{ background: {p["surface_alt"]}; border: 0; border-radius: 4px; max-height: 8px; color: transparent; }}
    QProgressBar::chunk {{ background: {p["amber"]}; border-radius: 4px; }}
    QTabWidget::pane {{ border: 0; background: transparent; }}
    QTabBar::tab {{ background: transparent; color: {p["muted"]}; padding: 8px 13px; border-bottom: 2px solid transparent; font-weight: 600; }}
    QTabBar::tab:selected {{ color: {p["navy"]}; border-bottom: 2px solid {p["amber"]}; }}
    QPlainTextEdit {{ background: #202B35; color: #DDE5E8; border: 0; border-radius: 8px; padding: 8px; font-family: "Cascadia Mono", Consolas; font-size: 9pt; }}
    QScrollArea {{ border: 0; background: transparent; }}
    QScrollArea#WheelRowsScroll {{ background: {p["surface"]}; border: 1px solid {p["line"]}; border-radius: 8px; }}
    QScrollArea#WheelRowsScroll QWidget#WheelRowsHost, QScrollArea#WheelRowsScroll > QWidget > QWidget {{ background: {p["surface"]}; color: {p["ink"]}; }}
    QScrollBar:vertical {{ width: 11px; background: transparent; margin: 2px; }}
    QScrollBar:horizontal {{ height: 11px; background: transparent; margin: 2px; }}
    QScrollBar::handle {{ background: #C4C0B7; min-height: 28px; border-radius: 4px; }}
    QScrollBar::handle:hover {{ background: #AAA69D; }}
    QFrame#AboutPanel {{ background: {p["navy"]}; border: 1px solid {p["navy_hover"]}; border-radius: 12px; }}
    QFrame#AboutPanel QLabel#AboutSectionTitle {{ color: white; font-size: 12pt; font-weight: 700; }}
    QFrame#AboutPanel QLabel#AboutBody {{ color: #E4EBEF; font-size: 9.5pt; }}
    QFrame#AboutPanel QFrame#AboutDivider {{ background: #49657A; max-height: 1px; }}
    QLabel#OverlayMetrics {{ background: {p["amber_soft"]}; color: #6F461E; border: 1px solid #E2C39F; border-radius: 8px; padding: 9px 12px; font-weight: 700; }}
    QTableWidget {{ background: transparent; border: 0; gridline-color: {p["line"]}; alternate-background-color: #F5F3ED; selection-background-color: {p["amber_soft"]}; }}
    QHeaderView::section {{ background: {p["surface_alt"]}; border: 0; border-bottom: 1px solid {p["line"]}; padding: 8px; font-weight: 700; }}
    """
