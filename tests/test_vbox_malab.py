import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vbox_malab.cli import main as cli_main  # noqa: E402
from vbox_malab.config import ConfigError, LabConfig  # noqa: E402
from vbox_malab.runner import LabRunner, sha256_file  # noqa: E402
from vbox_malab.vbox import VBoxError, VBoxManage  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_defaults_and_paths(self):
        cfg = LabConfig(vm_name="SF-Lab")
        self.assertEqual(cfg.guest_sample_path(), "C:\\lab\\in\\sample.exe")
        self.assertEqual(cfg.resolved_run_exe(), "C:\\lab\\in\\sample.exe")
        self.assertEqual(cfg.guest_artifact_path("r.txt"), "C:\\lab\\out\\r.txt")

    def test_placeholders(self):
        cfg = LabConfig(
            vm_name="vm",
            run_exe="cmd.exe",
            run_args=["/c", "run.bat", "{sample}", "{out}"],
            guest_out="D:\\o",
        )
        args = cfg.resolved_run_args()
        self.assertEqual(args, ["/c", "run.bat", "C:\\lab\\in\\sample.exe", "D:\\o"])

    def test_validation(self):
        with self.assertRaises(ConfigError):
            LabConfig.from_dict({})
        with self.assertRaises(ConfigError):
            LabConfig.from_dict({"vm_name": "vm", "nope": 1})
        with self.assertRaises(ConfigError):
            LabConfig(vm_name="", snapshot="s").validate()
        with self.assertRaises(ConfigError):
            LabConfig(vm_name="vm", run_timeout=0).validate()

    def test_password_env(self):
        os.environ["VBOX_MALAB_TEST_PW"] = "secret"
        try:
            cfg = LabConfig(vm_name="vm", password_env="VBOX_MALAB_TEST_PW")
            self.assertEqual(cfg.password(), "secret")
            with self.assertRaises(ConfigError):
                LabConfig(vm_name="vm", password_env="VBOX_MALAB_NOT_SET_XYZ").password()
        finally:
            del os.environ["VBOX_MALAB_TEST_PW"]


class TestVBoxManage(unittest.TestCase):
    def test_dry_run_records(self):
        vb = VBoxManage(dry_run=True)
        vb.restore_snapshot("vm", "clean")
        self.assertEqual(len(vb.history), 1)
        self.assertEqual(vb.history[0].argv[1:], ["snapshot", "vm", "restore", "clean"])

    def test_list_vms_and_snapshots(self):
        outputs = {
            ("list", "vms"): '"SF-Lab" {4c2b7a1e-0000-0000-0000-000000000000}\n',
            ("snapshot", "SF-Lab", "list", "--machinereadable"): 'SnapshotName="clean"\nSnapshotUUID="abc"\n',
            ("--version",): "6.1.50\n",
        }

        def runner(argv):
            return 0, outputs.get(tuple(argv[1:]), ""), ""

        vb = VBoxManage(runner=runner)
        self.assertEqual(vb.version(), "6.1.50")
        self.assertEqual(vb.list_vms(), ["SF-Lab"])
        self.assertEqual(vb.list_snapshots("SF-Lab"), ["clean"])

    def test_error_raises(self):
        vb = VBoxManage(runner=lambda argv: (1, "", "boom"))
        with self.assertRaises(VBoxError) as ctx:
            vb.restore_snapshot("vm", "clean")
        self.assertIn("boom", str(ctx.exception))


class TestRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vbx_")
        self.sample = os.path.join(self.tmp, "sample.exe")
        with open(self.sample, "wb") as fh:
            fh.write(b"MZ" + b"\x00" * 62)
        os.environ["VBOX_MALAB_TEST_PW"] = "pw"
        self.cfg = LabConfig(
            vm_name="SF-Lab",
            snapshot="clean",
            password_env="VBOX_MALAB_TEST_PW",
            guest_artifacts=["result.txt"],
            run_args=["/c", "{sample}"],
        )

    def tearDown(self):
        os.environ.pop("VBOX_MALAB_TEST_PW", None)

    def test_sha256_file(self):
        self.assertEqual(len(sha256_file(self.sample)), 64)

    def test_plan(self):
        runner = LabRunner(self.cfg, VBoxManage(dry_run=True))
        plan = runner.plan(self.sample)
        self.assertEqual(plan[0][1:], ["snapshot", "SF-Lab", "restore", "clean"])
        self.assertEqual(plan[1][1:], ["startvm", "SF-Lab", "--type", "headless"])
        self.assertEqual(plan[-2][1:], ["controlvm", "SF-Lab", "poweroff"])
        self.assertEqual(plan[-1][1:], ["snapshot", "SF-Lab", "restore", "clean"])
        self.assertTrue(any("copyto" in argv for argv in plan))

    def test_run_success(self):
        calls = []

        def fake(argv):
            calls.append(argv)
            if "copyfrom" in argv:
                host = argv[5]
                with open(host, "w", encoding="utf-8") as fh:
                    fh.write("collected")
            return 0, "", ""

        out = os.path.join(self.tmp, "out")
        runner = LabRunner(self.cfg, VBoxManage(runner=fake))
        report = runner.run(self.sample, out)
        self.assertTrue(report["ok"])
        names = [s["name"] for s in report["steps"]]
        self.assertIn("guest-ready", names)
        self.assertIn("collect:result.txt", names)
        self.assertEqual(report["artifacts"][0]["name"], "result.txt")
        self.assertEqual(len(report["artifacts"][0]["sha256"]), 64)
        self.assertTrue(os.path.isfile(os.path.join(out, "report.json")))
        self.assertEqual(report["sample"]["size"], 64)
        self.assertTrue(any("guestcontrol" in c and "stat" in c for c in calls))

    def test_run_failure_still_cleans_up(self):
        calls = []

        def fake(argv):
            calls.append(argv)
            if argv[1] == "startvm":
                return 1, "", "start failed"
            return 0, "", ""

        runner = LabRunner(self.cfg, VBoxManage(runner=fake))
        report = runner.run(self.sample, os.path.join(self.tmp, "out"))
        self.assertFalse(report["ok"])
        self.assertTrue(any("controlvm" in c and "poweroff" in c for c in calls))
        self.assertTrue(any(s["name"] == "cleanup" for s in report["steps"]))

    def test_doctor(self):
        def fake(argv):
            if argv[1:] == ["--version"]:
                return 0, "6.1.50\n", ""
            if argv[1:3] == ["list", "vms"]:
                return 0, '"SF-Lab" {0000}\n', ""
            if "snapshot" in argv and "list" in argv:
                return 0, 'SnapshotName="clean"\n', ""
            return 0, "", ""

        runner = LabRunner(self.cfg, VBoxManage(runner=fake))
        result = runner.doctor()
        self.assertTrue(result["ok"])
        self.assertEqual([c["name"] for c in result["checks"]], ["vboxmanage", "vm", "snapshot", "password"])


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="vbx_cli_")
        self.sample = os.path.join(self.tmp, "sample.exe")
        with open(self.sample, "wb") as fh:
            fh.write(b"MZ")
        self.cfg_path = os.path.join(self.tmp, "lab.json")
        with open(self.cfg_path, "w", encoding="utf-8") as fh:
            json.dump({"vm_name": "SF-Lab"}, fh)

    def test_plan_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["plan", "--config", self.cfg_path, "--sample", self.sample, "--json"])
        self.assertEqual(rc, 0)
        plan = json.loads(buf.getvalue())
        self.assertTrue(any("copyto" in argv for argv in plan))

    def test_missing_config(self):
        self.assertEqual(cli_main(["plan", "--config", os.path.join(self.tmp, "nope.json"), "--sample", self.sample]), 2)


if __name__ == "__main__":
    unittest.main()
