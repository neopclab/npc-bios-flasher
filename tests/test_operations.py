import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fixtures import DEMO
from fixtures import FakeEngine
from neopc.operations import Operations, flash_history, hardware_lock
from neopc.rom import digest
from fixtures import virtual_rom


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sim = FakeEngine(self.root)
        self.logs = []
        self.ops = Operations(self.root,lambda:[DEMO],self.sim,self.logs.append)
        self.data = virtual_rom(2)

    def flash(self):
        return self.ops.flash(DEMO,self.data,digest(self.data),True,manage_protection=True)

    def test_flash_restore(self):
        backup = self.flash()
        self.assertEqual(self.sim.eeprom.read_bytes(), self.data)
        old = self.ops.verify_backup(DEMO,backup)
        self.ops.flash(DEMO,old,digest(old),True,manage_protection=True)
        self.assertEqual(self.sim.eeprom.read_bytes(), virtual_rom())
        records = flash_history(self.root)
        self.assertEqual([record["status"] for record in records],["verified","verified"])
        self.assertEqual(records[1]["backup_path"],backup)
        self.assertEqual(records[1]["candidate_sha256"],digest(self.data))

    def test_corrupt_backup(self):
        backup = self.ops.backup(DEMO)
        backup.write_bytes(self.data)
        with self.assertRaises(ValueError):
            self.ops.verify_backup(DEMO,backup)

    def test_rebind(self):
        self.ops.inventory = Mock(side_effect=[[DEMO],[]])
        with self.assertRaises(RuntimeError):
            self.flash()
        self.assertFalse(self.sim.eeprom.exists())

    def test_unknown_no_retry(self):
        self.sim.write = Mock()
        with self.assertRaisesRegex(RuntimeError,"unverified"):
            self.flash()
        self.sim.write.assert_called_once()
        self.assertIn("UNKNOWN", self.logs[-1])
        self.assertEqual(len(list((self.root/"unverified").glob("*.json"))),1)
        self.assertTrue(self.sim.protected(0))
        record, = flash_history(self.root)
        self.assertEqual(record["status"],"unverified")
        self.assertTrue(record["backup_path"].is_file())
        self.assertIn("readback mismatch",record["error"])

    def test_lock(self):
        with hardware_lock(), self.assertRaises(RuntimeError):
            self.ops.backup(DEMO)
