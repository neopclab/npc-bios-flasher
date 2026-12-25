import ctypes
import os
import subprocess
import sys
import threading
import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QSignalBlocker, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QTabBar, QVBoxLayout, QWidget, QDialog, QFrame, QHeaderView, QTreeWidget, QTreeWidgetItem,
    QSizePolicy,
)

from . import __version__
from .branding import Logo, app_icon
from .catalog import RomDetails, backup_details, rom_details, scan, version_key
from .startup import connect
from .deployment import prepare
from .helptext import HELP
from .theme import ACCENT, AMBER, ERROR, GREEN, SUBTLE, STYLE, icon
from .widgets import FileName, HardwareCard, Picker, Toggle, glyph, text_label
from .diagnostics import discover
from .integrations import stage_update
from .operations import Operations, atomic, backup_paths, flash_history, hardware_lock
from .rom import check, digest, layout_issue, read_rom

# Set by the publisher when producing a signed distribution.
RELEASE_SIGNER = ""
PAGES = [
    ("Прошивка", "Flash", "flash"),
    ("Копии", "Backups", "backup"), ("Библиотека", "Library", "library"),
    ("Настройки", "Settings", "settings"),
    ("О программе", "About", "about"),
]
class Events(QObject):
    finished = Signal(object, object)
    line = Signal(str)


class Window(QMainWindow):
    def __init__(self, root, *, start_hardware=True):
        super().__init__()
        if os.name == "nt" and not QFontDatabase.families():
            fonts = Path(os.environ["SystemRoot"]) / "Fonts"
            for file in ("segoeui.ttf","seguisb.ttf","segoeuib.ttf","consola.ttf"):
                QFontDatabase.addApplicationFont(str(fonts/file))
        self.root = Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.en = True
        self.store = self.root / "hardware"
        self.store.mkdir(exist_ok=True)
        self.catalog = []
        self.search_text = ""
        self.library_matches_only = False
        self.library_choice = None
        self.library_vendor = 0
        self.library_sort = 0
        self.backup_search = ""
        self.backup_choice = None
        self.rom_error = ""
        self.rom_details = RomDetails()
        self.log_path = self.store / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".log")
        self.events = Events()
        self.events.line.connect(self.show_line)
        self.events.finished.connect(self.done)
        self.gpus = []
        self.gpu = None
        self.engine = None
        self.rom = None
        self.rom_name = ""
        self.engines_by_vendor = {}
        self.engine_errors = {}
        self.busy = False
        self.expert = False
        self.extra = ""
        self.manage_protection = False
        self.setWindowTitle("NeoPC GPU BIOS Flasher")
        self.setMinimumSize(760,480)
        screen = self.screen().availableGeometry()
        self.resize(min(1000,screen.width()-32),min(638,screen.height()-50))
        self.setAttribute(Qt.WA_AlwaysShowToolTips,True)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        body = QWidget()
        body.setObjectName("body")
        self.setCentralWidget(body)
        self.setWindowIcon(app_icon())
        shell = QVBoxLayout(body)
        shell.setContentsMargins(0,0,0,0)
        shell.setSpacing(0)

        mast = QWidget()
        mast.setObjectName("mast")
        self.header = header = QHBoxLayout(mast)
        header.setContentsMargins(23,0,18,0)
        header.setSpacing(10)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(QSize(38,38),self.devicePixelRatioF()))
        header.addWidget(mark)
        self.brand_block = QWidget()
        identity = QVBoxLayout(self.brand_block)
        identity.setContentsMargins(0,0,0,0)
        identity.setAlignment(Qt.AlignVCenter)
        identity.setSpacing(0)
        identity.addWidget(text_label("NeoPC","brand"))
        identity.addWidget(text_label("GPU BIOS Flasher","product"))
        header.addWidget(self.brand_block)
        header.addStretch(1)
        self.nav = QTabBar()
        self.nav.setExpanding(False)
        self.nav.setUsesScrollButtons(True)
        self.nav.setDrawBase(False)
        self.nav.setIconSize(QSize(18,18))
        self.nav.setCursor(Qt.PointingHandCursor)
        header.addWidget(self.nav)
        shell.addWidget(mast)

        self.work = work = QVBoxLayout()
        shell.addLayout(work,1)
        self.heading = QWidget()
        self.heading_row = QHBoxLayout(self.heading)
        self.heading_row.setContentsMargins(0,0,0,0)
        self.title = text_label("","title")
        self.heading_row.addWidget(self.title)
        self.folder_button = self.button("",self.show_folder,layout=self.heading_row,
                                         tip="folder",symbol="open",style="tertiary")
        self.heading_row.addStretch(1)
        self.working = text_label("","eyebrow")
        self.heading_row.addWidget(self.working)
        self.device = Picker()
        self.device.currentIndexChanged.connect(self.select_gpu)
        self.heading_row.addWidget(self.device)
        work.addWidget(self.heading)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        work.addWidget(self.scroll,1)

        self.log_expanded = None  # Use the available height until the user toggles the log.
        self.log_group = QWidget()
        self.log_group.setObjectName("group")
        log_box = QVBoxLayout(self.log_group)
        log_box.setContentsMargins(9,5,9,8)
        log_box.setSpacing(4)
        log_bar = QHBoxLayout()
        log_box.addLayout(log_bar)
        self.log_toggle = self.button("",self.toggle_log,layout=log_bar,tip="toggle_log")
        self.log_toggle.setObjectName("logButton")
        self.log_toggle.setIcon(icon("log",ACCENT,trailing=True))
        self.log_toggle.setIconSize(QSize(22,17))
        self.status = text_label("","muted",wrap=True)
        self.status.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        log_bar.addWidget(self.status,1)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(7,7)
        log_bar.addWidget(self.status_dot)
        log_bar.addSpacing(6)
        self.copy_log = self.icon_button("copy",self.copy_activity,log_bar,"copy_log")
        self.copy_log.setEnabled(False)
        self.expand_log = self.icon_button("up",self.toggle_log,log_bar,"toggle_log")
        self.live = QPlainTextEdit()
        self.live.setObjectName("live")
        self.live.setReadOnly(True)
        self.live.setAcceptDrops(False)
        self.live.setMaximumBlockCount(500)
        log_box.addWidget(self.live)
        work.addWidget(self.log_group)
        self.last_error = ""
        self.nav.currentChanged.connect(self.navigate)
        self.menu(0)
        QShortcut(QKeySequence.Open,self,activated=self.open_shortcut)
        QShortcut(QKeySequence.Find,self,activated=self.focus_search)
        if start_hardware:
            QTimer.singleShot(0,self.refresh)

    def t(self,ru,en):
        return en if self.en else ru

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"live"):
            compact = self.width() < 930
            if compact != self.nav.property("compact"):
                self.nav.setProperty("compact",compact)
                self.nav.setStyleSheet("QTabBar::tab {padding-left: 7px; padding-right: 7px;}" if compact else "")
            self.brand_block.setVisible(self.width() >= 838)
            self.fit_window()

    def fit_window(self):
        compact = self.height() < (580 if self.expert else 536) and self.nav.currentIndex() == 0
        side = max(22,(self.width()-1220)//2)
        self.header.setContentsMargins(side+1,0,side-4,0)
        self.work.setSpacing(8 if compact else 12)
        self.work.setContentsMargins(side,10 if compact else 18,side,10 if compact else 15)
        self.extra_height = max(0,min(54,(self.height()-638)//3)) if self.drop_area else 0
        if self.drop_area:
            for card in self.scroll.widget().findChildren(HardwareCard):
                card.setMinimumHeight(90 if compact else 124+self.extra_height)
            self.layout_.setSpacing(8 if compact else 12)
            self.form_layout.setSpacing(6 if compact else 10)
            self.form_layout.setContentsMargins(18,8 if compact else 12,18,8 if compact else 15)
            self.drop_area.setMinimumHeight(60 if compact else 80)
            y = 6 if compact else 11
            self.drop_area.layout().setContentsMargins(16,y,14,y)
        self.update_log()

    def menu(self,index):
        self.nav.blockSignals(True)
        while self.nav.count():
            self.nav.removeTab(0)
        for ru,en,name in PAGES:
            tab = self.nav.addTab(icon(name),self.t(ru,en))
            self.nav.setTabToolTip(tab,self.t(*HELP[en.lower()]))
        self.device.setAccessibleName(self.t("Видеокарта","Graphics card"))
        self.device.setPlaceholderText(self.t("Карта не обнаружена","No GPU detected"))
        self.nav.setCurrentIndex(index)
        self.nav.blockSignals(False)
        self.log_toggle.setText(self.t("Журнал операций","Operation log"))
        self.live.setAccessibleName(self.log_toggle.text())
        self.live.setPlaceholderText(self.t("Здесь появятся события этого сеанса.","Session activity will appear here."))
        for button,key in ((self.copy_log,"copy_log"),(self.expand_log,"toggle_log"),(self.log_toggle,"toggle_log")):
            self.hint(button,key)
            button.setAccessibleName(button.toolTip())
        self.page(index)

    def navigate(self,index):
        self.page(index)
        if index == 2 and not self.busy:
            cards = tuple(self.gpus)
            self.task(lambda:scan(self.root/"vbios",cards),lambda items:setattr(self,"catalog",items))

    def open_shortcut(self):
        if not self.busy:
            self.guard(self.pick_rom)

    def focus_search(self):
        if not self.busy and self.nav.currentIndex() in (1,2):
            search = self.scroll.widget().findChild(QLineEdit,"search")
            if search:
                search.setFocus()
                search.selectAll()

    def update_status(self):
        if self.busy:
            text,color = self.t("Выполняется операция…","Working…"),AMBER
        elif self.last_error:
            text,color = self.last_error,ERROR
        else:
            text,color = self.t("Ожидание","Idle"),SUBTLE
        self.status.setText(text)
        self.working.setText(text)
        self.working.setVisible(self.busy and self.nav.currentIndex() in (2,3))
        self.status.setToolTip(text)
        self.status.setStyleSheet(f"color: {color}")
        self.status_dot.setStyleSheet(f"background: {color}; border-radius: 3px")

    def toggle_log(self):
        self.log_expanded = self.live.isHidden()
        self.update_log()

    def update_log(self):
        flash = self.nav.currentIndex() == 0
        available = self.height() - (576 if self.expert and flash else 531) - self.extra_height
        expanded = available >= 50 if self.log_expanded is None else self.log_expanded
        self.live.setFixedHeight(max(48,available if flash else min(175,available)))
        self.live.setVisible(expanded)
        self.expand_log.setIcon(icon("up" if expanded else "down"))
        self.log_toggle.setAccessibleDescription(self.t("Свернуть журнал","Collapse log") if expanded
                                                 else self.t("Развернуть журнал","Expand log"))

    def copy_activity(self):
        self.copy_text(self.live.toPlainText(),self.copy_log)

    def copy_text(self,text,button):
        if not text:
            return
        QApplication.clipboard().setText(text)
        button.setIcon(icon("check",GREEN))
        button.setAccessibleDescription(self.t("Скопировано","Copied"))
        def restore():
            button.setIcon(icon("copy"))
            button.setAccessibleDescription(button.toolTip())
        QTimer.singleShot(1600,button,restore)

    def show_line(self,text):
        # Keep the full timestamp in the log file and a compact time in the UI.
        self.live.appendPlainText(text[11:19] + "   " + text.split("  ",1)[-1])
        self.copy_log.setEnabled(True)

    def log(self,line):
        text = datetime.now().astimezone().isoformat(timespec="seconds")+"  "+str(line)
        with self.log_path.open("a",encoding="utf8") as stream:
            stream.write(text+"\n")
        self.events.line.emit(text)

    def task(self,job,callback,*,show_log=False):
        if self.busy:
            return
        self.busy = True
        self.callback = callback
        self.nav.setEnabled(False)
        self.device.setEnabled(False)
        self.scroll.setEnabled(False)
        self.last_error = ""
        self.update_status()
        if show_log:
            self.log_expanded = True
            self.update_log()
        self.log_group.setVisible(self.nav.currentIndex() in (0,1) or show_log)
        def run():
            try:
                self.events.finished.emit(job(),None)
            except Exception as exc:
                self.events.finished.emit(None,str(exc) or repr(exc))
        threading.Thread(target=run,daemon=False).start()

    def done(self,result,error):
        try:
            if error:
                raise RuntimeError(error)
            self.callback(result)
        except Exception as exc:
            self.log("ERROR "+str(exc))
            self.last_error = str(exc)
            self.log_expanded = True
        finally:
            self.busy = False
            self.nav.setEnabled(True)
            self.device.setEnabled(True)
            self.scroll.setEnabled(True)
            self.page(self.nav.currentIndex())

    def inventory(self):
        return discover()

    def refresh(self):
        prior = self.gpu
        self.gpus = []
        self.device.clear()
        self.engine = None
        self.engines_by_vendor = {}
        self.engine_errors = {}
        def detect():
            try:
                engines_dir = prepare(self.root)
            except (OSError, ValueError, RuntimeError) as exc:
                self.log(str(exc))
                cards = self.inventory()
                return cards, {}, {card.vendor:str(exc) for card in cards}
            cards = self.inventory()
            engines, errors = connect(cards,self.log,engines_dir)
            return cards, engines, errors
        def accept(result):
            cards, self.engines_by_vendor, self.engine_errors = result
            self.gpus = cards
            self.device.blockSignals(True)
            for card in cards:
                self.device.addItem(f"{card.name}   ·   PCI {card.address}",card.name)
            preferred = next((i for i,g in enumerate(cards) if g.vendor in self.engines_by_vendor and g.address != "?"),
                             next((i for i,g in enumerate(cards) if g.vendor in ("10DE","1002")),0 if cards else -1))
            idx = next((i for i,g in enumerate(cards) if prior and prior.instance == g.instance),preferred)
            self.device.setCurrentIndex(idx)
            self.device.blockSignals(False)
            self.select_gpu(idx)
            self.log(f"GPU count: {len(cards)}")
        self.task(detect,accept)

    def select_gpu(self,index):
        self.gpu = self.gpus[index] if 0 <= index < len(self.gpus) else None
        self.extra = ""
        self.manage_protection = False
        vendor = self.gpu.vendor if self.gpu else None
        self.engine = self.engines_by_vendor.get(vendor)
        self.page(self.nav.currentIndex())


    def hint(self,widget,key,reason=""):
        message = self.t(*HELP[key])
        if reason:
            message += "\n" + reason
        widget.setToolTip(message)
        widget.setAccessibleDescription(message)

    def button(self,text,fn,reason="",layout=None,*,tip,symbol=None,style=""):
        button = QPushButton(text)
        if style:
            button.setObjectName(style)
        if symbol:
            button.setIcon(icon(symbol,"#35101e" if style == "primary" else ACCENT,trailing=True))
            button.setIconSize(QSize(22,17))
        button.setEnabled(not bool(reason))
        button.setCursor(Qt.PointingHandCursor)
        self.hint(button,tip,reason)
        button.clicked.connect(lambda: self.guard(fn))
        (layout if layout is not None else self.layout_).addWidget(button)
        return button

    def icon_button(self,symbol,fn,layout,tip):
        button = self.button("",fn,layout=layout,tip=tip,style="iconButton")
        button.setFixedSize(30,30)
        button.setIcon(icon(symbol))
        button.setIconSize(QSize(17,17))
        button.setAccessibleName(button.toolTip())
        return button

    def guard(self,fn):
        try:
            fn()
        except Exception as exc:
            self.log("ERROR "+str(exc))
            QMessageBox.warning(self,"NeoPC",str(exc))

    def page(self,index):
        if index < 0:
            return
        for number,(_,_,name) in enumerate(PAGES):
            self.nav.setTabIcon(number,icon(name,ACCENT if number == index else SUBTLE))
        self.drop_area = None
        self.log_group.setVisible(index in (0,1) or bool(self.last_error))
        self.update_status()
        self.heading.setVisible(index in (1,2,3))
        self.folder_button.setVisible(index in (1,2))
        self.folder_button.setText("bin/backups" if index == 1 else "bin/vbios")
        self.hint(self.folder_button,"folder")
        self.heading_row.addWidget(self.device)
        self.device.setObjectName("cardDevice" if index == 0 else "device")
        self.hint(self.device,"target",self.device.currentText())
        self.device.setMinimumWidth(0 if index == 0 else 310)
        self.device.setMaximumWidth(16777215 if index == 0 else 420)
        self.device.setSizePolicy(QSizePolicy.Ignored if index == 0 else QSizePolicy.Preferred,QSizePolicy.Fixed)
        self.device.style().unpolish(self.device)
        self.device.style().polish(self.device)
        self.device.setVisible(index in (1,2))
        panel = QWidget()
        panel.setObjectName("panel")
        self.layout_ = QVBoxLayout(panel)
        self.layout_.setContentsMargins(0,0,0,0)
        self.layout_.setSpacing(12)
        self.title.setText(self.t(*PAGES[index][:2]))
        previous = self.scroll.takeWidget()
        if previous is not None:
            previous.hide()
            previous.deleteLater()
        self.scroll.setWidget(panel)
        pages = (self.flash_page,self.backups,self.library,self.preferences,self.about)
        pages[index]()
        self.fit_window()

    def reason(self,write=False):
        if not self.gpu:
            return self.t("Выберите GPU","Select a GPU")
        if self.gpu.address == "?":
            return self.t("Не удалось определить PCI-адрес","The PCI address could not be resolved")
        if not self.engine:
            return self.engine_errors.get(self.gpu.vendor) or self.t("Нет доступного движка для выбранной карты","No available engine for this GPU")
        family = self.engine.family
        if self.gpu.vendor != {"amd":"1002","nv":"10DE"}.get(family):
            return self.t("Движок другого производителя","Engine vendor mismatch")
        if not self.engine.caps["read"] or (write and not self.engine.caps["write"]):
            return self.t("Синтаксис операции не подтверждён справкой CLI","CLI help does not confirm this operation")
        if not ctypes.windll.shell32.IsUserAnAdmin():
            return self.t("Запустите с повышением прав из настроек","Restart as administrator from Settings")
        return ""

    def ops(self):
        return Operations(self.root,self.inventory,self.engine,self.log)

    def hardware_cards(self):
        cards = QHBoxLayout()
        cards.setSpacing(14)
        self.layout_.addLayout(cards)
        family = {"10DE":"nv","1002":"amd"}.get(self.gpu.vendor) if self.gpu else None
        adapter = HardwareCard("gpu",family)
        info = QVBoxLayout(adapter)
        info.setSpacing(4)
        info.addStretch()
        info.addWidget(text_label(self.t("Видеокарта","Graphics card"),"eyebrow"))
        info.addWidget(self.device)
        self.device.show()
        if self.gpu:
            details = [f"PCI {self.gpu.address}",f"{self.gpu.vendor}:{self.gpu.device}"]
            if self.gpu.memory_bytes:
                details.append(f"{self.gpu.memory_bytes/(1024**3):g} GiB")
            adapter_detail = "   ·   ".join(details)
        else:
            adapter_detail = self.t("Поиск карт доступен в настройках","Rescan hardware in Settings")
        info.addWidget(text_label(adapter_detail,"muted"))
        info.addStretch()
        cards.addWidget(adapter,57)

        engine = HardwareCard("engine",self.engine.family if self.engine else None)
        info = QVBoxLayout(engine)
        info.setSpacing(4)
        info.addStretch()
        info.addWidget(text_label(self.t("Движок прошивки","Flash engine"),"eyebrow"))
        if self.engine:
            name = "NVFlash" if self.engine.family == "nv" else "AMDVBFlash"
            info.addWidget(text_label(f"{name} {self.engine.version}","cardTitle"))
            verified = QHBoxLayout()
            verified.setSpacing(5)
            verified.addWidget(glyph("shield",16,"#91e1b3"))
            verified.addWidget(text_label(self.t("SHA-256 проверен","SHA-256 verified"),"success"))
            verified.addStretch()
            info.addLayout(verified)
            engine.setToolTip(f"{self.engine.path.name}\nSHA-256  {self.engine.expected}")
        else:
            info.addWidget(text_label(self.t("Не подключён","Disconnected"),"cardTitle"))
            info.addWidget(text_label(self.t("Запись недоступна","Writing unavailable"),"muted"))
        info.addStretch()
        cards.addWidget(engine,43)

    def clear_rom(self):
        self.rom = None
        self.rom_name = ""
        self.rom_error = ""
        self.rom_details = RomDetails()
        self.page(0)

    def firmware_picker(self,layout):
        loaded = bool(self.rom_name)
        self.drop_area = QWidget()
        self.drop_area.setObjectName("drop")
        self.drop_area.setProperty("loaded",loaded)
        self.hint(self.drop_area,"open")
        row = QHBoxLayout(self.drop_area)
        row.setSpacing(12)
        drawing = glyph("file" if loaded else "upload",25,ACCENT)
        drawing.setFixedSize(46,46)
        drawing.setObjectName("fileIcon")
        row.addWidget(drawing)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.setAlignment(Qt.AlignVCenter)
        row.addLayout(text,1)
        if loaded:
            text.addWidget(FileName(Path(self.rom_name)))
            meta = self.rom_details
            if meta.sha256:
                values = [str(value) for value in (meta.format,meta.version,f"{meta.size:,} B") if value]
                values.append(f"SHA-256  {meta.sha256[:12]}…")
                line = text_label("   ·   ".join(values),"muted",wrap=True)
                line.setToolTip(meta.sha256)
                text.addWidget(line)
                copy = self.icon_button("copy",lambda:self.copy_text(meta.sha256,copy),row,"copy_hash")
            self.button(self.t("Заменить","Replace"),self.pick_rom,layout=row,tip="open",symbol="open")
            self.icon_button("remove",self.clear_rom,row,"clear_rom")
        else:
            text.addWidget(text_label(self.t("Перетащите образ BIOS сюда","Drop a BIOS image here"),"fileName"))
            text.addWidget(text_label(self.t("Файлы ROM и BIN до 32 МиБ","ROM or BIN files up to 32 MiB"),"muted"))
            self.button(self.t("Из библиотеки","From library"),lambda:self.nav.setCurrentIndex(2),
                        layout=row,tip="from_library",symbol="library",style="tertiary")
            self.button(self.t("Открыть ROM","Open ROM"),self.pick_rom,layout=row,
                        tip="open",symbol="open",style="primary")
        layout.addWidget(self.drop_area)

    def flash_page(self):
        self.hardware_cards()
        group = QWidget()
        group.setObjectName("group")
        self.form_layout = layout = QVBoxLayout(group)
        self.layout_.addWidget(group)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        bar.addWidget(text_label(self.t("Образ прошивки","Firmware image"),"section"),1)
        self.button(self.t("Сохранить VBIOS","Back up VBIOS"),self.backup,self.reason(),
                    layout=bar,tip="save",symbol="save",style="tertiary")
        compare_reason = "" if self.rom_name and self.gpu else self.t("Выберите карту и ROM","Select a GPU and ROM")
        self.button(self.t("Сравнить с копией","Compare with backup"),self.compare_rom,compare_reason,
                    layout=bar,tip="compare",symbol="compare",style="tertiary")
        layout.addLayout(bar)
        self.firmware_picker(layout)
        controls = QHBoxLayout()
        controls.setSpacing(24)
        toggle = Toggle(self.t("Экспертный режим","Expert mode"))
        self.hint(toggle,"expert")
        toggle.setChecked(self.expert)
        controls.addWidget(toggle)
        if self.engine and self.engine.caps["protection"]:
            manage = Toggle(self.t("Временно снять защиту записи","Temporarily disable write protection"))
            self.hint(manage,"manage")
            manage.setChecked(self.manage_protection)
            manage.toggled.connect(lambda value:setattr(self,"manage_protection",value))
            controls.addWidget(manage)
        controls.addStretch()
        layout.addLayout(controls)
        options = QWidget()
        options_layout = QHBoxLayout(options)
        options_layout.setContentsMargins(0,0,0,0)
        args = QLineEdit(self.extra)
        args.setAcceptDrops(False)
        self.hint(args,"args")
        args.setPlaceholderText(self.t("Дополнительный параметр CLI","Additional CLI option"))
        args.textChanged.connect(lambda value:setattr(self,"extra",value.strip()))
        options_layout.addWidget(args,1)
        protection_issue = self.reason()
        if not protection_issue and not self.engine.caps["protection"]:
            protection_issue = self.t("Команды защиты недоступны","Protection commands unavailable")
        self.button(self.t("Управление защитой EEPROM","Manage EEPROM protection"),self.protection,
                    protection_issue,layout=options_layout,tip="protection",symbol="lock")
        options.setVisible(self.expert)
        layout.addWidget(options)
        def expert_changed(enabled):
            self.expert = enabled
            options.setVisible(enabled)
            self.fit_window()
        toggle.toggled.connect(expert_changed)

        line = QFrame()
        line.setObjectName("separator")
        line.setFixedHeight(1)
        layout.addWidget(line)
        actions = QHBoxLayout()
        actions.setSpacing(9)
        issue = self.reason(True)
        rom_issue = self.rom_error
        if self.rom is not None and self.gpu:
            try:
                check(self.rom,self.gpu)
            except ValueError as exc:
                rom_issue = str(exc)
        if rom_issue:
            issue = self.t("Запись заблокирована","Write blocked") + " · " + self.rom_message(rom_issue)
        elif not issue and self.rom is None:
            issue = self.t("Выберите образ BIOS для проверки","Choose a BIOS image to check")
        if rom_issue:
            actions.addWidget(glyph("warning",18,ERROR))
            state = text_label(issue,"danger",wrap=True)
        elif issue:
            actions.addWidget(glyph("lock" if self.reason(True) else "about",17,SUBTLE))
            state = text_label(issue,"muted",wrap=True)
        else:
            actions.addWidget(glyph("shield",18,GREEN))
            state = text_label(self.t("Образ прошёл предварительную проверку","ROM preflight checks passed"),"success",wrap=True)
        state.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        actions.addWidget(state,1)
        self.button(self.t("Записать и проверить","Write and verify"),lambda:self.confirm(self.rom,self.rom_name),
                    issue,layout=actions,tip="write",symbol="flash",style="primary")
        layout.addLayout(actions)
        self.layout_.addStretch()

    def backup(self):
        ops,gpu = self.ops(), self.gpu
        filename = re.sub(r'[^\w.-]+',"_",gpu.name)+"-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".rom"
        target = QFileDialog.getSaveFileName(self,self.t("Сохранить резервную копию","Save VBIOS backup"),filename,"ROM (*.rom)")[0]
        if target:
            self.task(lambda:ops.backup(gpu,Path(target)),lambda path:self.log(f"Verified backup: {path}"),show_log=True)

    def protection(self):
        options = [self.t("Включить","Enable"),self.t("Выключить","Disable")]
        choice,ok = QInputDialog.getItem(self,"EEPROM",f"{self.gpu.name} · PCI {self.gpu.address}",options,0,False)
        if not ok:
            return
        gpu,ops = self.gpu,self.ops()
        def change():
            with hardware_lock():
                idx = ops.bind(gpu)
                self.engine.set_protection(idx,choice == options[0])
                return f"{gpu.instance} EEPROM protection command: {choice}"
        self.task(change,self.log,show_log=True)

    def confirm(self,data,name):
        gpu,ops = self.gpu,self.ops()
        source = Path(name).resolve()
        if source.parent in ((self.root/"backups").resolve(), (self.store/"backups").resolve()):
            if Operations(source.parent.parent,self.inventory,self.engine,self.log).verify_backup(gpu,source) != data:
                raise ValueError(self.t("Копия изменилась после открытия","Backup changed after opening"))
        extra = self.extra.split() if self.expert else []
        allowed = [[]]
        if self.engine.caps["verbose"]:
            allowed.append(["--verbose"])
        if self.engine.caps["force"]:
            allowed.append(["-f"])
        if extra not in allowed:
            raise ValueError(self.t("Параметры CLI не разрешены","Unsupported CLI options"))
        check(data,gpu)
        phrase = gpu.address+" "+digest(data)[:8]
        prompt = self.t("Сверьте модель платы, ревизию и чипы памяти с документацией ROM. Операция изменит EEPROM.",
                        "Verify the board model, revision and memory chips against the ROM documentation. This writes EEPROM.")
        if "-f" in extra:
            prompt += self.t("\nРазрешена повторная запись идентичного образа.","\nReprogramming an identical image is allowed.")
        manage = self.manage_protection and self.engine.caps["protection"]
        if manage:
            prompt += self.t("\nПосле операции защита будет включена.","\nProtection will be enabled afterward.")
        value,ok = QInputDialog.getText(self,self.t("Подтверждение записи","Confirm write"),
                 f"{prompt}\n{gpu.name} · {gpu.instance}\n{name}\nSHA-256 {digest(data)}\n"+self.t("Введите ","Type ")+phrase)
        if ok and value == phrase:
            self.task(lambda:ops.flash(gpu,data,digest(data),True,extra,manage),lambda p:self.log(f"Verified; backup {p}"),show_log=True)

    def choose(self,filters):
        return QFileDialog.getOpenFileName(self,"NeoPC","",filters)[0]

    def pick_rom(self):
        path = self.choose("ROM (*.rom *.bin);;All (*)")
        if path:
            self.select_file(Path(path))

    def load_rom(self,path):
        self.rom = None
        self.rom_name = str(path)
        self.rom_error = ""
        self.rom_details = RomDetails()
        def load():
            try:
                data = read_rom(path)
            except (OSError,ValueError) as exc:
                return None,RomDetails(error=str(exc))
            details = rom_details(data)
            return (None if details.error else data),details
        def accept(result):
            self.rom,self.rom_details = result
            self.rom_error = self.rom_details.error
            self.log(f"ROM {path} {self.rom_error or self.rom_details.sha256}")
        self.task(load,accept)

    def rom_message(self,message):
        if self.en:
            return message
        error,separator,offset = message.partition(" @ ")
        translation = {
            "ROM > 32 MiB":"Размер образа превышает 32 МиБ",
            "Invalid ROM size":"Недопустимый размер ROM",
            "Truncated NVIDIA NVGI header":"Неполный заголовок NVGI",
            "Invalid NVIDIA NVGI image offset":"Неверное смещение образа NVGI",
            "Invalid NVIDIA NVGI PCI vendor":"Неверный PCI Vendor ID в NVGI",
            "Invalid option ROM header":"Не распознан заголовок Option ROM",
            "Invalid PCIR":"Некорректная структура PCIR",
            "Invalid PCI image length":"Неверная длина PCI-образа",
            "Invalid EFI header":"Некорректный заголовок EFI",
            "Board subsystem mismatch":"Subsystem ID платы не совпадает",
            "PCI vendor/device mismatch":"PCI ID производителя или чипа не совпадает",
            "Invalid legacy ROM checksum":"Не совпадает контрольная сумма Legacy ROM",
            "NVIDIA firmware prefix differs from the adapter backup":"Заголовок NVIDIA отличается от копии карты",
            "ROM size mismatch":"Размеры образов не совпадают",
            "PCI image chain differs from the adapter backup":"Цепочка PCI-образов отличается от копии карты",
        }
        return translation.get(error,error) + (" · " + offset if separator else "")

    def rom_fields(self,details):
        return [
            (self.t("Версия VBIOS","VBIOS version"),details.version),
            (self.t("Формат","Format"),details.format),
            ("PCI ID",", ".join(f"{vendor}:{device}" for vendor,device in details.ids)),
            ("Subsystem ID",details.subsystem),
            (self.t("Размер","Size"),f"{details.size:,} B" if details.size is not None else ""),
            ("SHA-256",details.sha256),
        ]

    def latest_backup(self,gpu):
        files = sorted(backup_paths(self.root),key=lambda path:backup_details(path)[0],reverse=True)
        for path in files:
            try:
                data = Operations(path.parent.parent,None,None,None).verify_backup(gpu,path)
                return path,data,check(data,gpu)
            except (OSError,KeyError,TypeError,ValueError):
                continue
        return None,None,None

    def compare_rom(self):
        path,backup,info = self.latest_backup(self.gpu)
        candidate = self.rom_details
        if not path:
            QMessageBox.information(self,"NeoPC",self.t("Для выбранной карты нет проверенной резервной копии. Её можно создать кнопкой «Сохранить VBIOS».",
                                                       "No verified backup for the selected GPU. Use Back up VBIOS to create one."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("Сравнение с резервной копией","Compare with backup"))
        dialog.resize(min(910,self.width()),min(498,self.height()))
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(10)
        title = QHBoxLayout()
        title.addWidget(glyph("compare",20,ACCENT))
        title.addWidget(text_label(dialog.windowTitle(),"section"),1)
        layout.addLayout(title)
        names = text_label(f"ROM  ·  {Path(self.rom_name).name}\n{self.t('Копия','Backup')}  ·  {path.name}","muted",wrap=True)
        layout.addWidget(names)
        table = QTreeWidget()
        table.setRootIsDecorated(False)
        table.setAlternatingRowColors(True)
        table.setSelectionMode(QTreeWidget.NoSelection)
        table.setColumnWidth(0,136)
        table.header().setStretchLastSection(False)
        table.setHeaderLabels([self.t("Поле","Field"),self.t("Выбранный ROM","Selected ROM"),self.t("Сохранённая копия","Saved backup")])
        table.header().setSectionResizeMode(1,QHeaderView.Stretch)
        table.header().setSectionResizeMode(2,QHeaderView.Stretch)
        for (field,left),(_,right) in zip(self.rom_fields(candidate),self.rom_fields(rom_details(backup,info))):
            item = QTreeWidgetItem([field,left or "—",right or "—"])
            for column,value in ((1,left),(2,right)):
                item.setToolTip(column,value or "—")
                if field == "SHA-256" and value:
                    item.setText(column,value[:32] + "\n" + value[32:])
                    font = table.font()
                    font.setFamily("Consolas")
                    font.setPixelSize(12)
                    item.setFont(column,font)
                    item.setSizeHint(column,QSize(0,42))
            if left and right and left != right:
                item.setForeground(1,QColor(AMBER))
                item.setForeground(2,QColor(AMBER))
            table.addTopLevelItem(item)
        layout.addWidget(table)
        issue = candidate.error
        difference = ""
        if self.rom is not None:
            try:
                selected = check(self.rom,self.gpu)
                difference = layout_issue(backup,self.rom,info,selected)
            except ValueError as exc:
                issue = str(exc)
        if issue:
            message = self.t("Запись заблокирована","Write blocked") + " · " + self.rom_message(issue)
        elif self.rom == backup:
            message = self.t("Выбранный ROM и сохранённая копия совпадают побайтово.","The selected ROM and saved backup are byte-for-byte identical.")
        elif difference:
            message = self.t("Отличие от сохранённой копии","Difference from saved backup") + " · " + self.rom_message(difference)
        else:
            message = self.t("Параметры структуры совпадают с сохранённой копией.","The ROM layouts match the saved backup.")
        style = "danger" if issue else "warning" if difference else "success"
        layout.addWidget(text_label(message,style,wrap=True))
        note = self.t("Перед записью программа читает свежую копию и проверяет её структуру.",
                      "Before writing, NeoPC reads a fresh backup and checks its layout.")
        actions = QHBoxLayout()
        actions.addWidget(text_label(note,"muted",wrap=True),1)
        close = QPushButton(self.t("Закрыть","Close"))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(dialog.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        dialog.exec()

    def export(self,data,filters):
        path = QFileDialog.getSaveFileName(self,"NeoPC","",filters)[0]
        if path:
            atomic(Path(path),data)

    def show_folder(self):
        directory = self.root / {1:"backups",2:"vbios"}.get(self.nav.currentIndex(),"")
        if not directory.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory.resolve()))):
            raise OSError(self.t("Не удалось открыть папку","Cannot open folder") + f" · {directory}")

    def search_box(self,layout,value,prompt):
        search = QLineEdit(value)
        search.setAcceptDrops(False)
        search.setObjectName("search")
        search.setClearButtonEnabled(True)
        search.addAction(icon("search"),QLineEdit.LeadingPosition)
        search.setPlaceholderText(prompt)
        search.setAccessibleName(prompt)
        search.setToolTip(prompt + "  (Ctrl+F)")
        layout.addWidget(search,1)
        return search

    def backups(self):
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.layout_.addLayout(toolbar)
        search = self.search_box(toolbar,self.backup_search,
                                 self.t("Поиск по файлу, дате или видеокарте…","Search filename, date or GPU…"))
        reason = self.reason()
        self.button(self.t("Создать копию","Create backup"),self.backup,reason,layout=toolbar,tip="save",symbol="save")
        self.button(self.t("История прошивок","Flash history"),self.show_flash_history,layout=toolbar,tip="history",symbol="history")
        files = backup_paths(self.root)
        widget = self.bios_table([self.t("Файл BIOS","BIOS file"),self.t("Создан","Created"),
                                  self.t("Видеокарта","GPU"),self.t("Проверка","Verification")],[154,190,157])
        self.hint(widget,"files")
        for path in files:
            created,model,address = backup_details(path)
            item = QTreeWidgetItem([path.name,created or "—",model or "—","—"])
            item.setIcon(0,icon("backup",ACCENT))
            item.setData(0,Qt.UserRole,str(path))
            item.setToolTip(0,str(path))
            item.setToolTip(1,created)
            item.setToolTip(2,f"{model} · PCI {address}" if address else model)
            widget.addTopLevelItem(item)
            if self.gpu and self.gpu.address != "?" and address == self.gpu.address:
                try:
                    data = Operations(path.parent.parent,self.inventory,self.engine,self.log).verify_backup(self.gpu,path)
                    check(data,self.gpu)
                except (ValueError,OSError,KeyError,TypeError):
                    continue
                self.verified_badge(widget,item,3)
        widget.header().setSortIndicator(1,Qt.DescendingOrder)
        widget.setSortingEnabled(True)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.layout_.addLayout(footer)
        count = text_label("","muted")
        footer.addWidget(count,1)
        def current():
            return Path(widget.currentItem().data(0,Qt.UserRole))
        export = self.button(self.t("Экспорт ROM","Export ROM"),lambda:self.export(read_rom(current()),"ROM (*.rom)"),
                             layout=footer,tip="export",symbol="external")
        choose = self.button(self.t("Выбрать для прошивки","Select for flashing"),lambda:self.select_file(current()),
                             layout=footer,tip="select",style="primary",symbol="next")
        def selection():
            item = widget.currentItem()
            available = item is not None and not item.isHidden()
            choose.setEnabled(available)
            export.setEnabled(available)
            if available:
                self.backup_choice = current()
        def filter_rows(text):
            self.backup_search = text
            visible = []
            for index in range(widget.topLevelItemCount()):
                item = widget.topLevelItem(index)
                haystack = " ".join(item.text(c) for c in range(4)).casefold()
                item.setHidden(not all(term in haystack for term in text.casefold().split()))
                if not item.isHidden():
                    visible.append(item)
            if widget.currentItem() not in visible:
                restored = next((item for item in visible if item.data(0,Qt.UserRole)==str(self.backup_choice)),None)
                widget.setCurrentItem(restored or (visible[0] if visible else None))
            selection()
            widget.empty.setVisible(not visible)
            widget.empty.setText(self.t("Ничего не найдено. Измените запрос.","No results. Try a different search.") if files else
                                 self.t("Резервных копий пока нет.","No backups yet."))
            count.setText(self.t("Копии","Backups") + f" · {len(visible)} / {len(files)}")
        search.textChanged.connect(filter_rows)
        widget.currentItemChanged.connect(selection)
        widget.itemActivated.connect(lambda item,column:self.select_file(Path(item.data(0,Qt.UserRole))))
        filter_rows(self.backup_search)

    def show_flash_history(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.t("История прошивок","Flash history"))
        dialog.resize(min(885,self.width()),min(450,self.height()))
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18,16,18,16)
        layout.setSpacing(10)
        records = flash_history(self.root)
        title = QHBoxLayout()
        title.addWidget(glyph("history",20,ACCENT))
        title.addWidget(text_label(dialog.windowTitle(),"section"),1)
        layout.addLayout(title)
        tree = QTreeWidget()
        tree.setRootIsDecorated(False)
        tree.setAlternatingRowColors(True)
        tree.setHeaderLabels([self.t("Начало","Started"),self.t("Видеокарта","GPU"),
                              self.t("Результат","Result"),self.t("Резервная копия","Backup")])
        tree.header().setStretchLastSection(False)
        tree.header().setSectionResizeMode(1,QHeaderView.Stretch)
        tree.setColumnWidth(0,152)
        tree.setColumnWidth(2,156)
        tree.setColumnWidth(3,218)
        tree.setTextElideMode(Qt.ElideMiddle)
        for record in records:
            started = str(record["started"])
            try:
                started = datetime.fromisoformat(started).astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
            result = (self.t("Подтверждена","Verified") if record["status"] == "verified"
                      else self.t("Не подтверждена","Unverified"))
            adapter = record.get("model") or record.get("instance") or "—"
            backup = record["backup_path"]
            original_path = str(record.get("backup") or "—")
            item = QTreeWidgetItem([started,f"{adapter} · {record.get('address','—')}",result,
                                    backup.name if backup else self.t("Файл отсутствует","File missing")])
            item.setData(0,Qt.UserRole,record)
            item.setToolTip(1,item.text(1))
            item.setForeground(2,QColor(GREEN if record["status"] == "verified" else AMBER))
            item.setToolTip(3,str(backup) if backup else original_path)
            tree.addTopLevelItem(item)
        if not records:
            placeholder = text_label(self.t("Записей пока нет","No write records yet"),"muted")
            placeholder.setAlignment(Qt.AlignCenter)
            QVBoxLayout(tree.viewport()).addWidget(placeholder)
        layout.addWidget(tree,1)
        detail = text_label("","muted",wrap=True)
        detail.setVisible(bool(records))
        detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(detail)
        actions = QHBoxLayout()
        actions.addStretch()
        go = QPushButton(self.t("Показать копию","Show backup"))
        go.setIcon(icon("backup",ACCENT))
        go.setCursor(Qt.PointingHandCursor)
        go.setEnabled(False)
        actions.addWidget(go)
        close = QPushButton(self.t("Закрыть","Close"))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(dialog.reject)
        actions.addWidget(close)
        layout.addLayout(actions)
        def select(item):
            if item is None:
                return
            record = item.data(0,Qt.UserRole)
            path = record["backup_path"] or record.get("backup","—")
            lines = [str(path),f"SHA-256 · {record.get('candidate_sha256','—')}"]
            if record.get("error"):
                lines.append(str(record["error"]))
            detail.setText("\n".join(lines))
            go.setEnabled(record["backup_path"] is not None)
        tree.currentItemChanged.connect(select)
        go.clicked.connect(dialog.accept)
        if records:
            tree.setCurrentItem(tree.topLevelItem(0))
            tree.resizeColumnToContents(0)
        if dialog.exec() == QDialog.Accepted and tree.currentItem():
            self.backup_choice = tree.currentItem().data(0,Qt.UserRole)["backup_path"]
            self.backup_search = ""
            self.page(1)

    def verified_badge(self,widget,item,column):
        text = "Original Backup"
        item.setText(column,"")
        item.setData(column,Qt.AccessibleTextRole,"✓ " + text)
        cell = QWidget(widget)
        cell.setObjectName("verificationCell")
        cell.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(6,3,6,3)
        badge = QWidget(cell)
        badge.setObjectName("verifiedBiosFrame")
        badge.setAttribute(Qt.WA_StyledBackground)
        badge_layout = QHBoxLayout(badge)
        badge_layout.setContentsMargins(8,3,8,3)
        badge_layout.setSpacing(5)
        mark = QLabel(badge)
        mark.setPixmap(icon("check","#79ed99").pixmap(QSize(15,15),widget.devicePixelRatioF()))
        caption = QLabel(text,badge)
        caption.setObjectName("verifiedBios")
        badge_layout.addWidget(mark,0,Qt.AlignVCenter)
        badge_layout.addWidget(caption,0,Qt.AlignVCenter)
        layout.addWidget(badge,0,Qt.AlignLeft | Qt.AlignVCenter)
        widget.setItemWidget(item,column,cell)
        cell_size = cell.sizeHint()
        item.setSizeHint(column,cell_size)
        column_width = cell_size.width() + 6
        if widget.columnWidth(column) < column_width:
            widget.setColumnWidth(column,column_width)
        item.setToolTip(column,self.t("SHA-256 совпадает с резервной копией этой карты. Заводское происхождение не подтверждено.",
                                      "SHA-256 matches this GPU’s backup. Factory originality is unverified."))

    def bios_table(self,columns,widths):
        widget = QTreeWidget()
        widget.setMinimumHeight(84)
        widget.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Ignored)
        widget.setIconSize(QSize(17,17))
        widget.setRootIsDecorated(False)
        widget.setItemsExpandable(False)
        widget.setAlternatingRowColors(True)
        widget.setTextElideMode(Qt.ElideMiddle)
        widget.setHorizontalScrollMode(QTreeWidget.ScrollPerPixel)
        widget.setHeaderLabels(columns)
        header = widget.header()
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(92)
        header.setSectionResizeMode(0,QHeaderView.Stretch)
        for index,width in enumerate(widths,1):
            header.resizeSection(index,width)
        empty = QVBoxLayout(widget.viewport())
        widget.empty = text_label("","muted",wrap=True)
        widget.empty.setAlignment(Qt.AlignCenter)
        widget.empty.setAttribute(Qt.WA_TransparentForMouseEvents)
        empty.addWidget(widget.empty)
        self.layout_.addWidget(widget,1)
        return widget

    def select_file(self,path):
        if self.busy:
            return
        self.nav.setCurrentIndex(0)
        self.load_rom(path)

    def library(self):
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.layout_.addLayout(toolbar)
        search = self.search_box(toolbar,self.search_text,self.t("Файл, версия, PCI ID или SHA-256…",
                                                                "Filename, version, PCI ID or SHA-256…"))

        def picker(items,current,tip):
            control = Picker()
            control.addItems(items)
            control.setCurrentIndex(current)
            control.setSizeAdjustPolicy(QComboBox.AdjustToContents)
            control.setToolTip(tip)
            control.setAccessibleName(tip)
            toolbar.addWidget(control)
            return control

        vendor = picker([self.t("Все марки","All vendors"),"AMD","NVIDIA"],self.library_vendor,
                        self.t("Производитель видеочипа","GPU vendor"))
        order = picker([self.t("По совпадению","Best match"),self.t("Сначала новые","Newest files"),
                        self.t("Версия VBIOS","VBIOS version")],self.library_sort,
                       self.t("Сортировка образов","Sort images by"))
        matched = Toggle(self.t("Для этой карты","Selected GPU only"))
        self.hint(matched,"match")
        matched.setEnabled(self.gpu is not None)
        matched.setChecked(self.library_matches_only and self.gpu is not None)
        toolbar.addWidget(matched)
        self.icon_button("rescan",lambda:self.navigate(2),toolbar,"rescan_files")
        widget = self.bios_table([self.t("Файл BIOS","BIOS file"),self.t("Папка","Folder"),
                                  self.t("Проверка / данные ROM","GPU check / ROM details"),
                                  self.t("Изменён","Modified")],[104,262,104])
        self.hint(widget,"select")

        details_panel = QWidget()
        details_panel.setObjectName("detailCard")
        details = QVBoxLayout(details_panel)
        details.setContentsMargins(14,9,11,9)
        details.setSpacing(3)
        info = text_label("","",wrap=True)
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        details.addWidget(info)
        hash_row = QHBoxLayout()
        checksum = text_label("","hashText",wrap=True)
        checksum.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hash_row.addWidget(checksum,1)
        def copy_checksum():
            item = widget.currentItem()
            if item:
                self.copy_text(item.data(0,Qt.UserRole + 1).details.sha256,copy)
        copy = self.icon_button("copy",copy_checksum,hash_row,"copy_hash")
        details.addLayout(hash_row)
        issue = text_label("","warning",wrap=True)
        details.addWidget(issue)
        self.layout_.addWidget(details_panel)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.layout_.addLayout(footer)
        count = text_label("","muted")
        footer.addWidget(count,1)

        def select():
            item = widget.currentItem()
            if item:
                self.select_file(Path(item.data(0,Qt.UserRole)))

        def reset_filters():
            with QSignalBlocker(search),QSignalBlocker(vendor),QSignalBlocker(matched):
                search.clear()
                vendor.setCurrentIndex(0)
                matched.setChecked(False)
            filter_rows()

        reset = self.button(self.t("Сбросить фильтры","Reset filters"),reset_filters,
                            layout=footer,tip="reset_filters",symbol="remove",style="tertiary")
        choose = self.button(self.t("Выбрать для прошивки","Select for flashing"),select,
                             layout=footer,tip="select",style="primary",symbol="next")

        def remember(item):
            choose.setEnabled(item is not None)
            details_panel.setVisible(item is not None)
            if item is None:
                return
            entry = item.data(0,Qt.UserRole + 1)
            self.library_choice = entry.path
            meta = entry.details
            values = [f"{name}  {value}" for name,value in self.rom_fields(meta)[:-1] if value]
            info.setText("   ·   ".join(values) or entry.path.name)
            checksum.setText(f"SHA-256   {meta.sha256}")
            checksum.setToolTip(meta.sha256)
            checksum.setVisible(bool(meta.sha256))
            copy.setVisible(bool(meta.sha256))
            copy.setIcon(icon("copy"))
            warning = ""
            if meta.error:
                warning = self.t("Запись заблокирована","Write blocked") + " · " + self.rom_message(meta.error)
            elif self.gpu and entry.match_rank(self.gpu) == 0:
                warning = self.t("Идентификаторы образа не совпадают с выбранной картой.",
                                 "ROM identifiers differ from the selected GPU.")
            issue.setText(warning)
            issue.setVisible(bool(warning))

        def filter_rows():
            self.search_text = search.text()
            self.library_matches_only = matched.isChecked()
            self.library_vendor = vendor.currentIndex()
            self.library_sort = order.currentIndex()
            previous = self.library_choice
            vendor_name = ("","amd","nvidia")[self.library_vendor]
            rows = [entry for entry in self.catalog if entry.contains(self.search_text)
                    and (not vendor_name or entry.vendor == vendor_name)
                    and (not self.library_matches_only or entry.match_rank(self.gpu) >= 2)]
            if self.library_sort == 1:
                rows.sort(key=lambda entry:entry.modified,reverse=True)
            elif self.library_sort == 2:
                rows.sort(key=version_key,reverse=True)
            else:
                rows.sort(key=lambda entry:entry.match_rank(self.gpu),reverse=True)
            widget.clear()
            labels = [self.t("Нет совпадения","No match") if self.gpu else self.t("Карта не выбрана","No GPU selected"),
                      self.t("По названию","Name only"),"PCI ID","PCI ID + subsystem",""]
            selected = None
            for entry in rows:
                rank = entry.match_rank(self.gpu)
                status = labels[rank]
                if entry.details.error or not entry.details.ids:
                    status = (status + " · " if rank else "") + (entry.details.description or self.t("Ошибка чтения ROM","ROM read error"))
                modified = datetime.fromtimestamp(entry.modified).strftime("%Y-%m-%d") if entry.modified else "—"
                item = QTreeWidgetItem([entry.path.name,str(Path(entry.relative).parent),status,modified])
                item.setIcon(0,icon("file",ACCENT))
                item.setData(0,Qt.UserRole,str(entry.path))
                item.setData(0,Qt.UserRole + 1,entry)
                item.setToolTip(0,str(entry.path))
                item.setToolTip(1,str(entry.path.parent))
                item.setToolTip(2,status)
                if entry.details.error:
                    item.setIcon(2,icon("warning",AMBER))
                    item.setToolTip(2,status + "\n" + self.rom_message(entry.details.error))
                widget.addTopLevelItem(item)
                if rank == 4:
                    self.verified_badge(widget,item,2)
                if entry.path == previous or (selected is None and rank == 4):
                    selected = item
            widget.setCurrentItem(selected)
            remember(selected)
            widget.empty.setVisible(not rows)
            widget.empty.setText(self.t("Нет подходящих образов. Измените поиск или фильтры.",
                                        "No matches. Try a different search or filter.") if self.catalog else
                                 self.t("Поместите файлы ROM или BIN в bin/vbios/amd или bin/vbios/nvidia.",
                                        "Place ROM or BIN files in bin/vbios/amd or bin/vbios/nvidia."))
            reset.setVisible(bool(self.search_text or self.library_vendor or self.library_matches_only))
            count.setText(self.t("Найдено образов","Images found") + f" · {len(rows)} / {len(self.catalog)}")

        widget.currentItemChanged.connect(remember)
        widget.itemActivated.connect(lambda item,column:select())
        search.textChanged.connect(filter_rows)
        matched.toggled.connect(filter_rows)
        vendor.currentIndexChanged.connect(filter_rows)
        order.currentIndexChanged.connect(filter_rows)
        filter_rows()

    def preferences(self):
        def group():
            panel = QWidget()
            panel.setObjectName("group")
            rows = QVBoxLayout(panel)
            rows.setContentsMargins(17,3,17,3)
            rows.setSpacing(0)
            self.layout_.addWidget(panel)
            return rows

        def setting(rows,symbol,label,description,button,action,tip,reason=""):
            if rows.count():
                separator = QFrame()
                separator.setObjectName("separator")
                separator.setFixedHeight(1)
                rows.addWidget(separator)
            row = QHBoxLayout()
            row.setContentsMargins(0,10,0,10)
            row.setSpacing(13)
            mark = glyph(symbol,21,ACCENT)
            mark.setFixedSize(38,38)
            mark.setObjectName("settingIcon")
            row.addWidget(mark)
            words = QVBoxLayout()
            words.setSpacing(2)
            words.addWidget(text_label(label,"fileName"))
            words.addWidget(text_label(description,"muted",wrap=True))
            row.addLayout(words,1)
            if action is None:
                row.addWidget(glyph("check",18,GREEN))
                row.addWidget(text_label(button,"success"))
            else:
                control = self.button(button,action,reason,layout=row,tip=tip)
                control.setMinimumWidth(128)
            rows.addLayout(row)

        def language():
            self.en = not self.en
            self.menu(3)

        general = group()
        setting(general,"language",self.t("Язык интерфейса","Language"),
                self.t("Русский до закрытия программы. При запуске включается английский.",
                       "English at startup. Switch to Russian for this session."),
                self.t("English","Русский"),language,"lang")
        setting(general,"open",self.t("Папка данных","Data folder"),
                self.t("Папка bin содержит библиотеку, копии, движки и журналы.",
                       "The bin folder contains the library, backups, engines and logs."),
                self.t("Открыть папку","Open folder"),self.show_folder,"folder")
        system = group()
        setting(system,"gpu",self.t("Видеокарты","Graphics cards"),
                self.t("Обновить список карт и заново подключить подходящие движки.",
                       "Refresh the list of graphics cards and reconnect their flash engines."),
                self.t("Найти карты","Rescan hardware"),self.refresh,"rescan")
        if os.name == "nt":
            admin = ctypes.windll.shell32.IsUserAnAdmin()
            setting(system,"shield",self.t("Права администратора","Administrator access"),
                    self.t("Для чтения и записи VBIOS нужны повышенные права.",
                           "Hardware reads and writes require administrator rights."),
                    self.t("Активны","Active") if admin else self.t("Перезапустить","Restart as admin"),
                    None if admin else self.elevate,"admin")
        blocked = "" if RELEASE_SIGNER else self.t("Сертификат издателя для этой сборки не задан.",
                                                   "No publisher certificate is configured for this build.")
        setting(system,"update",self.t("Локальное обновление","Local update"),
                blocked or self.t("Проверить подпись и сохранить новую версию отдельным файлом.",
                                  "Verify the signature and save a new version alongside this one."),
                self.t("Выбрать EXE","Choose EXE"),self.update_file,"update",blocked)
        self.layout_.addStretch()

    def elevate(self):
        args = [] if getattr(sys,"frozen",False) else [str(Path(sys.argv[0]).resolve())]
        result = ctypes.windll.shell32.ShellExecuteW(None,"runas",sys.executable,subprocess.list2cmdline(args),None,1)
        if result <= 32:
            raise OSError(f"UAC/ShellExecute: {result}")
        self.close()

    def update_file(self):
        path = self.choose("NeoPC (*.exe)")
        if path:
            folder = QFileDialog.getExistingDirectory(self,self.t("Каталог для новой версии","Directory for new version"))
            if folder:
                self.task(lambda:stage_update(path,Path(folder),RELEASE_SIGNER,__version__),
                          lambda target:QMessageBox.information(self,"NeoPC",self.t("Новая версия сохранена в ","New version saved to ")+str(target)))

    def about(self):
        self.layout_.addStretch()
        self.layout_.addWidget(Logo(),0,Qt.AlignHCenter)
        self.layout_.addWidget(text_label("GPU BIOS Flasher","title"),0,Qt.AlignHCenter)
        self.layout_.addWidget(text_label(f"{__version__}   ·   Windows x64","eyebrow"),0,Qt.AlignHCenter)
        self.layout_.addSpacing(7)
        engines = QWidget()
        engines.setObjectName("group")
        row = QHBoxLayout(engines)
        row.setContentsMargins(20,12,20,12)
        row.setSpacing(9)
        row.addWidget(glyph("chip",20,ACCENT))
        row.addWidget(text_label("NVFlash 5.867 x64"))
        row.addSpacing(15)
        row.addWidget(glyph("chip",20,ACCENT))
        row.addWidget(text_label("AMDVBFlash 3.31"))
        self.layout_.addWidget(engines,0,Qt.AlignHCenter)
        self.layout_.addSpacing(5)
        note = text_label(self.t("Кандидат в релиз. Совместимость с оборудованием требует проверки на стенде.",
                                 "Release candidate. Hardware compatibility requires bench validation."),"muted",wrap=True)
        note.setAlignment(Qt.AlignCenter)
        self.layout_.addWidget(note)
        self.layout_.addWidget(text_label(self.t("Разработчик · NeoPC","Developer · NeoPC"),"fine"),0,Qt.AlignHCenter)
        self.layout_.addStretch()

    def dropped_rom(self,event):
        urls = event.mimeData().urls()
        if self.busy or not (event.possibleActions() & Qt.CopyAction) or len(urls) != 1 or not urls[0].isLocalFile():
            return None
        path = Path(urls[0].toLocalFile())
        if path.suffix.lower() in (".rom",".bin") and path.is_file():
            return path
        return None

    def highlight_drop(self,active):
        if self.drop_area:
            self.drop_area.setProperty("active",active)
            self.drop_area.style().unpolish(self.drop_area)
            self.drop_area.style().polish(self.drop_area)
            self.drop_area.update()

    def dragEnterEvent(self,event):
        if self.dropped_rom(event):
            self.highlight_drop(True)
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dragLeaveEvent(self,event):
        self.highlight_drop(False)
        event.accept()

    def dropEvent(self,event):
        self.highlight_drop(False)
        path = self.dropped_rom(event)
        if path:
            self.select_file(path)
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def closeEvent(self,event):
        if self.busy:
            event.ignore()
            note = self.t("Дождитесь завершения операции.","Wait for the current operation to finish.")
            self.status.setText(note)
            self.working.setText(note)
        else:
            event.accept()
