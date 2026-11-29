import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QProgressBar, QTableWidget, QTableWidgetItem,
    QHeaderView, QTextEdit, QFrame, QMessageBox, QDialog, QListWidget,
    QSplitter,
    QLineEdit, QCheckBox, QFormLayout, QGroupBox, QSpinBox, QTabWidget,
    QTabBar, QRadioButton, QButtonGroup, QComboBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QFont, QIcon, QColor, QFontDatabase, QKeySequence, QShortcut

from ui.shortcuts import AltShortcutManager

from core.config_loader import load_config, save_config, AppConfig, BackupJob, RetentionConfig
from core.copier import run_backup_job_with_progress, JobResult, ProgressUpdate
from core.retention import run_retention_policy, run_source_cleanup
from core.dvd_tracker import (
    generate_weekly_periods, DvdWeek, CopyProgress, copy_weekly_backups,
    save_dvd_tracker, load_dvd_tracker, get_desktop_dir
)
from core.burner import (
    burn_directory_to_dvd, find_optical_drives, is_burning_tool_available, OpticalDrive
)

def get_asset_path(filename: str) -> str:
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        base = Path(sys._MEIPASS) / "assets"
    else:
        base = Path(__file__).resolve().parent.parent / "assets"
    return str(base / filename)

STYLESHEET = """
QMainWindow, QDialog {
    background-color: #181825;
}
QWidget {
    font-family: 'Vazirmatn', 'Segoe UI', sans-serif;
    color: #cdd6f4;
    font-size: 13px;
}
QFrame.Card {
    background-color: #1e1e2e;
    border-radius: 12px;
    border: 1px solid #313244;
}
QLabel.Title {
    font-size: 19px;
    font-weight: bold;
    color: #89b4fa;
}
QLabel.Subtitle {
    color: #a6adc8;
    font-size: 12px;
}
QPushButton {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 8px;
    padding: 8px 18px;
    font-weight: bold;
    color: #cdd6f4;
}
QPushButton:hover {
    background-color: #45475a;
}
QPushButton:focus {
    border: 2px solid #89b4fa;
}
QPushButton#PrimaryBtn {
    background-color: #a6e3a1;
    color: #11111b;
    border: none;
}
QPushButton#PrimaryBtn:hover {
    background-color: #94e2d5;
}
QPushButton#StopBtn {
    background-color: #f38ba8;
    color: #11111b;
    border: none;
}
QPushButton#StopBtn:hover {
    background-color: #eba0ac;
}
QProgressBar {
    border: 1px solid #45475a;
    border-radius: 8px;
    text-align: center;
    background-color: #11111b;
    color: #cdd6f4;
    font-weight: bold;
    height: 22px;
}
QProgressBar::chunk {
    background-color: #89b4fa;
    border-radius: 7px;
}
QTableWidget {
    background-color: #1e1e2e;
    gridline-color: #45475a;
    border: 1px solid #313244;
    border-radius: 10px;
    selection-background-color: #313244;
    font-size: 13px;
}
QTableWidget::item {
    padding: 6px;
}
QHeaderView::section {
    background-color: #313244;
    color: #89b4fa;
    font-weight: bold;
    border: 1px solid #45475a;
    padding: 8px;
}
QHeaderView::section:hover {
    background-color: #45475a;
}
QTextEdit {
    background-color: #11111b;
    border: 1px solid #313244;
    border-radius: 10px;
    color: #a6adc8;
    font-family: 'Consolas', 'Vazirmatn', monospace;
    font-size: 14px;
}
QLineEdit, QListWidget {
    background-color: #1e1e2e;
    border: 1px solid #45475a;
    border-radius: 6px;
    padding: 6px;
    color: #cdd6f4;
}
QSpinBox {
    background-color: #1e1e2e;
    border: 1px solid #45475a;
    border-radius: 6px;
    padding: 6px;
    padding-left: 28px; /* Give room for up/down buttons on the left in RTL */
    color: #cdd6f4;
}
QLineEdit:focus, QSpinBox:focus {
    border: 1px solid #89b4fa;
}
QGroupBox {
    border: 1px solid #45475a;
    border-radius: 8px;
    margin-top: 12px;
    font-weight: bold;
    color: #89b4fa;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 3px 0 3px;
}
QTabWidget::panel {
    border: 1px solid #313244;
    border-radius: 10px;
    background-color: #1e1e2e;
}
QTabBar::tab {
    background-color: #11111b;
    border: 1px solid #313244;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 10px 20px;
    font-weight: bold;
    color: #a6adc8;
}
QTabBar::tab:selected, QTabBar::tab:hover {
    background-color: #1e1e2e;
    color: #89b4fa;
}
"""

class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle("تنظیمات سیستم پشتیبان‌گیری")
        self.resize(750, 520)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.config = config
        self.jobs = list(config.jobs)
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)

        # Right side: Jobs list
        right_vbox = QVBoxLayout()
        right_vbox.addWidget(QLabel("📋 لیست کارها:"))
        self.jobs_list_widget = QListWidget()
        self.jobs_list_widget.currentRowChanged.connect(self.load_job_details)
        right_vbox.addWidget(self.jobs_list_widget)

        list_btns_hbox = QHBoxLayout()
        self.add_job_btn = QPushButton("➕ کار جدید")
        self.add_job_btn.clicked.connect(self.add_new_job)
        self.del_job_btn = QPushButton("❌ حذف کار")
        self.del_job_btn.clicked.connect(self.delete_job)
        list_btns_hbox.addWidget(self.add_job_btn)
        list_btns_hbox.addWidget(self.del_job_btn)
        right_vbox.addLayout(list_btns_hbox)

        main_layout.addLayout(right_vbox, stretch=1)

        # Left side: Job details & General settings
        left_vbox = QVBoxLayout()

        # Job Details Group
        self.job_group = QGroupBox("تنظیمات کار انتخاب شده")
        form_layout = QFormLayout(self.job_group)

        self.name_input = QLineEdit()
        self.source_input = QLineEdit()
        self.dest_input = QLineEdit()
        self.username_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.warn_spin = QSpinBox()
        self.warn_spin.setRange(1, 168)
        self.warn_spin.setValue(24)
        self.warn_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.enabled_chk = QCheckBox("کار فعال باشد")
        self.cleanup_src_chk = QCheckBox("پاکسازی فایل‌های قدیمی از مبدا")

        form_layout.addRow("نام کار:", self.name_input)
        form_layout.addRow("مسیر منبع (سورس):", self.source_input)
        form_layout.addRow("مسیر مقصد:", self.dest_input)
        form_layout.addRow("نام کاربری شبکه:", self.username_input)
        form_layout.addRow("رمز عبور شبکه:", self.password_input)
        form_layout.addRow("آستانه هشدار (ساعت):", self.warn_spin)
        form_layout.addRow("", self.enabled_chk)
        form_layout.addRow("", self.cleanup_src_chk)

        # Save active field edits back to memory on any change
        self.name_input.textChanged.connect(self.save_current_job_fields)
        self.source_input.textChanged.connect(self.save_current_job_fields)
        self.dest_input.textChanged.connect(self.save_current_job_fields)
        self.username_input.textChanged.connect(self.save_current_job_fields)
        self.password_input.textChanged.connect(self.save_current_job_fields)
        self.warn_spin.valueChanged.connect(self.save_current_job_fields)
        self.enabled_chk.stateChanged.connect(self.save_current_job_fields)
        self.cleanup_src_chk.stateChanged.connect(self.save_current_job_fields)

        left_vbox.addWidget(self.job_group)

        # General / Retention settings group
        general_group = QGroupBox("تنظیمات عمومی")
        gen_form = QFormLayout(general_group)
        self.log_dir_input = QLineEdit(self.config.log_directory)
        self.ret_chk = QCheckBox("حذف بکاپ‌های قدیمی از مقصد فعال باشد")
        self.ret_chk.setChecked(self.config.retention.enabled)
        self.ret_days_spin = QSpinBox()
        self.ret_days_spin.setRange(1, 365)
        self.ret_days_spin.setValue(self.config.retention.delete_files_older_than_days)
        self.ret_days_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.src_clean_chk = QCheckBox("پاکسازی فایل‌های قدیمی از مبدا فعال باشد")
        self.src_clean_chk.setChecked(self.config.retention.source_cleanup_enabled)
        self.src_clean_days_spin = QSpinBox()
        self.src_clean_days_spin.setRange(1, 365)
        self.src_clean_days_spin.setValue(self.config.retention.source_delete_files_older_than_days)
        self.src_clean_days_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)

        gen_form.addRow("پوشه ذخیره لاگ:", self.log_dir_input)
        gen_form.addRow(self.ret_chk)
        gen_form.addRow("مدت نگهداری در مقصد (روز):", self.ret_days_spin)
        gen_form.addRow(self.src_clean_chk)
        gen_form.addRow("مدت نگهداری در مبدا (روز):", self.src_clean_days_spin)
        left_vbox.addWidget(general_group)

        # Save/Cancel buttons
        save_hbox = QHBoxLayout()
        self.save_all_btn = QPushButton("💾 ذخیره نهایی تنظیمات")
        self.save_all_btn.setObjectName("PrimaryBtn")
        self.save_all_btn.clicked.connect(self.save_all_settings)
        self.cancel_btn = QPushButton("انصراف")
        self.cancel_btn.clicked.connect(self.reject)

        save_hbox.addStretch()
        save_hbox.addWidget(self.save_all_btn)
        save_hbox.addWidget(self.cancel_btn)
        left_vbox.addLayout(save_hbox)

        self.shortcut_mgr = AltShortcutManager(self)
        self.shortcut_mgr.register(self.add_job_btn, "N")
        self.shortcut_mgr.register(self.del_job_btn, "D")
        self.shortcut_mgr.register(self.save_all_btn, "S")
        self.shortcut_mgr.register(self.cancel_btn, "C")
        self.shortcut_mgr.register(self.jobs_list_widget, "L")

        main_layout.addLayout(left_vbox, stretch=2)

        self.refresh_list()
        if self.jobs:
            self.jobs_list_widget.setCurrentRow(0)

    def refresh_list(self):
        self.jobs_list_widget.clear()
        for j in self.jobs:
            self.jobs_list_widget.addItem(j.name)

    def load_job_details(self, row: int):
        if row < 0 or row >= len(self.jobs):
            self.job_group.setEnabled(False)
            return

        self.job_group.setEnabled(True)
        job = self.jobs[row]

        # Temporarily block signals to prevent self-triggering updates
        self.name_input.blockSignals(True)
        self.source_input.blockSignals(True)
        self.dest_input.blockSignals(True)
        self.username_input.blockSignals(True)
        self.password_input.blockSignals(True)
        self.warn_spin.blockSignals(True)
        self.enabled_chk.blockSignals(True)
        self.cleanup_src_chk.blockSignals(True)

        self.name_input.setText(job.name)
        self.source_input.setText(job.source)
        self.dest_input.setText(job.destination)
        self.username_input.setText(job.username)
        self.password_input.setText(job.password)
        self.warn_spin.setValue(job.warn_older_than_hours)
        self.enabled_chk.setChecked(job.enabled)
        self.cleanup_src_chk.setChecked(job.cleanup_source)

        self.name_input.blockSignals(False)
        self.source_input.blockSignals(False)
        self.dest_input.blockSignals(False)
        self.username_input.blockSignals(False)
        self.password_input.blockSignals(False)
        self.warn_spin.blockSignals(False)
        self.enabled_chk.blockSignals(False)
        self.cleanup_src_chk.blockSignals(False)

    def save_current_job_fields(self):
        row = self.jobs_list_widget.currentRow()
        if row < 0 or row >= len(self.jobs):
            return
        job = self.jobs[row]
        job.name = self.name_input.text()
        job.source = self.source_input.text()
        job.destination = self.dest_input.text()
        job.username = self.username_input.text()
        job.password = self.password_input.text()
        job.warn_older_than_hours = self.warn_spin.value()
        job.enabled = self.enabled_chk.isChecked()
        job.cleanup_source = self.cleanup_src_chk.isChecked()

        self.jobs_list_widget.item(row).setText(job.name)

    def add_new_job(self):
        new_id = f"job_{int(datetime.now().timestamp())}"
        new_job = BackupJob(
            id=new_id,
            name="کار جدید",
            enabled=True,
            source="",
            destination="",
            username="",
            password=""
        )
        self.jobs.append(new_job)
        self.refresh_list()
        self.jobs_list_widget.setCurrentRow(len(self.jobs) - 1)
        self.name_input.setFocus()

    def delete_job(self):
        row = self.jobs_list_widget.currentRow()
        if row < 0 or row >= len(self.jobs):
            return
        del self.jobs[row]
        self.refresh_list()
        if self.jobs:
            self.jobs_list_widget.setCurrentRow(max(0, row - 1))

    def save_all_settings(self):
        self.config.log_directory = self.log_dir_input.text()
        self.config.retention = RetentionConfig(
            enabled=self.ret_chk.isChecked(),
            delete_files_older_than_days=self.ret_days_spin.value(),
            source_cleanup_enabled=self.src_clean_chk.isChecked(),
            source_delete_files_older_than_days=self.src_clean_days_spin.value()
        )
        self.config.jobs = self.jobs

        try:
            save_config(self.config)
            QMessageBox.information(self, "موفق", "تنظیمات با موفقیت ذخیره گردید.")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "خطا", f"خطا در ذخیره‌سازی تنظیمات:\n{e}")


class BackupWorkerThread(QThread):
    progress_signal = pyqtSignal(ProgressUpdate)
    job_finished_signal = pyqtSignal(JobResult)
    log_signal = pyqtSignal(str)
    all_finished_signal = pyqtSignal(list)

    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        results: List[JobResult] = []
        now_str = datetime.now().strftime("%Y-%m-%d_%H%M")
        log_dir = Path(self.config.log_directory)
        try:
            os.makedirs(log_dir, exist_ok=True)
        except Exception:
            log_dir = Path("./logs")
            os.makedirs(log_dir, exist_ok=True)

        log_file = log_dir / f"backup_log_{now_str}.txt"
        log_lines = [f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] شروع عملیات پشتیبان‌گیری"]

        for job in self.config.jobs:
            if not job.enabled or self._is_cancelled:
                continue

            self.log_signal.emit(f"🔍 شروع بررسی سرور {job.name}...")

            def on_progress(p: ProgressUpdate):
                self.progress_signal.emit(p)

            def is_cancel():
                return self._is_cancelled

            try:
                res = run_backup_job_with_progress(job, log_dir, on_progress, is_cancel)
            except Exception as e:
                res = JobResult(
                    job=job,
                    success=False,
                    source_available=True,
                    exit_code=-99,
                    files_before=0,
                    files_after=0,
                    new_files_count=0,
                    error_message=f"خطای سیستمی: {str(e)}"
                )
            results.append(res)
            self.job_finished_signal.emit(res)

            status_str = "موفق" if res.success else "خطا"
            msg = f"پایان سرور {job.name}: وضعیت={status_str}، جدید={res.new_files_count}، مجموع={res.files_after}"
            if not res.success and res.error_message:
                msg += f" (دلیل: {res.error_message})"
            self.log_signal.emit(f"  • {msg}")
            log_lines.append(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")

            if res.warning_stale:
                warn_msg = f"  !! هشدار: آخرین بکاپ سرور {job.name} مربوط به {res.stale_hours} ساعت پیش است !!"
                self.log_signal.emit(warn_msg)
                log_lines.append(warn_msg)

        # Retention (destination)
        if self.config.retention.enabled and not self._is_cancelled:
            self.log_signal.emit("🧹 اجرای فرآیند پاکسازی فایل‌های قدیمی مقصد...")
            for job in self.config.jobs:
                if job.enabled:
                    clean_res = run_retention_policy(job.destination, self.config.retention.delete_files_older_than_days)
                    if clean_res.files_removed > 0:
                        ret_msg = f"  • {job.name}: تعداد {clean_res.files_removed} فایل قدیمی از مقصد حذف شد."
                        self.log_signal.emit(ret_msg)
                        log_lines.append(ret_msg)

        # Source cleanup (only for jobs that succeeded in this run, and only files verified in destination)
        if self.config.retention.source_cleanup_enabled and not self._is_cancelled:
            self.log_signal.emit("🧹 اجرای فرآیند پاکسازی فایل‌های قدیمی مبدا...")
            succeeded_ids = {r.job.id for r in results if r.success}
            for job in self.config.jobs:
                if job.enabled and job.cleanup_source and job.id in succeeded_ids:
                    clean_res = run_source_cleanup(
                        job.source,
                        job.destination,
                        self.config.retention.source_delete_files_older_than_days
                    )
                    if clean_res.files_removed > 0:
                        freed_mb = clean_res.bytes_freed / (1024 * 1024)
                        ret_msg = f"  • {job.name}: تعداد {clean_res.files_removed} فایل قدیمی ({freed_mb:.1f} MB) از مبدا حذف شد."
                        self.log_signal.emit(ret_msg)
                        log_lines.append(ret_msg)
                    if clean_res.errors:
                        err_msg = f"  ! خطای پاکسازی مبدا ({job.name}): {len(clean_res.errors)} خطا (نمونه: {clean_res.errors[0]})"
                        self.log_signal.emit(err_msg)
                        log_lines.append(err_msg)

        # Save log
        try:
            with open(log_file, "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines) + "\n")
        except Exception:
            pass

        self.all_finished_signal.emit(results)


class DvdCopyWorkerThread(QThread):
    progress_signal = pyqtSignal(CopyProgress)
    finished_signal = pyqtSignal(bool, int, int, str)

    def __init__(self, source_dir: str, folder_name: str, start_dt: datetime, parent=None):
        super().__init__(parent)
        self.source_dir = source_dir
        self.folder_name = folder_name
        self.start_dt = start_dt
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        def on_progress(p: CopyProgress):
            self.progress_signal.emit(p)
        def is_cancel():
            return self._is_cancelled

        success, files, bytes_copied, err = copy_weekly_backups(
            source_dir=self.source_dir,
            dest_dir_name=self.folder_name,
            start_dt=self.start_dt,
            progress_callback=on_progress,
            cancel_requested=is_cancel
        )
        self.finished_signal.emit(success, files, bytes_copied, err)


class DvdBurnWorkerThread(QThread):
    progress_signal = pyqtSignal(float, str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, target_dir: str, drive_path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.target_dir = target_dir
        self.drive_path = drive_path
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        def on_progress(pct: float, msg: str):
            self.progress_signal.emit(pct, msg)

        def is_cancel():
            return self._is_cancelled

        success, msg = burn_directory_to_dvd(
            source_dir=self.target_dir,
            drive_path=self.drive_path,
            progress_callback=on_progress,
            cancel_check=is_cancel
        )
        self.finished_signal.emit(success, msg)


class DvdBurnSelectDialog(QDialog):
    def __init__(self, week_key: str, parent=None):
        super().__init__(parent)
        self.week_key = week_key
        self.desktop_week_path = get_desktop_dir() / week_key
        self.selected_path: Optional[Path] = None
        self.selected_drive: Optional[str] = None

        self.setWindowTitle(f"رایت روی DVD - هفته {week_key}")
        self.resize(460, 320)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.init_ui()

    def _get_size_str(self, p: Path) -> str:
        if not p.exists():
            return "یافت نشد"
        total_size = 0
        try:
            for root, _, files in os.walk(p):
                for f in files:
                    total_size += (Path(root) / f).stat().st_size
            mb = total_size / (1024 * 1024)
            if mb > 1024:
                return f"{round(mb / 1024, 2)} گیگابایت"
            return f"{round(mb, 1)} مگابایت"
        except Exception:
            return "نامشخص"

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        info_lbl = QLabel(f"پوشه انتخاب شده: <b>{self.week_key}</b>")
        layout.addWidget(info_lbl)

        # Drive selector
        drive_box = QGroupBox("انتخاب درایو نوری (DVD Drive)")
        drive_layout = QVBoxLayout(drive_box)
        self.drive_combo = QComboBox()
        drives = find_optical_drives()
        if drives:
            for d in drives:
                self.drive_combo.addItem(f"{d.name} ({d.path})", d.path)
        else:
            self.drive_combo.addItem("درایو نوری یافت نشد (/dev/sr0)", "/dev/sr0")
        drive_layout.addWidget(self.drive_combo)
        layout.addWidget(drive_box)

        # Target selection
        opt_box = QGroupBox("انتخاب بخش برای رایت بر روی دیسک")
        opt_layout = QVBoxLayout(opt_box)

        acc_path = self.desktop_week_path / "acc"
        pw_path = self.desktop_week_path / "pw"

        acc_size = self._get_size_str(acc_path)
        pw_size = self._get_size_str(pw_path)
        full_size = self._get_size_str(self.desktop_week_path)

        self.rb_acc = QRadioButton(f"پوشه acc (حجم: {acc_size}) - مناسب برای DVD اول")
        self.rb_pw = QRadioButton(f"پوشه pw (حجم: {pw_size}) - مناسب برای DVD دوم")
        self.rb_full = QRadioButton(f"کل هفته (حجم کل: {full_size}) - مناسب برای DVD دولایه یا زیر ۴.۳GB")

        self.rb_group = QButtonGroup(self)
        self.rb_group.addButton(self.rb_acc)
        self.rb_group.addButton(self.rb_pw)
        self.rb_group.addButton(self.rb_full)

        if acc_path.exists():
            self.rb_acc.setChecked(True)
        elif self.desktop_week_path.exists():
            self.rb_full.setChecked(True)

        opt_layout.addWidget(self.rb_acc)
        opt_layout.addWidget(self.rb_pw)
        opt_layout.addWidget(self.rb_full)
        layout.addWidget(opt_box)

        btn_layout = QHBoxLayout()
        self.burn_btn = QPushButton("🔥 شروع رایت دیسک")
        self.burn_btn.setObjectName("ActionBtn")
        self.burn_btn.setStyleSheet("font-weight: bold; padding: 8px 16px;")
        self.burn_btn.clicked.connect(self.on_accept)

        cancel_btn = QPushButton("انصراف")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(self.burn_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self.shortcut_mgr = AltShortcutManager(self)
        self.shortcut_mgr.register(self.burn_btn, "B")
        self.shortcut_mgr.register(cancel_btn, "C")

    def on_accept(self):
        acc_path = self.desktop_week_path / "acc"
        pw_path = self.desktop_week_path / "pw"

        if self.rb_acc.isChecked():
            if not acc_path.exists():
                QMessageBox.warning(self, "خطا", f"پوشه {acc_path} یافت نشد! ابتدا پوشه هفته را آماده‌سازی کنید.")
                return
            self.selected_path = acc_path
        elif self.rb_pw.isChecked():
            if not pw_path.exists():
                QMessageBox.warning(self, "خطا", f"پوشه {pw_path} یافت نشد! ابتدا پوشه هفته را آماده‌سازی کنید.")
                return
            self.selected_path = pw_path
        else:
            if not self.desktop_week_path.exists():
                QMessageBox.warning(self, "خطا", f"پوشه {self.desktop_week_path} یافت نشد! ابتدا پوشه هفته را آماده‌سازی کنید.")
                return
            self.selected_path = self.desktop_week_path

        self.selected_drive = self.drive_combo.currentData()
        self.accept()


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("درباره برنامه")
        self.resize(420, 280)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # App logo
        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_path = get_asset_path("app_icon.png")
        if os.path.exists(icon_path):
            logo_label.setPixmap(QIcon(icon_path).pixmap(QSize(64, 64)))
        layout.addWidget(logo_label)

        # App Name & version
        app_title = QLabel("KavehGlass Industries Backup App")
        app_title.setStyleSheet("font-size: 16px; font-weight: bold; color: #89b4fa;")
        app_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(app_title)

        version_lbl = QLabel("نسخه ۲.۶ (نگارش گرافیکی پایتون)")
        version_lbl.setStyleSheet("color: #a6adc8;")
        version_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version_lbl)

        desc_lbl = QLabel("این برنامه به کوشش تیم آی تی اروم شیشه ساچی در جهت تسریع عملیات بک آپ، حفظ نهایت دقت و جلوگیری از خطاهای انسانی طراحی شده است.")
        desc_lbl.setWordWrap(True)
        desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_lbl.setStyleSheet("color: #cdd6f4; font-size: 12px;")
        layout.addWidget(desc_lbl)

        line = QFrame()
        line.setMinimumHeight(1)
        line.setMaximumHeight(1)
        line.setStyleSheet("background-color: #313244;")
        layout.addWidget(line)

        close_btn = QPushButton("بستن")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

        self.shortcut_mgr = AltShortcutManager(self)
        self.shortcut_mgr.register(close_btn, "C")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("سیستم مدیریت و پشتیبان‌گیری دیتابیس")
        self.resize(1050, 750)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        icon_path = get_asset_path("app_icon.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        self.worker: Optional[BackupWorkerThread] = None
        self.dvd_worker: Optional[DvdCopyWorkerThread] = None
        self.dvd_burn_worker: Optional[DvdBurnWorkerThread] = None

        try:
            self.config = load_config()
        except Exception as e:
            QMessageBox.critical(self, "خطا در تنظیمات", f"خطا در بارگذاری config.yaml:\n{e}")
            sys.exit(1)

        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        # Tab Widget
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)

        # Build Tabs
        self.setup_backup_tab()
        self.setup_dvd_tab()

        # Footer copyright label
        footer_lbl = QLabel("© ۱۴۰۵ تمامی حقوق محفوظ است. توسعه‌یافته جهت مدیریت پشتیبان‌گیری سرورها")
        footer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_lbl.setStyleSheet("color: #585b70; font-size: 11px; margin-top: 4px;")
        main_layout.addWidget(footer_lbl)

    def setup_backup_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Header Card
        header_card = QFrame()
        header_card.setProperty("class", "Card")
        header_layout = QHBoxLayout(header_card)

        title_vbox = QVBoxLayout()
        title_label = QLabel("🚀 سیستم پشتیبان‌گیری سرورها")
        title_label.setProperty("class", "Title")
        subtitle_label = QLabel(f"تاریخ لود تنظیمات: {datetime.now().strftime('%Y/%m/%d %H:%M')}")
        subtitle_label.setProperty("class", "Subtitle")
        title_vbox.addWidget(title_label)
        title_vbox.addWidget(subtitle_label)

        header_layout.addLayout(title_vbox)
        header_layout.addStretch()

        # Unified Action Button (Start / Stop)
        self.action_btn = QPushButton("▶ شروع پشتیبان‌گیری")
        self.action_btn.setObjectName("PrimaryBtn")
        self.action_btn.setMinimumHeight(42)
        self.action_btn.clicked.connect(self.toggle_backup_action)

        self.config_btn = QPushButton("⚙️ مدیریت تنظیمات و کارها")
        self.config_btn.setMinimumHeight(42)
        self.config_btn.clicked.connect(self.open_settings_dialog)

        self.about_btn = QPushButton("ℹ️ درباره ما")
        self.about_btn.setMinimumHeight(42)
        self.about_btn.clicked.connect(self.open_about_dialog)

        header_layout.addWidget(self.action_btn)
        header_layout.addWidget(self.config_btn)
        header_layout.addWidget(self.about_btn)

        self.shortcut_mgr = AltShortcutManager(self)
        self.shortcut_mgr.register(self.action_btn, "S")
        self.shortcut_mgr.register(self.config_btn, "C")
        self.shortcut_mgr.register(self.about_btn, "A")
        self.shortcut_mgr.register(self.tab_widget.tabBar(), "1", lambda: self.tab_widget.setCurrentIndex(0))
        self.shortcut_mgr.register(self.tab_widget.tabBar(), "2", lambda: self.tab_widget.setCurrentIndex(1))

        QShortcut(QKeySequence("F1"), self, self.open_about_dialog)
        QShortcut(QKeySequence("Ctrl+1"), self, lambda: self.tab_widget.setCurrentIndex(0))
        QShortcut(QKeySequence("Ctrl+2"), self, lambda: self.tab_widget.setCurrentIndex(1))

        layout.addWidget(header_card)

        # Live Progress Card
        progress_card = QFrame()
        progress_card.setProperty("class", "Card")
        prog_vbox = QVBoxLayout(progress_card)

        self.status_info_label = QLabel("آماده به کار")
        self.status_info_label.setStyleSheet("font-weight: bold; color: #74c7ec; font-size: 14px;")

        # Speed and metrics labels
        metrics_hbox = QHBoxLayout()
        self.speed_label = QLabel("⚡ سرعت: 0.0 MB/s")
        self.copied_bytes_label = QLabel("📦 حجم کپی شده: 0 MB / 0 MB")
        self.eta_label = QLabel("⏱️ زمان باقیمانده: --")

        metrics_hbox.addWidget(self.speed_label)
        metrics_hbox.addWidget(self.copied_bytes_label)
        metrics_hbox.addWidget(self.eta_label)
        metrics_hbox.addStretch()

        prog_vbox.addWidget(self.status_info_label)
        prog_vbox.addLayout(metrics_hbox)

        self.job_progress_bar = QProgressBar()
        self.job_progress_bar.setFormat("پیشرفت کپی: %p%")
        prog_vbox.addWidget(self.job_progress_bar)

        layout.addWidget(progress_card)

        # Status Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "نام سرور", "وضعیت", "فایل جدید", "کل فایل‌ها", "آخرین بکاپ", "توضیحات / مسیر شبکه"
        ])
        h_header = self.table.horizontalHeader()
        h_header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h_header.setStretchLastSection(True)
        h_header.setHighlightSections(True)

        self.table.setColumnWidth(0, 220)
        self.table.setColumnWidth(1, 130)
        self.table.setColumnWidth(2, 90)
        self.table.setColumnWidth(3, 90)
        self.table.setColumnWidth(4, 120)

        self.table.setShowGrid(True)
        self.table.setAlternatingRowColors(True)

        self.populate_initial_table()

        # Live Log View inside a vertical splitter so it can be resized
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.table)

        log_container = QWidget()
        log_layout = QVBoxLayout(log_container)
        log_layout.setContentsMargins(0, 4, 0, 0)
        log_layout.setSpacing(4)

        log_label = QLabel("📋 لاگ زنده سیستم:")
        log_label.setStyleSheet("font-weight: bold; color: #a6adc8;")
        log_layout.addWidget(log_label)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(60)
        log_layout.addWidget(self.log_text)

        splitter.addWidget(log_container)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([360, 150])
        layout.addWidget(splitter)

        self.tab_widget.addTab(tab, "⚙️ پشتیبان‌گیری سرورها")

    def _trigger_dvd_row_button(self, btn_index: int):
        row = self.dvd_table.currentRow()
        if row < 0 and self.dvd_table.rowCount() > 0:
            row = 0
        if row < 0:
            return
        cell_widget = self.dvd_table.cellWidget(row, 4)
        if cell_widget is None:
            return
        buttons = cell_widget.findChildren(QPushButton)
        if 0 <= btn_index < len(buttons) and buttons[btn_index].isEnabled():
            buttons[btn_index].click()

    def setup_dvd_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Header Info Card
        header_card = QFrame()
        header_card.setProperty("class", "Card")
        header_layout = QHBoxLayout(header_card)
        
        info_vbox = QVBoxLayout()
        title = QLabel("💿 بایگانی هفتگی و رایت DVD")
        title.setProperty("class", "Title")
        desc = QLabel("عملیات رایت شنبه‌ها انجام می‌شود. فایل‌های کپی شده از شنبه تا پنج‌شنبه هفته قبل روی دسکتاپ آماده رایت می‌گردند.")
        desc.setProperty("class", "Subtitle")
        info_vbox.addWidget(title)
        info_vbox.addWidget(desc)
        header_layout.addLayout(info_vbox)
        layout.addWidget(header_card)

        # Live Progress panel for DVD Copying
        self.dvd_progress_card = QFrame()
        self.dvd_progress_card.setProperty("class", "Card")
        self.dvd_progress_card.setVisible(False)
        dvd_prog_layout = QVBoxLayout(self.dvd_progress_card)

        self.dvd_status_label = QLabel("آماده کپی...")
        self.dvd_status_label.setStyleSheet("font-weight: bold; color: #f9e2af;")
        self.dvd_progress_bar = QProgressBar()
        self.dvd_progress_bar.setFormat("پیشرفت کپی فایل‌ها: %p%")
        
        self.dvd_cancel_btn = QPushButton("انصراف از کپی")
        self.dvd_cancel_btn.setObjectName("StopBtn")
        self.dvd_cancel_btn.clicked.connect(self.cancel_dvd_copy)

        dvd_hbox = QHBoxLayout()
        dvd_hbox.addWidget(self.dvd_status_label)
        dvd_hbox.addStretch()
        dvd_hbox.addWidget(self.dvd_cancel_btn)

        dvd_prog_layout.addLayout(dvd_hbox)
        dvd_prog_layout.addWidget(self.dvd_progress_bar)
        layout.addWidget(self.dvd_progress_card)

        # Table for DVD weeks
        self.dvd_table = QTableWidget()
        self.dvd_table.setColumnCount(5)
        self.dvd_table.setHorizontalHeaderLabels([
            "رایت شده", "ارسال شده", "شروع هفته (شنبه)", "پایان هفته (جمعه)", "عملیات"
        ])
        
        dh = self.dvd_table.horizontalHeader()
        dh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        dh.setStretchLastSection(True)

        self.dvd_table.setColumnWidth(0, 80)
        self.dvd_table.setColumnWidth(1, 80)
        self.dvd_table.setColumnWidth(2, 230)

        self.shortcut_mgr.register(self.dvd_cancel_btn, "X")
        self.shortcut_mgr.register(self.dvd_table, "T")
        self.shortcut_mgr.register(self.dvd_table, "P", lambda: self._trigger_dvd_row_button(0))
        self.shortcut_mgr.register(self.dvd_table, "B", lambda: self._trigger_dvd_row_button(1))
        self.dvd_table.setColumnWidth(3, 230)
        self.dvd_table.setColumnWidth(4, 220)

        self.dvd_table.setShowGrid(True)
        self.dvd_table.setAlternatingRowColors(True)

        # Populate table
        self.refresh_dvd_table()
        
        # Connect itemChanged to save checkmark status changes
        self.dvd_table.itemChanged.connect(self.on_dvd_table_item_changed)

        layout.addWidget(self.dvd_table)
        self.tab_widget.addTab(tab, "💿 آرشیو و رایت DVD")

    def refresh_dvd_table(self):
        # Temporarily block itemChanged signals to prevent loop during population
        self.dvd_table.blockSignals(True)
        
        self.dvd_weeks = generate_weekly_periods()
        self.dvd_table.setRowCount(len(self.dvd_weeks))

        for row, week in enumerate(self.dvd_weeks):
            self.dvd_table.setRowHeight(row, 44)

            # Checkbox: Written
            write_item = QTableWidgetItem()
            write_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            write_item.setCheckState(Qt.CheckState.Checked if week.written else Qt.CheckState.Unchecked)
            write_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.dvd_table.setItem(row, 0, write_item)

            # Checkbox: Sent
            send_item = QTableWidgetItem()
            send_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            send_item.setCheckState(Qt.CheckState.Checked if week.sent else Qt.CheckState.Unchecked)
            send_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.dvd_table.setItem(row, 1, send_item)

            # Week details
            self.dvd_table.setItem(row, 2, QTableWidgetItem(week.from_jalali))
            self.dvd_table.setItem(row, 3, QTableWidgetItem(week.to_jalali))

            # Action buttons layout
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(4, 4, 4, 4)
            action_layout.setSpacing(6)

            copy_btn = QPushButton("📂 آماده‌سازی")
            copy_btn.setStyleSheet("""
                QPushButton {
                    background-color: #313244;
                    color: #cdd6f4;
                    border: 1px solid #45475a;
                    border-radius: 6px;
                    padding: 4px 8px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #45475a;
                }
            """)
            copy_btn.setMinimumHeight(30)
            copy_btn.setToolTip("کپی و آماده‌سازی فایل‌های این هفته روی دسکتاپ")
            copy_btn.clicked.connect(lambda checked, w=week: self.start_dvd_copy(w))

            burn_btn = QPushButton("💿 رایت DVD")
            burn_btn.setStyleSheet("""
                QPushButton {
                    background-color: #a6e3a1;
                    color: #11111b;
                    border: none;
                    border-radius: 6px;
                    padding: 4px 8px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #94e2d5;
                }
            """)
            burn_btn.setMinimumHeight(30)
            burn_btn.setToolTip("رایت مستقیم روی دیسک DVD")
            burn_btn.clicked.connect(lambda checked, w=week: self.prompt_dvd_burn(w))

            action_layout.addWidget(copy_btn)
            action_layout.addWidget(burn_btn)
            self.dvd_table.setCellWidget(row, 4, action_widget)

        self.dvd_table.blockSignals(False)

    def on_dvd_table_item_changed(self, item: QTableWidgetItem):
        row = item.row()
        col = item.column()
        if row < 0 or row >= len(self.dvd_weeks):
            return
            
        week = self.dvd_weeks[row]
        checked = (item.checkState() == Qt.CheckState.Checked)

        if col == 0:
            week.written = checked
        elif col == 1:
            week.sent = checked

        # Save back to dvd_tracker.yaml
        tracker_data = {}
        for w in self.dvd_weeks:
            tracker_data[w.key] = {
                "written": w.written,
                "sent": w.sent
            }
        save_dvd_tracker(tracker_data)

    def start_dvd_copy(self, week: DvdWeek):
        if (self.dvd_worker and self.dvd_worker.isRunning()) or (self.dvd_burn_worker and self.dvd_burn_worker.isRunning()):
            QMessageBox.warning(self, "خطا", "یک عملیات کپی یا رایت دیگر در حال اجراست.")
            return

        self.dvd_progress_card.setVisible(True)
        self.dvd_progress_bar.setValue(0)
        self.dvd_progress_bar.setFormat("پیشرفت کپی فایل‌ها: %p%")
        self.dvd_cancel_btn.setText("انصراف از کپی")
        self.dvd_status_label.setText(f"در حال آماده‌سازی فایل‌های هفته: {week.key}")
        self.tab_widget.setEnabled(False)

        # Source is config.log_directory (Y:\\DatabaseBackup\\Database)
        self.dvd_worker = DvdCopyWorkerThread(
            source_dir=self.config.log_directory,
            folder_name=week.key,
            start_dt=week.start_date
        )
        self.dvd_worker.progress_signal.connect(self.on_dvd_copy_progress)
        self.dvd_worker.finished_signal.connect(self.on_dvd_copy_finished)
        self.dvd_worker.start()

    def cancel_dvd_copy(self):
        if self.dvd_worker and self.dvd_worker.isRunning():
            self.dvd_worker.cancel()
            self.dvd_status_label.setText("در حال متوقف کردن عملیات کپی...")
        elif self.dvd_burn_worker and self.dvd_burn_worker.isRunning():
            self.dvd_burn_worker.cancel()
            self.dvd_status_label.setText("در حال متوقف کردن عملیات رایت DVD...")

    def on_dvd_copy_progress(self, p: CopyProgress):
        self.dvd_status_label.setText(f"در حال کپی فایل: {p.current_file} ({p.copied_files}/{p.total_files})")
        self.dvd_progress_bar.setValue(int(p.percentage))

    def on_dvd_copy_finished(self, success: bool, files: int, bytes_copied: int, err: str):
        self.tab_widget.setEnabled(True)
        self.dvd_progress_card.setVisible(False)
        
        if success:
            mb = round(bytes_copied / (1024 * 1024), 1)
            QMessageBox.information(
                self, "موفقیت", 
                f"فایل‌های این هفته با موفقیت کپی شدند!\nتعداد کل فایل‌ها: {files} عدد\nحجم کل: {mb} مگابایت\nمسیر ذخیره‌سازی: روی دسکتاپ"
            )
        else:
            QMessageBox.critical(self, "خطا", f"عملیات کپی آرشیو با خطا مواجه شد:\n{err}")

    def prompt_dvd_burn(self, week: DvdWeek):
        if (self.dvd_worker and self.dvd_worker.isRunning()) or (self.dvd_burn_worker and self.dvd_burn_worker.isRunning()):
            QMessageBox.warning(self, "خطا", "یک عملیات کپی یا رایت دیگر در حال اجراست.")
            return

        week_desktop_dir = get_desktop_dir() / week.key
        if not week_desktop_dir.exists():
            res = QMessageBox.question(
                self, "پوشه یافت نشد",
                f"پوشه این هفته ({week.key}) هنوز روی دسکتاپ ایجاد نشده است.\nآیا مایلید ابتدا عملیات کپی و آماده‌سازی انجام شود؟",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            if res == QMessageBox.StandardButton.Yes:
                self.start_dvd_copy(week)
            return

        # Check burning tools
        ok, tool_msg = is_burning_tool_available()
        if not ok:
            QMessageBox.critical(self, "ابزار رایت یافت نشد", tool_msg)
            return

        dlg = DvdBurnSelectDialog(week.key, self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_path:
            self.start_dvd_burn(week, str(dlg.selected_path), dlg.selected_drive)

    def start_dvd_burn(self, week: DvdWeek, target_path: str, drive_path: Optional[str]):
        folder_name = Path(target_path).name
        self.dvd_progress_card.setVisible(True)
        self.dvd_progress_bar.setValue(0)
        self.dvd_progress_bar.setFormat("پیشرفت رایت دیسک: %p%")
        self.dvd_cancel_btn.setText("انصراف از رایت")
        self.dvd_status_label.setText(f"در حال آماده‌سازی و شروع رایت: {folder_name}")
        self.tab_widget.setEnabled(False)

        self.current_burning_week = week
        self.dvd_burn_worker = DvdBurnWorkerThread(
            target_dir=target_path,
            drive_path=drive_path
        )
        self.dvd_burn_worker.progress_signal.connect(self.on_dvd_burn_progress)
        self.dvd_burn_worker.finished_signal.connect(self.on_dvd_burn_finished)
        self.dvd_burn_worker.start()

    def on_dvd_burn_progress(self, pct: float, status_msg: str):
        self.dvd_progress_bar.setValue(int(pct))
        self.dvd_status_label.setText(f"در حال رایت دیسک ({pct:.1f}%): {status_msg}")

    def on_dvd_burn_finished(self, success: bool, msg: str):
        self.tab_widget.setEnabled(True)
        self.dvd_progress_card.setVisible(False)

        if success:
            if hasattr(self, "current_burning_week") and self.current_burning_week:
                self.current_burning_week.written = True
                # Update row checkmark in table
                for row, w in enumerate(self.dvd_weeks):
                    if w.key == self.current_burning_week.key:
                        item = self.dvd_table.item(row, 0)
                        if item:
                            item.setCheckState(Qt.CheckState.Checked)
                        break
                # Save status to yaml
                tracker_data = {}
                for w in self.dvd_weeks:
                    tracker_data[w.key] = {"written": w.written, "sent": w.sent}
                save_dvd_tracker(tracker_data)

            QMessageBox.information(
                self, "رایت موفق",
                f"{msg}\n\nوضعیت این هفته به حالت «رایت شده» به‌روزرسانی شد."
            )
        else:
            QMessageBox.critical(self, "خطا در رایت دیسک", f"عملیات رایت ناموفق بود:\n{msg}")

    def populate_initial_table(self):
        self.table.setRowCount(len(self.config.jobs))
        for idx, job in enumerate(self.config.jobs):
            self.table.setItem(idx, 0, QTableWidgetItem(job.name))
            self.table.setItem(idx, 1, QTableWidgetItem("در انتظار"))
            self.table.setItem(idx, 2, QTableWidgetItem("-"))
            self.table.setItem(idx, 3, QTableWidgetItem("-"))
            self.table.setItem(idx, 4, QTableWidgetItem("-"))
            self.table.setItem(idx, 5, QTableWidgetItem(f"سورس: {job.source}"))

    def toggle_backup_action(self):
        if self.worker and self.worker.isRunning():
            self.stop_backup()
        else:
            self.start_backup()

    def start_backup(self):
        self.action_btn.setText("⏹ توقف فرآیند")
        self.action_btn.setObjectName("StopBtn")
        self.action_btn.setStyleSheet("background-color: #f38ba8; color: #11111b;")
        self.config_btn.setEnabled(False)
        self.log_text.clear()
        self.log("🚀 شروع فرآیند پشتیبان‌گیری...")

        self.worker = BackupWorkerThread(self.config)
        self.worker.progress_signal.connect(self.on_progress_update)
        self.worker.job_finished_signal.connect(self.on_job_finished)
        self.worker.log_signal.connect(self.log)
        self.worker.all_finished_signal.connect(self.on_all_finished)
        self.worker.start()

    def stop_backup(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.log("🛑 انصراف توسط کاربر ارسال شد...")
            self.action_btn.setEnabled(False)

    def on_progress_update(self, p: ProgressUpdate):
        self.status_info_label.setText(f"در حال کپی سرور: {p.job_name} | فایل: {p.current_file}")
        self.job_progress_bar.setValue(int(p.total_progress_pct))

        speed_mb = p.speed_mbps
        copied_mb = round(p.bytes_copied / (1024 * 1024), 1)
        total_mb = round(p.total_bytes_to_copy / (1024 * 1024), 1)

        self.speed_label.setText(f"⚡ سرعت: {speed_mb:.1f} MB/s")
        self.copied_bytes_label.setText(f"📦 حجم: {copied_mb} MB / {total_mb} MB ({p.files_copied}/{p.total_files_to_copy} فایل)")
        self.eta_label.setText(f"⏱️ تخمین زمان باقی‌مانده: {p.eta_seconds:.0f} ثانیه")

    def on_job_finished(self, r: JobResult):
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == r.job.name:
                if not r.source_available:
                    status_item = QTableWidgetItem("عدم دسترسی")
                    status_item.setForeground(QColor("#f38ba8"))
                    msg_item = QTableWidgetItem(f"خطا: {r.error_message}")
                elif not r.success:
                    status_item = QTableWidgetItem("خطا در کپی")
                    status_item.setForeground(QColor("#f38ba8"))
                    err_txt = f": {r.error_message}" if r.error_message else f" (کد: {r.exit_code})"
                    msg_item = QTableWidgetItem(f"خطا{err_txt}")
                elif r.warning_stale:
                    status_item = QTableWidgetItem("هشدار مانیتورینگ")
                    status_item.setForeground(QColor("#f9e2af"))
                    msg_item = QTableWidgetItem(f"!! آخرین بکاپ {r.stale_hours} ساعت پیش انجام شده !!")
                else:
                    status_item = QTableWidgetItem("موفق")
                    status_item.setForeground(QColor("#a6e3a1"))
                    msg_item = QTableWidgetItem("کپی با موفقیت انجام شد")

                self.table.setItem(row, 1, status_item)
                self.table.setItem(row, 2, QTableWidgetItem(str(r.new_files_count)))
                self.table.setItem(row, 3, QTableWidgetItem(str(r.files_after)))
                self.table.setItem(row, 4, QTableWidgetItem(f"{r.stale_hours} ساعت پیش" if r.newest_file else "-"))
                self.table.setItem(row, 5, msg_item)

    def on_all_finished(self, results: List[JobResult]):
        self.action_btn.setEnabled(True)
        self.action_btn.setText("▶ شروع پشتیبان‌گیری")
        self.action_btn.setObjectName("PrimaryBtn")
        self.action_btn.setStyleSheet("background-color: #a6e3a1; color: #11111b;")
        self.config_btn.setEnabled(True)
        self.status_info_label.setText("✅ اتمام فرآیند پشتیبان‌گیری")
        self.job_progress_bar.setValue(100)
        self.log("✅ تمامی مراحل پشتیبان‌گیری اتمام یافت.")

    def log(self, text: str):
        self.log_text.append(text)

    def open_settings_dialog(self):
        diag = SettingsDialog(self.config, self)
        if diag.exec() == QDialog.DialogCode.Accepted:
            self.config = load_config()
            self.table.setRowCount(0)
            self.populate_initial_table()

    def open_about_dialog(self):
        diag = AboutDialog(self)
        diag.exec()


def run_gui():
    app = QApplication(sys.argv)

    font_reg = get_asset_path("Vazirmatn-Regular.ttf")
    font_bold = get_asset_path("Vazirmatn-Bold.ttf")

    if os.path.exists(font_reg):
        QFontDatabase.addApplicationFont(font_reg)
    if os.path.exists(font_bold):
        QFontDatabase.addApplicationFont(font_bold)

    app.setFont(QFont("Vazirmatn", 10))
    app.setStyleSheet(STYLESHEET)

    icon_path = get_asset_path("app_icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
