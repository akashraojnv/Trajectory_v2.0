from PyQt6.QtCore import QEasingCurve, Qt, QPropertyAnimation
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from .theme import PALETTE


def panel(layout=None):
    frame = QFrame()
    frame.setObjectName("Panel")
    if layout is None:
        layout = QVBoxLayout()
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(12)
    frame.setLayout(layout)
    return frame


def section_heading(title, hint=None):
    layout = QVBoxLayout()
    layout.setSpacing(2)
    label = QLabel(title)
    label.setObjectName("SectionTitle")
    layout.addWidget(label)
    if hint:
        h = QLabel(hint)
        h.setObjectName("SectionHint")
        h.setWordWrap(True)
        layout.addWidget(h)
    return layout


def metric(label, value="-"):
    frame = QFrame()
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 18, 0)
    layout.setSpacing(1)
    value_label = QLabel(value)
    value_label.setObjectName("MetricValue")
    title = QLabel(label.upper())
    title.setObjectName("MetricLabel")
    layout.addWidget(value_label)
    layout.addWidget(title)
    frame.value_label = value_label
    return frame


def path_row(label, placeholder, browse_callback):
    row = QHBoxLayout()
    row.setSpacing(8)
    left = QLabel(label)
    left.setMinimumWidth(120)
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    button = QPushButton("Browse")
    button.clicked.connect(lambda: browse_callback(edit))
    row.addWidget(left)
    row.addWidget(edit, 1)
    row.addWidget(button)
    return row, edit


def _label(text, muted=False, wrap=False):
    label = QLabel(text)
    if muted:
        label.setObjectName("Muted")
    label.setWordWrap(wrap)
    return label


def status_dot(text, state="neutral"):
    colors = {
        "neutral": "#87919A",
        "ok": PALETTE["green"],
        "warn": PALETTE["amber"],
        "error": PALETTE["red"],
    }
    label = QLabel("●  " + text)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setStyleSheet(f"color: {colors.get(state, colors['neutral'])}; font-weight: 600;")
    return label


def set_status_dot(label, prefix, paths):
    if paths:
        if not isinstance(paths, (list, tuple)):
            paths = [paths]
        import os

        names = ", ".join(os.path.basename(str(p)) for p in paths)
        label.setText(f"●  {prefix}: {names}")
        label.setStyleSheet(f"color: {PALETTE['green']}; font-weight: 600;")
    else:
        label.setText(f"●  {prefix}: not found")
        label.setStyleSheet(f"color: {PALETTE['red']}; font-weight: 600;")


def fade_in(widget, duration=360, enabled=True):
    if not enabled:
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutQuart)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    widget._fade_animation = animation
    animation.start()
