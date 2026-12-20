import importlib.util
import os
from pathlib import Path
import subprocess
import json
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("memory_report", SCRIPTS / "memory-report.py")
memory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(memory)


class MemoryReportTests(unittest.TestCase):
    def test_shared_pages_use_pss_and_unreadable_pss_stays_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 4096 kB\nMemAvailable: 3072 kB\n")
            for pid, name, pss in ((1, "cali-compositor", 100), (2, "cali-settingsd", None), (3, "unrelated", 10000)):
                entry = proc / str(pid)
                entry.mkdir()
                (entry / "cmdline").write_bytes(f"/usr/bin/{name}\0--example\0".encode())
                (entry / "status").write_text("VmRSS: 512 kB\n")
                if pss is not None:
                    (entry / "smaps_rollup").write_text(f"Pss: {pss} kB\n")
            report = memory.sample(proc)
            self.assertEqual(report["system_used_kib"], 1024)
            self.assertEqual(report["component_pss_kib"], 100)
            self.assertFalse(report["component_pss_complete"])
            self.assertEqual(len(report["processes"]), 2)
            self.assertIsNone(report["processes"][1]["pss_kib"])

    def test_no_components_is_not_a_successful_measurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 10 kB\nMemAvailable: 5 kB\n")
            self.assertFalse(memory.sample(proc)["component_pss_complete"])

    def test_tree_selection_includes_non_cali_helpers_and_excludes_unrelated(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 4096 kB\nMemAvailable: 3072 kB\n")
            for pid, parent, name in ((10, 1, "cali-compositor"), (11, 10, "helper"), (12, 11, "grandchild"), (20, 1, "cali-statusd")):
                entry = proc / str(pid)
                entry.mkdir()
                (entry / "cmdline").write_bytes(f"/bin/{name}\0".encode())
                (entry / "status").write_text(f"PPid: {parent}\nVmRSS: 500 kB\nVmHWM: 600 kB\n")
                (entry / "smaps_rollup").write_text("Pss: 100 kB\nPrivate_Clean: 10 kB\nPrivate_Dirty: 20 kB\nSwapPss: 0 kB\n")
            report = memory.sample(proc, roots=[10])
            self.assertEqual({row["pid"] for row in report["processes"]}, {10, 11, 12})
            self.assertEqual(report["component_pss_kib"], 300)
            self.assertTrue(report["roots_present"])
            self.assertEqual(report["processes"][0]["uss_kib"], 30)
            self.assertFalse(memory.sample(proc, roots=[999])["roots_present"])

    def test_nix_wrapped_name_is_recognized(self):
        self.assertEqual(memory.process_name(b"/nix/store/example/bin/.sookie-wrapped\0"), "sookie")

    def test_incomplete_summary_has_no_numeric_total(self):
        samples = [{"system_used_kib": 100, "component_pss_kib": 20,
                    "component_pss_complete": False, "compositor_present": True}]
        self.assertIsNone(memory.summarize(samples)["median_component_pss_kib"])

    def test_command_failure_is_reported_in_json(self):
        result = subprocess.run([sys.executable, str(SCRIPTS / "memory-report.py"), "--json", "--settle", "0.1",
                                 "--command", sys.executable, "-c", "raise SystemExit(7)"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        report = json.loads(result.stdout)
        self.assertFalse(report["measurement_valid"])
        self.assertIn("status 7", report["error"])

    def test_nonfinite_interval_is_rejected(self):
        result = subprocess.run([sys.executable, str(SCRIPTS / "memory-report.py"), "--interval", "nan"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("interval", result.stderr)


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("compare_memory", SCRIPTS / "compare-memory.py")
        cls.comparison = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.comparison)

    def report(self, pss=100):
        return {"schema_version": 2, "units": "KiB", "measurement_valid": True, "component_pss_complete": True,
                "median_component_pss_kib": pss, "median_system_used_kib": 500, "label": "headless",
                "selection": "process-tree", "environment": {"kernel": "test", "architecture": "test", "pid1_comm": "codex"},
                "samples": [{"system_total_kib": 1024}]}

    def test_reports_process_delta(self):
        self.assertEqual(self.comparison.compare(self.report(100), self.report(80))["component_pss_change_kib"], -20)

    def test_rejects_failed_or_mismatched_measurements(self):
        for changes in ({"measurement_valid": False}, {"label": "clean-login"},
                        {"environment": {"kernel": "different"}}, {"samples": []}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.comparison.compare(self.report(), dict(self.report(), **changes))

    def test_sandbox_cannot_claim_whole_login_comparison(self):
        report = dict(self.report(), label="clean-login", compositor_present_all_samples=True)
        with self.assertRaisesRegex(ValueError, "sandbox"):
            self.comparison.compare(report, report)


class SessionTests(unittest.TestCase):
    def run_session(self, supports_option, custom=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "args"
            compositor = root / "cali-compositor"
            compositor.write_text('#!/bin/sh\nif [ "$1" = --help ]; then\n echo "' +
                                  ('--xwayland-on-demand' if supports_option else '--wayland') +
                                  '"\n exit 0\nfi\nprintf "%s\\n" "$@" > "$TEST_LOG"\nexit 7\n')
            compositor.chmod(0o755)
            systemctl = root / "systemctl"
            systemctl.write_text("#!/bin/sh\nexit 0\n")
            systemctl.chmod(0o755)
            env = os.environ.copy()
            env.update(PATH=f"{root}:/usr/bin:/bin", DBUS_SESSION_BUS_ADDRESS="test", TEST_LOG=str(log))
            env.pop("CALI_SESSION_ARGS", None)
            if custom is not None:
                env["CALI_SESSION_ARGS"] = custom
            result = subprocess.run(["sh", str(SCRIPTS / "cali-session"), "--test-extra"], env=env)
            self.assertEqual(result.returncode, 7)
            return log.read_text().splitlines()

    def test_new_sookie_enables_lazy_xwayland(self):
        self.assertEqual(self.run_session(True), ["--wayland", "--display-server", "--xwayland-on-demand", "--test-extra"])

    def test_old_sookie_still_starts(self):
        self.assertNotIn("--xwayland-on-demand", self.run_session(False))

    def test_custom_arguments_preserved(self):
        self.assertEqual(self.run_session(True, "--wayland --headless --no-x11"),
                         ["--wayland", "--headless", "--no-x11", "--test-extra"])


class InstallTests(unittest.TestCase):
    def test_staged_install_supports_custom_prefix_without_host_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binaries = root / "bin"
            binaries.mkdir()
            for name in ("cali-compositor", "cali-settingsd", "cali-statusd", "cali-notifyd", "cali-extd", "calictl"):
                path = binaries / name
                path.write_text("#!/bin/sh\nexit 0\n")
                path.chmod(0o755)
            stage = root / "stage"
            subprocess.run(["make", "install", f"OUT={binaries}", "PREFIX=/opt/cali", f"DESTDIR={stage}"],
                           cwd=SCRIPTS.parent, check=True, stdout=subprocess.DEVNULL)
            self.assertTrue((stage / "opt/cali/bin/cali-session").is_file())
            desktop = stage / "opt/cali/share/wayland-sessions/cali.desktop"
            self.assertIn('Exec="/opt/cali/bin/cali-session"', desktop.read_text())
            self.assertIn('TryExec=/opt/cali/bin/cali-session', desktop.read_text())
            self.assertTrue((stage / "opt/cali/lib/systemd/user/cali-session.target").is_file())
            unit = stage / "opt/cali/lib/systemd/user/cali-extd.service"
            self.assertIn("PartOf=cali-session.target", unit.read_text())
            self.assertIn("ExecStart=/opt/cali/bin/cali-extd", unit.read_text())
            self.assertTrue((stage / "etc/pam.d/cali-lock").is_file())
            activation = stage / "opt/cali/share/dbus-1/services/org.calide.Extensions.service"
            self.assertEqual(activation.read_text().splitlines(), [
                "[D-BUS Service]", "Name=org.calide.Extensions", "Exec=/opt/cali/bin/cali-extd",
                "SystemdService=cali-extd.service",
            ])


class DistroPackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = SCRIPTS.parent

    def test_debian_calide_dep_is_provided_by_bundled_sookie_recipe(self):
        calide = (self.root / "packaging/debian/calide/debian/control").read_text()
        sookie = (self.root / "packaging/debian/sookie/debian/control").read_text()
        self.assertRegex(calide, r"(?m)^Package: calide$")
        self.assertRegex(sookie, r"(?m)^Package: sookie$")
        self.assertRegex(calide, r"(?m)^Depends:.*\bsookie\b")
        self.assertRegex(calide, r"(?m)^Architecture: amd64$")

    def test_debian_build_uses_verified_zig_bootstrap_not_distro_zig_version(self):
        control = (self.root / "packaging/debian/calide/debian/control").read_text()
        build_depends = control.split("Build-Depends:", 1)[1].split("Rules-Requires-Root:", 1)[0]
        self.assertNotRegex(build_depends, r"(?m)^\s*zig\b")
        self.assertIn("curl", build_depends)
        self.assertIn("xz-utils", build_depends)
        bootstrap = (self.root / "scripts/zig-bootstrap.sh").read_text()
        self.assertIn("sha256sum -c -", bootstrap)

    def test_arch_sookie_recipe_has_arch_build_tools(self):
        recipe = (self.root / "packaging/arch/sookie-git/PKGBUILD").read_text()
        makedepends = recipe.split("makedepends=(", 1)[1].split(")", 1)[0]
        self.assertIn("meson", makedepends)
        self.assertIn("ninja", makedepends)
        self.assertNotIn("glib2-devel", makedepends)


class ZigBootstrapTests(unittest.TestCase):
    def test_uses_host_zig_when_exact_required_version_is_installed(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool = Path(tmp) / "zig"
            tool.write_text("#!/bin/sh\nprintf '0.15.2\\n'\n")
            tool.chmod(0o755)
            env = dict(os.environ, PATH=f"{tmp}:/usr/bin:/bin")
            result = subprocess.run(
                [str(SCRIPTS / "zig-bootstrap.sh")], env=env, capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), tmp)


if __name__ == "__main__":
    unittest.main()
