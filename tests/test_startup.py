import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from neopc.engines import DriverUnavailable
from neopc.startup import connect


class EngineStartupTests(unittest.TestCase):
    def run_connect(self, vendors, results):
        with patch("neopc.startup.verify"), patch("neopc.startup.Engine",side_effect=results) as probe, patch("neopc.startup.install_amd") as install:
            connected,errors = connect([SimpleNamespace(vendor=v) for v in vendors],lambda msg:None,Path("tools"))
            return connected,errors,probe.call_count,install.call_count

    def test_multiple_cards_one_engine_per_vendor(self):
        result = self.run_connect(["10DE","1002","1002","8086"],[Mock(),Mock()])
        self.assertEqual(set(result[0]),{"10DE","1002"})
        self.assertEqual(result[1:],({},2,0))

    def test_missing_driver_install_once_and_reprobe(self):
        engines,errors,probes,installs = self.run_connect(["1002"],[DriverUnavailable(),Mock()])
        self.assertIn("1002",engines)
        self.assertEqual((errors,probes,installs),({},2,1))

    def test_amd_still_unavailable(self):
        engines,errors,_,installs = self.run_connect(["1002"],[DriverUnavailable(),DriverUnavailable("driver missing")])
        self.assertFalse(engines)
        self.assertIn("1002",errors)
        self.assertEqual(installs,1)

    def test_nvidia_only(self):
        engines,errors,probes,installs = self.run_connect(["10DE"],[Mock()])
        self.assertEqual((set(engines),errors,probes,installs),({"10DE"},{},1,0))
