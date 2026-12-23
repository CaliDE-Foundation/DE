"""Execute Sookie's actual Meson install definitions without compiling its C libraries."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

MESON = os.environ.get("CALI_TEST_MESON") or shutil.which("meson")
SOURCE = Path(__file__).resolve().parents[2] / "sookie"


@unittest.skipUnless(MESON and shutil.which("msgfmt"), "Meson and msgfmt are required")
class SookieInstallTests(unittest.TestCase):
    def install_plan(self, shared):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("data", "tools"):
                shutil.copytree(SOURCE / folder, root / folder)
            shutil.copyfile(SOURCE / "meson.options", root / "meson.options")
            (root / "meson.build").write_text('''project('sookie-install-test', 'c')
i18n = import('i18n')
have_devkit = false
have_bash_completion = false
bindir = get_option('prefix') / 'bin'
libexecdir = get_option('prefix') / 'libexec'
datadir = get_option('prefix') / 'share'
icondir = datadir / 'icons'
udev_dir = get_option('prefix') / 'lib/udev'
po_path = meson.current_source_dir() / 'po'
subdir('data')
subdir('tools')
''')
            result = subprocess.run([MESON, "setup", str(root / "build"), str(root),
                                     f"-Dshared_mutter_files={'true' if shared else 'false'}", "--prefix=/opt/cali"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return json.loads(subprocess.check_output([MESON, "introspect", "--installed", str(root / "build")], text=True))

    def test_coexistence_omits_mutter_files_but_keeps_sookie_rules(self):
        installed = set(self.install_plan(False).values())
        self.assertIn("/opt/cali/lib/udev/rules.d/61-sookie.rules", installed)
        self.assertFalse(any("gschema.xml" in path or path.endswith(("/gdctl", "/gnome-service-client")) for path in installed))

    def test_standalone_install_includes_schemas_and_tools(self):
        installed = set(self.install_plan(True).values())
        self.assertIn("/opt/cali/bin/gdctl", installed)
        self.assertIn("/opt/cali/bin/gnome-service-client", installed)
        self.assertIn("/opt/cali/share/glib-2.0/schemas/org.gnome.mutter.gschema.xml", installed)


if __name__ == "__main__":
    unittest.main()
