from __future__ import annotations

import sys
from pathlib import Path

from bmwscan_platform.application.import_artifacts import ArtifactImportService, UnsupportedArtifactError
from bmwscan_platform.application.recording import RecordingService
from bmwscan_platform.core.models import PROFILES
from bmwscan_platform.desktop.presentation import (
    inspect_import_file, replay_workspace, session_rows, snapshot_rows,
)
from bmwscan_platform.infrastructure.ediabas_detection import EdiabasAutoDetector
from bmwscan_platform.infrastructure.replay_backend import ReplayBackend
from bmwscan_platform.infrastructure.sqlite_repository import SqliteSessionRepository


def main() -> int:
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (
            QApplication, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
            QMainWindow, QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
            QVBoxLayout, QWidget,
        )
    except ImportError:
        print("PySide6 is required for the desktop app. Install with: py -m pip install -e \".[desktop]\"")
        return 1

    app = QApplication(sys.argv)
    app.setApplicationName("BMWScan Platform")
    root = Path.home() / "BMWScan Platform"
    root.mkdir(parents=True, exist_ok=True)
    repository = SqliteSessionRepository(root / "bmwscan.db")
    recording_service = RecordingService(None, repository)
    artifact_import_service = ArtifactImportService(repository)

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

    sessions_label = QLabel("RECORDED SESSIONS // LOCAL ARCHIVE")
    sessions_label.setObjectName("sectionLabel")
    layout.addWidget(sessions_label)
    workspace = QSplitter(Qt.Orientation.Horizontal)
    table = QTableWidget(0, 4)
    table.setHorizontalHeaderLabels(["Started", "Profile", "Source", "Status"])
    table.horizontalHeader().setStretchLastSection(True)
    workspace.addWidget(table)
    inspector = QFrame()
    inspector.setObjectName("inspector")
    inspector_layout = QVBoxLayout(inspector)
    inspector_layout.addWidget(QLabel("SESSION / IMPORT INSPECTOR"))
    inspection = QLabel("Select a session or review an offline scan, drive log, or report file.")
    inspection.setObjectName("cardDetail")
    inspection.setWordWrap(True)
    inspector_layout.addWidget(inspection)
    replay_status = QLabel()
    replay_status.setObjectName("replayStatus")
    replay_status.setWordWrap(True)
    replay_status.hide()
    inspector_layout.addWidget(replay_status)
    snapshot_label = QLabel("CURRENT CHANNEL SNAPSHOT")
    snapshot_label.setObjectName("sectionLabel")
    snapshot_label.hide()
    inspector_layout.addWidget(snapshot_label)
    snapshot_table = QTableWidget(0, 4)
    snapshot_table.setObjectName("snapshotTable")
    snapshot_table.setHorizontalHeaderLabels(["Channel", "Value", "Unit", "Captured"])
    snapshot_table.horizontalHeader().setStretchLastSection(True)
    snapshot_table.setMinimumHeight(180)
    snapshot_table.hide()
    inspector_layout.addWidget(snapshot_table)
    inspector_layout.addStretch(1)
    workspace.addWidget(inspector)
    workspace.setStretchFactor(0, 3)
    workspace.setStretchFactor(1, 2)
    layout.addWidget(workspace, 1)

    archive_controls = QHBoxLayout()
    refresh = QPushButton("REFRESH ARCHIVE")
    review_file = QPushButton("REVIEW OFFLINE FILE")
    replay = QPushButton("OPEN REPLAY WORKSPACE")
    replay.setEnabled(False)
    replay.setToolTip("Enabled for raw scan fixtures once the replay backend is connected.")
    archive_controls.addWidget(refresh)
    archive_controls.addWidget(review_file)
    archive_controls.addWidget(replay)
    archive_controls.addStretch(1)
    layout.addLayout(archive_controls)

    replay_controls = QHBoxLayout()
    reset_cursor = QPushButton("RESET REPLAY CURSOR")
    advance_cursor = QPushButton("ADVANCE TO NEXT SAMPLE")
    reset_cursor.hide()
    advance_cursor.hide()
    replay_controls.addWidget(reset_cursor)
    replay_controls.addWidget(advance_cursor)
    replay_controls.addStretch(1)
    layout.addLayout(replay_controls)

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

    def load_sessions() -> None:
        rows = session_rows(repository.list_sessions())
        table.setRowCount(0)
        for row_index, record in enumerate(rows):
            table.insertRow(row_index)
            table.setItem(row_index, 0, QTableWidgetItem(record.started_at))
            table.setItem(row_index, 1, QTableWidgetItem(record.profile_key))
            table.setItem(row_index, 2, QTableWidgetItem(record.source))
            table.setItem(row_index, 3, QTableWidgetItem(record.state))
            table.item(row_index, 0).setData(Qt.ItemDataRole.UserRole, record.session_id)
        inspection.setText(f"Archive ready: {len(rows)} locally recorded session(s).")

    def show_selection() -> None:
        nonlocal active_recording, active_replay
        selected = table.currentRow()
        if selected < 0:
            return
        session_id = table.item(selected, 0).data(Qt.ItemDataRole.UserRole)
        active_recording = recording_service.load(str(session_id))
        if active_recording is None:
            inspection.setText(f"Session {session_id} is no longer available in the local archive.")
            replay.setEnabled(False)
            return
        active_replay = ReplayBackend(active_recording)
        inspection.setText(
            "LOCAL SESSION\n\n"
            f"ID: {session_id}\n"
            f"Started: {table.item(selected, 0).text()}\n"
            f"Profile: {table.item(selected, 1).text()}\n"
            f"Source: {table.item(selected, 2).text()}\n\n"
            f"Samples: {len(active_recording.samples)}\n\n"
            "Loaded from the local archive. Open the replay workspace to inspect it."
        )
        replay.setEnabled(True)
        replay_status.hide()
        snapshot_label.hide()
        snapshot_table.hide()
        reset_cursor.hide()
        advance_cursor.hide()

    active_recording = None
    active_replay = None

    def render_replay() -> None:
        if active_recording is None or active_replay is None:
            return
        state = replay_workspace(active_recording, active_replay)
        bounds = "no samples" if state.timeline_start is None else (
            f"{state.timeline_start.isoformat()} → {state.timeline_end.isoformat()}"
        )
        replay_status.setText(
            "READ-ONLY REPLAY\n"
            f"Cursor: {state.cursor.isoformat()}\n"
            f"Timeline: {bounds}\n"
            f"Samples: {state.sample_count}  |  Channels: {state.channel_count}"
        )
        rows = snapshot_rows(state)
        snapshot_table.setRowCount(0)
        for row_index, row in enumerate(rows):
            snapshot_table.insertRow(row_index)
            snapshot_table.setItem(row_index, 0, QTableWidgetItem(row.channel))
            snapshot_table.setItem(row_index, 1, QTableWidgetItem(row.value))
            snapshot_table.setItem(row_index, 2, QTableWidgetItem(row.unit))
            snapshot_table.setItem(row_index, 3, QTableWidgetItem(row.captured_at))
        if not rows:
            snapshot_table.setRowCount(1)
            snapshot_table.setItem(0, 0, QTableWidgetItem("No values available at this cursor."))
            snapshot_table.setSpan(0, 0, 1, 4)
        replay_status.show()
        snapshot_label.show()
        snapshot_table.show()
        reset_cursor.show()
        advance_cursor.show()

    def open_replay() -> None:
        if active_replay is None:
            return
        render_replay()
        status.setText("SYSTEM: OFFLINE REPLAY OPEN — NO VEHICLE, ADAPTER, OR WRITE ACTIONS INVOLVED")

    def reset_replay() -> None:
        if active_replay is not None:
            active_replay.reset()
            render_replay()

    def advance_replay() -> None:
        if active_replay is None:
            return
        timestamps = sorted({sample.captured_at for sample in active_replay.timeline()})
        next_timestamp = next((stamp for stamp in timestamps if stamp > active_replay.cursor), None)
        if next_timestamp is not None:
            active_replay.seek(next_timestamp)
        render_replay()

    def review_offline_file() -> None:
        nonlocal active_recording, active_replay
        path, _ = QFileDialog.getOpenFileName(
            window, "Review an offline diagnostic file", str(root),
            "Diagnostic files (*.json *.csv *.txt *.md);;All files (*)",
        )
        if not path:
            return
        try:
            preview = inspect_import_file(path)
            if preview.replayable:
                # The service is local-only: it reads a file, persists one portable session,
                # and never contacts a vehicle, adapter, or cloud service.
                active_recording = artifact_import_service.import_recording(path)
                active_replay = ReplayBackend(active_recording)
                load_sessions()
            else:
                active_recording = None
                active_replay = None
        except (ValueError, UnsupportedArtifactError) as exc:
            QMessageBox.warning(window, "Cannot inspect file", str(exc))
            return
        detail = "\n".join(preview.details) or "No additional metadata."
        inspection.setText(
            f"{preview.kind.upper()}\n\n{preview.summary}\n\n{detail}\n\n"
            + ("Imported into the local archive and loaded for replay. Open the replay workspace to inspect it." if preview.replayable
               else "Preview only: this file type is not replayed as diagnostic data.")
        )
        replay.setEnabled(preview.replayable)
        replay_status.hide()
        snapshot_label.hide()
        snapshot_table.hide()
        reset_cursor.hide()
        advance_cursor.hide()

    refresh.clicked.connect(load_sessions)
    review_file.clicked.connect(review_offline_file)
    replay.clicked.connect(open_replay)
    reset_cursor.clicked.connect(reset_replay)
    advance_cursor.clicked.connect(advance_replay)
    table.itemSelectionChanged.connect(show_selection)
    load_sessions()

    app.setStyleSheet("""
        QWidget { background: #111512; color: #d7dacd; font-family: 'Bahnschrift', 'Arial'; font-size: 13px; }
        QLabel#heading { color: #e1e5d5; font-size: 26px; font-weight: 800; letter-spacing: 1px; }
        QLabel#subtitle { color: #899183; font-size: 11px; letter-spacing: 1px; }
        QLabel#sectionLabel { color: #9da68f; font-size: 11px; font-weight: 800; letter-spacing: 1px; }
        QLabel#cardValue { color: #d9a441; font-size: 22px; font-weight: 700; }
        QLabel#cardDetail { color: #8e9688; }
        QLabel#replayStatus { color: #bdc7b5; background: #151a15; border-left: 3px solid #d9a441; padding: 9px; font-family: 'Cascadia Mono', monospace; }
        QLabel#statusLine { color: #d9a441; background: #171c17; border-left: 3px solid #b3312d; padding: 9px; }
        QFrame#statusCard, QFrame#inspector { background: #1b211b; border: 1px solid #3c4539; border-top: 3px solid #69745d; padding: 10px; }
        QComboBox, QTableWidget { background: #181d18; border: 1px solid #485243; padding: 7px; }
        QTableWidget#snapshotTable { background: #141914; font-family: 'Cascadia Mono', monospace; font-size: 11px; }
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
