#!/usr/bin/env python3
"""Report native build prerequisites without installing or changing the host."""
import argparse
import re
import shutil
import subprocess
from pathlib import Path

# Variable names refer to Sookie's meson.build, so version requirements do
# not silently diverge when Sookie updates. Meson remains the final check.
REQUIREMENTS = {
    "glib-2.0": "glib", "gtk4": "gtk4", "gsettings-desktop-schemas": "gsettings_desktop_schemas",
    "wayland-server": "wayland_server", "wayland-protocols": "wayland_protocols",
    "libinput": "libinput", "libdrm": "libdrm", "gbm": "gbm",
    "libei-1.0": "libei", "libeis-1.0": "libei", "libdisplay-info": "libdisplay_info",
    "libpipewire-0.3": "libpipewire", "graphene-gobject-1.0": "graphene",
    "cairo": "cairo", "pango": "pango", "pixman-1": "pixman",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sookie", type=Path, default=Path(__file__).resolve().parents[1] / "sookie")
    parser.add_argument("--docs", action="store_true", help="also check the optional Sookie man-page tool")
    args = parser.parse_args()
    source = args.sookie / "meson.build"
    if not source.is_file():
        parser.error("Sookie sources missing; run git submodule update --init --recursive")
    requirements = dict(re.findall(r"^(\w+)_req\s*=\s*'([^']+)'", source.read_text(), re.M))
    failures = []
    for tool in ("cc", "make", "pkg-config", "meson", "ninja", "cargo", "rustc", "go", "zig", "glib-compile-schemas", "msgfmt"):
        if not shutil.which(tool):
            failures.append(f"missing build tool: {tool}")
    if args.docs and not (shutil.which("rst2man") or shutil.which("rst2man.py")):
        failures.append("missing build tool: rst2man (python-docutils)")
    for tool, minimum, exact in (("zig", (0, 15, 2), True), ("meson", (1, 5, 0), False), ("rustc", (1, 82, 0), False)):
        if not shutil.which(tool):
            continue
        flag = "version" if tool == "zig" else "--version"
        try:
            output = subprocess.check_output([tool, flag], text=True, stderr=subprocess.STDOUT).strip()
        except (OSError, subprocess.CalledProcessError):
            failures.append(f"unable to run {tool} {flag}")
            continue
        found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", output)
        version = tuple(int(part or 0) for part in found.groups()) if found else None
        if version is None or (version != minimum if exact else version < minimum):
            requirement = ".".join(map(str, minimum))
            failures.append(f"{tool} {'exactly' if exact else '>='} {requirement} required; found {output}")
    if shutil.which("pkg-config"):
        for package, variable in REQUIREMENTS.items():
            requirement = requirements[variable]
            if subprocess.run(["pkg-config", "--exists", f"{package} {requirement}"], check=False).returncode:
                failures.append(f"missing/too old: {package} {requirement}")
        for package, requirement in (("libadwaita-1", ">= 1.6"), ("atk-bridge-2.0", ">= 0")):
            if subprocess.run(["pkg-config", "--exists", f"{package} {requirement}"], check=False).returncode:
                failures.append(f"missing/too old: {package} {requirement}")
    print("Native build prerequisites (Meson will check the complete dependency set):")
    for failure in failures:
        print(f"  FAIL {failure}")
    if failures:
        print("Install native development packages or use the Nix expression in packaging/nix.")
        print("Fedora binary tarballs are not portable substitutes for native libraries.")
        return 1
    print("  OK initial checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
