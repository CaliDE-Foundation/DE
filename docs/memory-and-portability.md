# Memory and distro portability work

The target is approximately **0.7–0.9 GB whole-system idle memory** after a
clean Cali login. This is a target, not a measured result or a minimum RAM
requirement. The quoted GNOME/Xfce numbers are comparison goals supplied by
the project owner; they are not a baseline measurement of this checkout.

## Memory changes

- Desktop, overview and lock-screen background actors now share one
  `MetaBackground`. Actors keep independent culling state, while Sookie's
  per-monitor wallpaper render targets are shared. A weak pointer lets the
  last actor release the cache. This chiefly helps image wallpapers and
  multiple simultaneously visible shell surfaces; the built-in gradient
  already uses a tiny texture.
- Media artwork and other UI image previews now upload at their displayed
  size times the existing 2x render scale. Wallpapers keep their 4096-pixel
  side limit. For example, retaining a 320x320 RGBA preview needs about
  0.39 MiB of pixel storage, versus 64 MiB for a 4096x4096 image, before
  driver overhead. Decoding still temporarily uses the full source image.
- Sookie accepts `--xwayland-on-demand`. Cali's login launcher detects support
  and enables it for its default session. Older Sookie builds retain their
  previous arguments. Explicit `CALI_SESSION_ARGS` replaces these defaults.
  X11 clients can still start Xwayland when needed. Other shells retain
  Sookie's existing default policy.
- `cali-extd` no longer stays resident in a clean session when no extensions
  are enabled. Enabled extensions still start at login; D-Bus activation
  starts the manager when the Extensions page or `calictl` first requests it.
  The systemd user service is bound to `cali-session.target` so it stops at
  logout. This avoids one idle Go service on the default setup; the byte
  saving has not yet been measured.
- PAM's library reference is released after each authentication attempt,
  including failure paths after the library opens.

## Measure on a real login

Close applications and wait 60 seconds after login. From that login's
terminal, run the reporter from the working tree:

```sh
python3 scripts/memory-report.py --label clean-login --require-compositor \
  --samples 15 --interval 2 --output idle-before.json
```

After rebuilding and logging back into Cali under the same conditions:

```sh
python3 scripts/memory-report.py --label clean-login --require-compositor \
  --samples 15 --interval 2 --output idle-after.json
python3 scripts/compare-memory.py idle-before.json idle-after.json
```

The reporter measures real process mappings from `/proc/PID/smaps_rollup`,
not estimates from executable sizes. It records per-process RSS, high-water
RSS, proportional set size (PSS), unique set size (USS), proportional swap,
and median/max sampled PSS totals. PSS divides shared pages among their
users; summing RSS would count shared mappings more than once. Per-process
high-water RSS is distinct from the maximum of the sampled PSS totals.
The JSON also records swap use, kernel/architecture, PID 1's name, process
visibility and the sampling timeline.

The script exits with status 2 and marks the report invalid if it finds no
Cali/Sookie compositor in named-component mode, a requested process exits,
or PSS is unavailable. Incomplete component totals are `null`, not zero.
It recognizes Nix's wrapped executable names. The comparator rejects failed
reports, different kernels, different RAM totals, different selection modes
and different labels; sandbox reports cannot establish clean-login usage.
Matching metadata alone does not establish identical test conditions.

For a specific existing compositor and all its current descendants:

```sh
python3 scripts/memory-report.py --pid COMPOSITOR_PID --label nested \
  --require-compositor --samples 15 --output components.json
```

Replace `COMPOSITOR_PID` with its numeric PID. The named-component default
covers Cali, Sookie, Xwayland and common portal backends; it is not the
entire session. Tree mode includes helpers with other names, but processes
that detach and reparent outside that tree are excluded. Permissions and
PID namespaces restrict which processes can be observed.

For a disposable, automatically stopped headless benchmark after building:

```sh
make memory-headless
```

A manually dispatched GitHub Actions workflow is available at
`.github/workflows/headless-memory.yml`. It builds against the Fedora Sookie
nightly artifact and uploads the JSON process-tree report plus the exact
Sookie commit. This is a repeatable hosted headless compositor measurement;
it does not include a full desktop session or establish whole-system idle
RAM. The workflow has not run until its source change is pushed and dispatched.

This starts a separate D-Bus session and a 1280x720 headless compositor,
warms it up for 10 seconds, collects 15 samples, and saves
`out/reports/headless.json`. It measures the launched process tree without
changing the active desktop. You can use `--command` directly for other
disposable configurations; the reporter stops that command's process group
when finished and sends its output to stderr. Existing `--pid` targets
are never stopped.

Only **whole-system memory after a clean login** can be compared with the
0.7–0.9 GB goal. That figure uses `MemTotal - MemAvailable` and includes
kernel memory and other system services. Nested/headless component PSS
cannot establish a whole-login total. GPU allocations are not fully
represented by process PSS. This sandbox sees only its own tool processes,
even though `/proc/meminfo` shows host memory; its system totals are not
Cali measurements.

Repeat tests on the same hardware, kernel, display manager, resolution,
monitor count and enabled services. Also measure after opening/closing the
overview 20 times, changing wallpaper, media controls with large artwork,
monitor hotplug, locking/unlocking, and launching an X11 app. Investigate
retained growth after returning to idle. Verify independent background
culling, image-to-gradient switching and wallpaper changes while locked.

### Calibration performed locally

A disposable Python process retaining 32 MiB of allocated memory measured
37.25 MiB median PSS. Raising the allocation to 96 MiB measured 101.26 MiB.
The measured difference was **64.01 MiB**, versus the expected 64 MiB.
Both runs used five samples, a 0.2-second warm-up and a 0.1-second interval.
Their JSON files are in `out/reports/calibration-32mib.json` and
`out/reports/calibration-96mib.json`. This checks the measurement mechanism;
it is not a Cali RAM result.

## Native source builds: Arch, Ubuntu/Debian, Fedora and other Linux distros

Build Sookie against the target system's libraries. The Fedora release
archive is a Fedora artifact; do not extract it over another distro's `/`.
The source build has no Fedora dependency:

```sh
git submodule update --init --recursive
make check-native
make native
```

`make native` builds into `out/native`, keeps all installation below `out/`,
and embeds that private Sookie library path in the development compositor.
It uses the system's pkg-config paths, including multiarch paths, instead
of assuming Fedora's `/usr/lib64`. Meson remains the complete dependency
check. The Make targets bootstrap verified Zig **0.15.2** into `out/tools`
when the host does not already have that exact version. Rust >=1.82
is required by the shell. Both rst2man and rst2man.py tool names are accepted.

On Ubuntu/Debian, `apt build-dep mutter` is a useful starting dependency set
when source repositories are enabled, but it does **not** establish that
installed library versions meet Sookie's requirements. On Arch, use the
PKGBUILDs under `packaging/arch` (currently x86-64). Building Sookie's Meson
subprojects requires network access or pre-populated subprojects. Run
`meson subprojects download` in Sookie before making an offline source archive.

This Sookie checkout currently requires, among others, GLib >=2.81.1,
Wayland >=1.26, wayland-protocols >=1.48, libinput >=1.31,
PipeWire >=1.6 and gsettings-desktop-schemas >=51.rc. An older Ubuntu release
may not supply those versions. Use an isolated recent dependency environment
or a recent nixpkgs package set rather than lowering version checks or
replacing core system libraries. Support is gated on an actual package
build and login test, not merely recognizing `/etc/os-release`.

### Debian/Ubuntu package recipes

Draft amd64 packaging for both components lives in this repository at
`packaging/debian/sookie/debian` and `packaging/debian/calide/debian`. Copy
each `debian` directory into its source root (`sookie/` and the CaliDE root),
provide the original source archives, prefetch Cargo and Meson subprojects,
then run `dpkg-buildpackage -b -uc -us` in a clean chroot. Build and install
Sookie before building Cali. The control files enforce recent native
dependencies. The Cali recipe gets Zig 0.15.2 through the repository's
checksum-verified bootstrap, so it does not depend on an APT repository
carrying that exact release. Replace the explicitly invalid staging
maintainer address before publishing packages. These recipes have not been
built in an Ubuntu or Debian chroot in this session.

Sookie's `-Dshared_mutter_files=false` omits Mutter-owned schemas, shared
CLI tools, associated manuals/completions, and the MDK desktop entry.
Arch, Debian and Fedora coexistence recipes use this mode and depend on the
matching schema provider. The default remains a self-contained source
installation. Check package file ownership against the target distro's
Mutter package before releasing.

### NixOS and Nix package builds

```sh
nix-build packaging/nix -A calide
```

The expression builds Rust, Go, Zig and Sookie separately, uses Cargo.lock,
Zig 0.15.2, native Sookie libraries, a fixed gvdb revision and godbus v5.1.0.
It uses recent nixpkgs libraries instead of host `/usr` libraries. For
reproducible release builds, pin nixpkgs and supply fixed `gvdbSrc` and
`godbusSrc` inputs from the parent flake. Initialize the Sookie submodule
before evaluation. The default expression uses `<nixpkgs>` and is intended
for local development; there is no newly validated release lock file.

The flake exports `packages.x86_64-linux.calide`, an overlay, and a NixOS
module. Add it as an input and make it follow the host's nixpkgs revision:

```nix
inputs.calide.url = "github:CaliDE-Foundation/DE";
inputs.calide.inputs.nixpkgs.follows = "nixpkgs";

{ inputs, ... }: {
  imports = [ inputs.calide.nixosModules.default ];
  services.desktopManager.cali.enable = true;
}
```

The module registers the Cali session with the display manager, declares
the `cali-lock` PAM stack through NixOS, installs Sookie's udev rules and
user target, and enables portal/DBus/polkit integration. It does not enable
a particular display manager. `services.desktopManager.cali.package` can
supply a separately pinned Cali package. The session integration uses the
[NixOS sessionPackages mechanism](https://github.com/NixOS/nixpkgs/blob/master/nixos/modules/services/display-managers/default.nix).

`CALI_POLKIT_AGENT` accepts one executable path for NixOS and custom-prefix
installations. The launcher also searches its own binary directory, and
installed display-manager entries use absolute session paths.

## Validation of this work

Validation currently available:

- Seventeen portable Python tests pass. Two Meson installation-plan tests
  skip because `msgfmt` and a system `meson` command are unavailable.
- A 64 MiB test allocation measured a 64.01 MiB PSS increase.
- Go tests for the internal config, extension, notification, settings and
  status packages pass. Full service-package tests cannot resolve the uncached
  godbus module in this network-restricted environment.
- Nix parses the package and session module. The Cali package derivation
  evaluates with local stand-ins for its external source inputs, and the
  enabled module evaluates with a test session package. Abora's full set of
  25 desktop profiles, including Cali, evaluates successfully in a temporary
  local Nix store. These are evaluations, not package builds.
- Meson 1.12.1 and the native library requirements are available through
  local tools. Zig 0.15.2 is not installed; the Make targets now fetch and
  checksum that exact version into `out/tools` when network access is
  available. Cargo workspace tests cannot resolve the uncached jpeg-decoder
  crate here.

Full compositor compilation, actual distro package builds, visual and
Xwayland checks, boot/login tests, and real-login RAM tests remain unverified.
No idle RAM reduction or distro certification is claimed.

### AboraOS

AboraOS is NixOS-based. Add CaliDE as a flake input that follows the same
nixpkgs input as Abora:

```nix
inputs.calide.url = "github:CaliDE-Foundation/DE";
inputs.calide.inputs.nixpkgs.follows = "nixpkgs";
```

Pass `inputs` through `specialArgs` to the NixOS system. Abora's desktop
selector includes `calide`; select it and use the Cali flake's package:

```nix
{ inputs, pkgs, ... }: {
  abora.desktop = "calide";
  abora.calide.package = inputs.calide.packages.${pkgs.system}.calide;
}
```

The Abora profile registers the Cali session, PAM lock service, portals,
polkit, systemd units, and Sookie udev rules. `abora.calide.package` must be a
package built against the same Nixpkgs set as Abora. A full package build and
boot test on AboraOS are still needed.
