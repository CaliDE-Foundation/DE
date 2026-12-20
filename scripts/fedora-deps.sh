#!/usr/bin/env bash
# Installs everything needed to build and run CaliDE with Sookie on Fedora 45.
# Used by scripts/Containerfile (make container) and by GitHub Actions.
set -euo pipefail

ZIG_VERSION=0.13.0
ZIG_SHA256=d45312e61ebcc48032b77bc4cf7fd6915c11fa16e4aad116b66c9468211230ea

# mutter-devel pulls in the development files for every library Sookie links
# against (GLib, Clutter's deps, Wayland, libinput, ...). Sookie replaces
# Mutter's own files when its tarball is extracted over /.
dnf install -y --setopt=install_weak_deps=False \
  mutter-devel \
  cargo rust golang gcc \
  make curl tar xz git findutils \
  dbus-daemon dbus-tools

if [ "$(/opt/zig/zig version 2>/dev/null || true)" != "$ZIG_VERSION" ]; then
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  archive="$tmp/zig-linux-x86_64-${ZIG_VERSION}.tar.xz"
  curl -fL --retry 3 -o "$archive" \
    "https://ziglang.org/download/${ZIG_VERSION}/zig-linux-x86_64-${ZIG_VERSION}.tar.xz"
  printf '%s  %s\n' "$ZIG_SHA256" "$archive" | sha256sum -c -
  tar -C "$tmp" -xJf "$archive"
  rm -rf /opt/zig
  mv "$tmp/zig-linux-x86_64-${ZIG_VERSION}" /opt/zig
  trap - EXIT
  rm -rf "$tmp"
fi
ln -sf /opt/zig/zig /usr/local/bin/zig

dnf clean all
zig version

# Desktop pieces for `make devkit`: the devkit window (GTK4, libadwaita),
# PipeWire for its picture, Mesa for rendering, a test app, and the GTK4 /
# libadwaita headers for building Cali Settings.
if [ "${1:-}" = "--desktop" ]; then
  dnf install -y --setopt=install_weak_deps=False \
    gtk4 libadwaita libei pipewire wireplumber \
    mesa-dri-drivers mesa-libEGL mesa-vulkan-drivers \
    adwaita-sans-fonts adwaita-icon-theme gnome-text-editor \
    alacritty wayland-utils waybar \
    gtk4-devel libadwaita-devel \
    xdg-desktop-portal xdg-desktop-portal-gnome xdg-desktop-portal-gtk dconf \
    python3-gobject
  dnf clean all
fi
