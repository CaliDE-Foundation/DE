#!/usr/bin/env bash
# Run the native Sookie Devkit as a window inside the current Wayland desktop.
set -euo pipefail

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
prefix="$root/out/native"
bin="$prefix/bin"
if [[ ! -x $bin/cali-compositor ]]; then bin="$root/out/bin"; fi
host_wayland=${WAYLAND_DISPLAY:-wayland-0}
if [[ $host_wayland != /* ]]; then
  host_wayland="${XDG_RUNTIME_DIR:?XDG_RUNTIME_DIR is required}/$host_wayland"
fi
if [[ ! -S $host_wayland ]]; then
  echo "devkit-native: host Wayland socket not found: $host_wayland" >&2
  exit 1
fi
if ! "$bin/cali-compositor" --help 2>&1 | grep -q -- '--devkit'; then
  echo 'devkit-native: Sookie lacks Devkit support; run make native-devkit' >&2
  exit 1
fi
if [[ -n ${CALI_STYLE:-} ]]; then
  if ! "$bin/calictl" style list >/dev/null 2>&1; then
    echo 'devkit-native: calictl is too old for styles; run make native-devkit' >&2
    exit 1
  fi
  if ! "$bin/calictl" style list | grep -qx "$CALI_STYLE"; then
    echo "devkit-native: unknown style: $CALI_STYLE" >&2
    exit 1
  fi
fi

runtime=$(mktemp -d)
chmod 700 "$runtime"
trap 'rm -rf "$runtime"' EXIT
export XDG_RUNTIME_DIR="$runtime"
export XDG_CONFIG_HOME="$runtime/config"
export XDG_STATE_HOME="$runtime/state"
export XDG_CACHE_HOME="$runtime/cache"
export XDG_DATA_DIRS="$prefix/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
export GSETTINGS_SCHEMA_DIR="$prefix/share/glib-2.0/schemas"
export LD_LIBRARY_PATH="$prefix/lib:$prefix/lib/sookie-52:${LD_LIBRARY_PATH:-}"
export PATH="$bin:$PATH"
export WAYLAND_DISPLAY="$host_wayland"
export CALI_NO_AUTOSTART=1

dbus-run-session -- bash -c '
  pipewire >/dev/null 2>&1 & pipewire_pid=$!
  wireplumber >/dev/null 2>&1 & wireplumber_pid=$!
  trap "kill $pipewire_pid $wireplumber_pid 2>/dev/null || :" EXIT
  (
    for _ in {1..100}; do
      [[ -S $XDG_RUNTIME_DIR/wayland-0 ]] && break
      sleep 0.2
    done
    if [[ -n ${CALI_STYLE:-} ]]; then
      applied=0
      for _ in {1..50}; do
        if calictl style "$CALI_STYLE" >/dev/null 2>&1; then
          echo "devkit-native: applied $CALI_STYLE style"
          applied=1
          break
        fi
        sleep 0.2
      done
      if [[ $applied != 1 ]]; then
        echo "devkit-native: could not apply $CALI_STYLE style" >&2
      fi
    fi
    if [[ -n ${CALI_APP:-} ]]; then
      read -r -a app <<< "$CALI_APP"
      WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland "${app[@]}" &
    fi
  ) &
  cali-compositor --wayland --devkit --no-x11
'
