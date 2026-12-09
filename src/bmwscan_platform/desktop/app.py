from __future__ import annotations

import sys
from pathlib import Path

from bmwscan_platform.core.models import PROFILES
from bmwscan_platform.infrastructure.ediabas_detection import EdiabasAutoDetector
from bmwscan_platform.infrastructure.sqlite_repository import SqliteSessionRepository


def main() -> int:
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (
            QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
            QMainWindow, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
        )
    except ImportError:
        print("PySide6 is required for the desktop app. Install with: py -m pip install -e \".[desktop]\"")
        return 1

    app = QApplication(sys.argv)
    app.setApplicationName("BMWScan Platform")
    root = Path.home() / "BMWScan Platform"
    root.mkdir(parents=True, exist_ok=True)
    repository = SqliteSessionRepository(root / "bmwscan.db")

    window = QMainWindow()
    window.setWindowTitle("BMWScan Platform // DIAGNOSTIC CONTROL")
    window.resize(1180, 760)
    central = QWidget()
    layout = QVBoxLayout(central)
    layout.setContentsMargins(28, 24, 28, 24)
    layout.setSpacing(14)

    heading = QLabel("BMWSCAN // DIAGNOSTIC CONTROL")
    heading.setObjectName("heading")
    subtitle = QLabel("LOCAL WORKSTATION  •  E39 / E46  •  MS43 / MS45  •  BUILD 0.1")
    subtitle.setObjectName("subtitle")
    layout.addWidget(heading)
    layout.addWidget(subtitle)

    controls = QHBoxLayout()
    profile_picker = QComboBox()
    for profile in PROFILES.values():
        profile_picker.addItem(f"{profile.name} — {profile.verification.value}", profile.key)
    controls.addWidget(QLabel("Vehicle profile"))
    controls.addWidget(profile_picker, 1)
    discover = QPushButton("AUTO-DETECT CONNECTION + ECU")
    controls.addWidget(discover)
    layout.addLayout(controls)

    cards = QGridLayout()
    for column, (title, value, detail) in enumerate((
        ("LINK STATUS", "OFFLINE", "Awaiting EDIABAS runtime / cable"),
        ("RECORDER", "ARMED", "Local SQLite session store"),
        ("SAFETY STATE", "READ-ONLY", "Actuations require explicit future approval"),
    )):
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setObjectName("statusCard")
        card_layout = QVBoxLayout(card)
        card_layout.addWidget(QLabel(title))
        main_value = QLabel(value)
        main_value.setObjectName("cardValue")
        card_layout.addWidget(main_value)
        detail_label = QLabel(detail)
        detail_label.setObjectName("cardDetail")
        card_layout.addWidget(detail_label)
        cards.addWidget(card, 0, column)
    layout.addLayout(cards)

    layout.addWidget(QLabel("Recorded sessions"))
    table = QTableWidget(0, 4)
    table.setHorizontalHeaderLabels(["Started", "Profile", "Source", "Status"])
    table.horizontalHeader().setStretchLastSection(True)
    for row, session in enumerate(repository.list_sessions()):
        table.insertRow(row)
        table.setItem(row, 0, QTableWidgetItem(str(session["started_at"])))
        table.setItem(row, 1, QTableWidgetItem(str(session["profile_key"])))
        table.setItem(row, 2, QTableWidgetItem(str(session["source"])))
        table.setItem(row, 3, QTableWidgetItem("Recorded"))
    layout.addWidget(table, 1)

    status = QLabel("SYSTEM: READY FOR OFFLINE REPLAY")
    status.setObjectName("statusLine")
    status.setWordWrap(True)
    layout.addWidget(status)

    def auto_detect() -> None:
        report = EdiabasAutoDetector().detect()
        profile_text = ", ".join(report.candidate_profiles) or "no confirmed profile"
        ecu_text = report.ecu.variant if report.ecu else "no ECU response"
        status.setText(
            f"SYSTEM: {report.summary.upper()}  |  ECU: {ecu_text}  |  PROFILE: {profile_text}"
        )
        if report.candidate_profiles:
            index = profile_picker.findData(report.candidate_profiles[0])
            if index >= 0:
                profile_picker.setCurrentIndex(index)
        if report.warnings:
            status.setToolTip("\n".join(report.warnings))

    discover.clicked.connect(auto_detect)

    app.setStyleSheet("""
        QWidget { background: #111512; color: #d7dacd; font-family: 'Bahnschrift', 'Arial'; font-size: 13px; }
        QLabel#heading { color: #e1e5d5; font-size: 26px; font-weight: 800; letter-spacing: 1px; }
        QLabel#subtitle { color: #899183; font-size: 11px; letter-spacing: 1px; }
        QLabel#cardValue { color: #d9a441; font-size: 22px; font-weight: 700; }
        QLabel#cardDetail { color: #8e9688; }
        QLabel#statusLine { color: #d9a441; background: #171c17; border-left: 3px solid #b3312d; padding: 9px; }
        QFrame#statusCard { background: #1b211b; border: 1px solid #3c4539; border-top: 3px solid #69745d; padding: 10px; }
        QComboBox, QTableWidget { background: #181d18; border: 1px solid #485243; padding: 7px; }
        QTableWidget { gridline-color: #394234; }
        QHeaderView::section { background: #2a3029; color: #c8ccbe; border: 0; padding: 7px; font-weight: 700; }
        QPushButton { background: #b06d2a; color: #141714; border: 1px solid #d0964b; padding: 9px 14px; font-weight: 800; }
        QPushButton:hover { background: #cf8538; }
        QPushButton:pressed { background: #7f4a1d; }
    """)

    window.setCentralWidget(central)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
