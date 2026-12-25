import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QEventLoop,QTimer,Qt,QPoint,QMimeData,QUrl
from PySide6.QtGui import QDragEnterEvent,QDropEvent,QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QCheckBox,QInputDialog,QLineEdit,QPushButton,QTreeWidget
from neopc.helptext import HELP
from neopc.gui import Window
from neopc.rom import digest
from fixtures import DEMO, FakeEngine, virtual_rom


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait(self):
        loop = QEventLoop()
        self.window.events.finished.connect(loop.quit)
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)
        timer.start(5000)
        loop.exec()
        self.window.events.finished.disconnect(loop.quit)
        self.assertFalse(self.window.busy)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        engine = FakeEngine(root)
        for mock in (patch("neopc.gui.prepare",return_value=root/"engines"),patch("neopc.gui.discover",return_value=[DEMO]),patch("neopc.gui.connect",return_value=({"10DE":engine},{}))):
            mock.start()
            self.addCleanup(mock.stop)
        self.window = Window(root)
        self.addCleanup(self.window.close)
        self.wait()

    def test_pages_and_languages(self):
        for language in (True,False):
            self.window.en = language
            self.window.menu(0)
            for i in range(self.window.nav.count()):
                self.window.nav.setCurrentIndex(i)
                self.assertTrue(self.window.title.text())

    def test_compact_window_keeps_tabs_and_expert_controls_in_view(self):
        w = self.window
        w.resize(760,480)
        w.show()
        for english in (True,False):
            w.en = english
            w.menu(0)
            for page in (0,1,2,3,4):
                w.menu(page)
                self.app.processEvents()
                self.assertLess(w.nav.tabRect(4).right(),w.nav.width())
                self.assertEqual(w.scroll.horizontalScrollBar().maximum(),0)
                if page == 0:
                    toggle = w.scroll.widget().findChild(QCheckBox)
                    toggle.click()
                    self.app.processEvents()
                    self.assertTrue(w.expert)
                    self.assertEqual(w.scroll.verticalScrollBar().maximum(),0)
                    toggle.click()

    def test_scrolling_over_closed_picker_cannot_change_gpu(self):
        from dataclasses import replace
        w = self.window
        second = replace(DEMO,instance="SECOND",bus=2)
        w.gpus.append(second)
        w.device.addItem(second.name,second.name)
        wheel = QWheelEvent(QPoint(10,10),QPoint(10,10),QPoint(),QPoint(0,-120),
                            Qt.NoButton,Qt.NoModifier,Qt.ScrollUpdate,False)
        self.app.sendEvent(w.device,wheel)
        self.assertEqual(w.gpu,DEMO)
        self.assertEqual(w.device.currentIndex(),0)

    def test_long_rom_filename_keeps_full_path_in_compact_mode(self):
        from neopc.widgets import FileName
        w = self.window
        w.resize(760,480)
        w.show()
        path = w.root/("длинное-название-"*6+".rom")
        path.write_bytes(virtual_rom())
        w.load_rom(path)
        self.wait()
        w.scroll.widget().findChild(QCheckBox).click()
        self.app.processEvents()
        title = w.scroll.widget().findChild(FileName)
        self.assertEqual(title.toolTip(),str(path))
        self.assertGreater(title.fontMetrics().horizontalAdvance(title.text()),title.width())
        self.assertEqual(w.scroll.verticalScrollBar().maximum(),0)

    def test_copy_hash_clear_and_log_do_not_change_the_rom(self):
        w = self.window
        w.show()
        path = w.root/"keep.rom"
        path.write_bytes(virtual_rom())
        w.load_rom(path)
        self.wait()
        panel = w.scroll.widget()
        buttons = {b.toolTip():b for b in panel.findChildren(QPushButton)}
        with patch("neopc.gui.QApplication.clipboard") as clipboard:
            buttons[HELP["copy_hash"][1]].click()
            clipboard.return_value.setText.assert_called_with(digest(virtual_rom()))
            buttons[HELP["clear_rom"][1]].click()
            self.assertIsNone(w.rom)
            self.assertEqual(w.rom_name,"")
            self.assertEqual(path.read_bytes(),virtual_rom())
            write = next(b for b in w.scroll.widget().findChildren(QPushButton) if b.text()=="Write and verify")
            self.assertFalse(write.isEnabled())
            w.log_toggle.click()
            self.assertTrue(w.live.isHidden())
            w.expand_log.click()
            self.assertFalse(w.live.isHidden())
            w.copy_log.click()
            clipboard.return_value.setText.assert_called_with(w.live.toPlainText())

    def test_drop_accepts_one_local_rom_without_moving_it(self):
        w = self.window
        path = w.root/"sample.BIN"
        path.write_bytes(virtual_rom())
        url = QUrl.fromLocalFile(str(path))
        mime = QMimeData()
        for urls in ([url,url],[QUrl("https://example.invalid/board.rom")],
                     [QUrl.fromLocalFile(str(w.root/"missing.rom"))],[QUrl.fromLocalFile(str(w.log_path))]):
            mime.setUrls(urls)
            event = QDropEvent(QPoint(1,1),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
            w.dropEvent(event)
            self.assertFalse(event.isAccepted())
        mime.setUrls([url])
        move = QDropEvent(QPoint(1,1),Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
        w.dropEvent(move)
        self.assertFalse(move.isAccepted())
        self.assertIsNone(w.rom)
        drag = QDragEnterEvent(QPoint(1,1),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
        w.dragEnterEvent(drag)
        self.assertTrue(drag.isAccepted())
        self.assertTrue(w.drop_area.property("active"))
        drop = QDropEvent(QPoint(1,1),Qt.CopyAction|Qt.MoveAction,mime,Qt.LeftButton,Qt.NoModifier)
        with patch.object(w.engine,"write") as write:
            w.dropEvent(drop)
            self.assertTrue(drop.isAccepted())
            self.assertEqual(drop.dropAction(),Qt.CopyAction)
            self.wait()
            self.assertEqual(w.rom,path.read_bytes())
            write.assert_not_called()

    def test_library_filter_reset_and_file_shortcuts(self):
        w = self.window
        folder = w.root/"vbios"/"nvidia"
        folder.mkdir(parents=True)
        path = folder/"board.rom"
        path.write_bytes(virtual_rom())
        (folder/"unknown.bin").write_bytes(b"unparsed")
        w.show()
        w.nav.setCurrentIndex(2)
        self.wait()
        self.app.processEvents()
        panel = w.scroll.widget()
        search = panel.findChild(QLineEdit,"search")
        table = panel.findChild(QTreeWidget)
        panel.findChild(QCheckBox).click()
        self.assertEqual(table.topLevelItemCount(),1)
        search.setText("missing")
        self.assertEqual(table.topLevelItemCount(),0)
        QTest.keyClick(w,Qt.Key_F,Qt.ControlModifier)
        self.assertEqual(search.selectedText(),"missing")
        next(b for b in panel.findChildren(QPushButton) if b.text()=="Reset filters").click()
        self.assertFalse(search.text())
        self.assertEqual(table.topLevelItemCount(),2)
        with patch("neopc.gui.QDesktopServices.openUrl",return_value=True) as open_url:
            w.folder_button.click()
            self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()),w.root/"vbios")
        with patch.object(w,"choose",return_value=str(path)),patch.object(w.engine,"write") as write:
            QTest.keyClick(w,Qt.Key_O,Qt.ControlModifier)
            self.assertTrue(w.busy)
            self.wait()
            self.assertEqual(w.nav.currentIndex(),0)
            self.assertEqual(w.rom,virtual_rom())
            write.assert_not_called()

    def test_gui_flash(self):
        from PySide6.QtWidgets import QDialog,QPushButton,QTreeWidget
        w = self.window
        w.nav.setCurrentIndex(0)
        data = virtual_rom(2)
        with patch.object(QInputDialog,"getText",return_value=(w.gpu.address+" "+digest(data)[:8],True)):
            w.confirm(data,"test.rom")
        self.assertFalse(w.close())
        self.wait()
        self.assertFalse(w.engine.protected(0))
        self.assertEqual(w.engine.eeprom.read_bytes(),data)
        self.assertIn("WRITE VERIFIED",w.log_path.read_text("utf8"))
        w.nav.setCurrentIndex(1)
        def verify_history(dialog):
            item = dialog.findChild(QTreeWidget).topLevelItem(0)
            self.assertEqual(item.text(2),"Verified")
            show_backup = next(button for button in dialog.findChildren(QPushButton) if button.text()=="Show backup")
            self.assertTrue(show_backup.isEnabled())
            return QDialog.Accepted
        with patch.object(QDialog,"exec",verify_history):
            w.show_flash_history()
        self.assertEqual(w.backup_choice.parent,w.root/"backups")

    def test_expert_mouse_click_keeps_checkbox_alive(self):
        w = self.window
        w.show()
        for engine in (w.engine,None):
            w.engine = engine
            w.page(0)
            self.app.processEvents()
            panel = w.scroll.widget()
            toggle = panel.findChildren(QCheckBox)[0]
            arguments = panel.findChild(QLineEdit)
            for enabled in (True,False,True,False):
                QTest.mouseClick(toggle,Qt.LeftButton,pos=QPoint(8,toggle.height()//2))
                self.app.processEvents()
                self.assertIs(panel,w.scroll.widget())
                self.assertEqual(w.expert,enabled)
                self.assertEqual(arguments.isVisible(),enabled)

    def test_flash_picker_rejects_malformed_rom(self):
        w = self.window
        self.assertTrue(w.en)
        self.assertEqual(w.nav.count(),5)
        path = w.root/"test.rom"
        path.write_bytes(virtual_rom())
        with patch.object(w,"choose",return_value=str(path)):
            w.pick_rom()
        self.wait()
        self.assertEqual(w.rom,virtual_rom())
        path.write_bytes(b"broken")
        w.load_rom(path)
        self.wait()
        self.assertIsNone(w.rom)

    def test_library_lists_all_ranks_and_selects_search_result(self):
        from PySide6.QtGui import QPalette
        from PySide6.QtWidgets import QLabel,QTreeWidget,QPushButton
        w = self.window
        root = w.root/"vbios"
        target = root/"amd"/"partner"/"RX9060XT.rom"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"unknown format")
        verified = root/"nvidia"/"board.bin"
        verified.parent.mkdir()
        w.ops().backup(w.gpu,verified)
        w.nav.setCurrentIndex(2)
        self.wait()
        panel = w.scroll.widget()
        rows = panel.findChild(QTreeWidget)
        self.assertEqual(rows.topLevelItemCount(),3)
        verified_row = rows.findItems("board.bin",Qt.MatchExactly,0)[0]
        rows.setCurrentItem(verified_row)
        badge = rows.itemWidget(verified_row,2).findChild(QLabel,"verifiedBios")
        badge.ensurePolished()
        self.assertEqual(badge.text(),"Original Backup")
        self.assertEqual(badge.palette().color(QPalette.WindowText).name(),"#79ed99")
        panel.findChild(QLineEdit).setText("rx 9060 xt")
        self.assertEqual(rows.topLevelItemCount(),1)
        self.assertIsNone(rows.itemWidget(rows.topLevelItem(0),2))
        rows.setCurrentItem(rows.topLevelItem(0))
        self.assertTrue(any("Invalid option ROM header" in label.text() for label in panel.findChildren(QLabel)))
        self.assertTrue(any(digest(target.read_bytes()) in label.text() for label in panel.findChildren(QLabel)))
        w.nav.setCurrentIndex(1)
        w.nav.setCurrentIndex(2)
        self.wait()
        panel = w.scroll.widget()
        self.assertEqual(panel.findChild(QLineEdit).text(),"rx 9060 xt")
        self.assertEqual(panel.findChild(QTreeWidget).currentItem().text(0),target.name)
        next(b for b in panel.findChildren(QPushButton) if b.text()=="Select for flashing").click()
        self.wait()
        self.assertEqual(w.nav.currentIndex(),0)
        self.assertEqual(w.rom_name,str(target))
        self.assertIsNone(w.rom)
        self.assertTrue(w.rom_error)

    def test_backup_table_filter_and_verified_badge(self):
        from PySide6.QtWidgets import QLabel,QTreeWidget,QPushButton
        w = self.window
        path = w.ops().backup(w.gpu)
        w.nav.setCurrentIndex(1)
        panel = w.scroll.widget()
        tree = panel.findChild(QTreeWidget)
        cell = tree.itemWidget(tree.topLevelItem(0),3)
        self.assertEqual(cell.findChild(QLabel,"verifiedBios").text(),"Original Backup")
        self.assertGreaterEqual(tree.columnWidth(3),cell.sizeHint().width())
        self.assertEqual(tree.currentItem().text(0),path.name)
        search = panel.findChild(QLineEdit)
        search.setText("absent")
        export = next(b for b in panel.findChildren(QPushButton) if b.text()=="Export ROM")
        self.assertFalse(export.isEnabled())
        search.clear()
        self.assertTrue(export.isEnabled())

    def test_comparison_uses_verified_backup_and_no_engine_commands(self):
        from PySide6.QtWidgets import QDialog,QLabel,QTreeWidget
        w = self.window
        path = w.ops().backup(w.gpu)
        w.load_rom(path)
        self.wait()
        def verify_dialog(dialog):
            self.assertTrue(any("byte-for-byte identical" in label.text() for label in dialog.findChildren(QLabel)))
            table = dialog.findChild(QTreeWidget)
            self.assertEqual(table.topLevelItem(2).text(1),"10DE:F001")
            return QDialog.Rejected
        with patch.object(QDialog,"exec",verify_dialog),patch.object(w.engine,"read") as read:
            w.compare_rom()
            read.assert_not_called()
    def test_automatic_target_and_tooltips(self):
        from dataclasses import replace
        from PySide6.QtWidgets import QPushButton
        w = self.window
        other = replace(DEMO,instance="PCI/Intel",vendor="8086",bus=2)
        w.gpu = None
        with patch("neopc.gui.discover",return_value=[other,DEMO]):
            w.refresh()
            self.wait()
        self.assertEqual(w.device.currentIndex(),1)
        self.assertEqual(w.engine.family,"nv")
        w.device.setCurrentIndex(0)
        self.assertIsNone(w.engine)
        for english in (True,False):
            w.en = english
            w.menu(0)
            for index in range(w.nav.count()):
                w.nav.setCurrentIndex(index)
                self.assertTrue(w.nav.tabToolTip(index))
                for button in w.scroll.widget().findChildren(QPushButton):
                    self.assertTrue(button.toolTip(),button.text())
    def test_cancel_backup_or_write_performs_no_eeprom_operation(self):
        w=self.window
        with patch("neopc.gui.QFileDialog.getSaveFileName",return_value=("","")),patch.object(w.engine,"read") as read:
            w.backup()
            read.assert_not_called()
        with patch.object(QInputDialog,"getText",return_value=("",False)),patch.object(w.engine,"write") as write:
            w.confirm(virtual_rom(),"test.rom")
            write.assert_not_called()
