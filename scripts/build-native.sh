#!/usr/bin/env bash
# Development build against the host's libraries; installs only below out/.
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
python3 scripts/check-native.py
prefix="$root/out/native"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
export XDG_DATA_DIRS="$prefix/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
build_dir=sookie/_build-native
options=(--prefix="$prefix" --libdir=lib
        -Dudev_dir="$prefix/lib/udev" -Dtests=disabled -Dprofiler=false
        -Ddocs=false -Ddevkit="${CALI_NATIVE_DEVKIT:-disabled}" -Dbash_completion=false)
if [[ -f "$build_dir/meson-private/coredata.dat" ]]; then
  meson setup --reconfigure "$build_dir" "${options[@]}"
else
  meson setup "$build_dir" sookie "${options[@]}"
fi
meson compile -C sookie/_build-native -j "${JOBS:-2}"
meson install -C sookie/_build-native
# Meson installs schema XML; runtime GLib requires the compiled database.
glib-compile-schemas "$prefix/share/glib-2.0/schemas"
make SOOKIE_PC="$prefix/lib/pkgconfig" \
  ZIGFLAGS="-Dcpu=baseline -Doptimize=ReleaseSafe -Dsookie-lib-dir=$prefix/lib" \
  compositor-sookie services settings-app
printf 'Native build ready. Run with XDG_DATA_DIRS=%s/share:$XDG_DATA_DIRS out/bin/cali-compositor --wayland\n' "$prefix"
