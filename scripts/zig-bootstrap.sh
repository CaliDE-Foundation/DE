#!/usr/bin/env bash
# Use Zig 0.15.2 without changing the host's package state.
set -euo pipefail
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
version=0.15.2
archive="zig-x86_64-linux-${version}.tar.xz"
url="https://ziglang.org/download/${version}/${archive}"
sha256=02aa270f183da276e5b5920b1dac44a63f1a49e55050ebde3aecc9eb82f93239

if command -v zig >/dev/null 2>&1; then
  found=$(zig version 2>/dev/null || true)
  if [[ "$found" == "$version" ]]; then
    dirname "$(command -v zig)"
    exit 0
  fi
  printf 'zig-bootstrap: found Zig %s; using the required %s build instead\n' "${found:-unknown}" "$version" >&2
fi

zig_dir="$root/out/tools/zig-${version}"
if [[ -x "$zig_dir/zig" ]]; then
  found=$("$zig_dir/zig" version 2>/dev/null || true)
  [[ "$found" == "$version" ]] || { printf 'zig-bootstrap: cached Zig is invalid: %s\n' "$zig_dir/zig" >&2; exit 1; }
  printf '%s\n' "$zig_dir"
  exit 0
fi

[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || {
  printf 'zig-bootstrap: automatic download supports Linux x86_64; install Zig %s manually on this host\n' "$version" >&2
  exit 1
}
command -v curl >/dev/null 2>&1 || { printf 'zig-bootstrap: curl is required to download Zig %s\n' "$version" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { printf 'zig-bootstrap: tar is required to unpack Zig %s\n' "$version" >&2; exit 1; }
command -v xz >/dev/null 2>&1 || { printf 'zig-bootstrap: xz is required to unpack Zig %s\n' "$version" >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { printf 'zig-bootstrap: sha256sum is required to verify Zig\n' >&2; exit 1; }

mkdir -p "$root/out/tools"
tmp=$(mktemp -d "$root/out/tools/.zig-${version}.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
printf 'zig-bootstrap: downloading Zig %s into out/tools\n' "$version" >&2
curl -fL --retry 3 -o "$tmp/$archive" "$url"
printf '%s  %s\n' "$sha256" "$tmp/$archive" | sha256sum -c -
tar -C "$tmp" -xJf "$tmp/$archive"
mv "$tmp/zig-x86_64-linux-${version}" "$zig_dir"
"$zig_dir/zig" version
printf '%s\n' "$zig_dir"
