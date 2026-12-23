# Usage: nix-build packaging/nix -A calide
# Use a recent nixpkgs whose libraries meet sookie/meson.build. This does
# not lower compositor API requirements to fit older distro libraries.
{ pkgs ? import <nixpkgs> { }, sookieSrc ? ../../sookie,
  gvdbSrc ? builtins.fetchGit {
    url = "https://gitlab.gnome.org/GNOME/gvdb.git";
    rev = "b54bc5da25127ef416858a3ad92e57159ff565b3";
  },
  godbusSrc ? builtins.fetchGit {
    url = "https://github.com/godbus/dbus.git";
    ref = "refs/tags/v5.1.0";
  }
}:
let
  inherit (pkgs) lib;
  clean = path: lib.cleanSourceWith {
    src = path;
    filter = file: type: lib.cleanSourceFilter file type &&
      !(lib.elem (baseNameOf file) [ "out" "target" "_build" "_build-native" ".zig-cache" "zig-out" "__pycache__" ]);
  };
  src = lib.cleanSourceWith {
    src = clean ../..;
    # Sookie has its own derivation; do not copy it into every Rust/Go build.
    filter = file: type: baseNameOf file != "sookie";
  };
  # Sookie 51 needs GNOME 51's settings schemas (>= 51.rc); older nixpkgs
  # (such as the one Abora pins) still has 50.x. Use 51.0 for CaliDE only, and
  # the same schemas at runtime (cali-session's XDG_DATA_DIRS below).
  gsettingsSchemas =
    if lib.versionAtLeast pkgs.gsettings-desktop-schemas.version "51"
    then pkgs.gsettings-desktop-schemas
    else pkgs.gsettings-desktop-schemas.overrideAttrs (_: rec {
      version = "51.0";
      src = pkgs.fetchurl {
        url = "mirror://gnome/sources/gsettings-desktop-schemas/51/gsettings-desktop-schemas-${version}.tar.xz";
        hash = "sha256-HiQZpfIdJsMksorhwA4p6Rdei1lv/zhaBMIXKzZlIiY=";
      };
    });
  sookie = (pkgs.mutter.override { gsettings-desktop-schemas = gsettingsSchemas; }).overrideAttrs (old: {
    pname = "sookie";
    version = "51.1";
    src = clean sookieSrc;
    patches = [ ];
    outputs = [ "out" "dev" "man" ];
    mesonFlags = [
      "-Dtests=disabled" "-Dinstalled_tests=false" "-Dprofiler=false"
      "-Ddocs=false" "-Ddevkit=disabled" "-Dbash_completion=false"
      "-Dudev_dir=${placeholder "out"}/lib/udev"
      "-Dxwayland_path=${lib.getExe pkgs.xwayland}"
    ];
    # Other Mutter inputs propagate the older schemas; make pkg-config find
    # 51.0 first.
    preConfigure = (old.preConfigure or "") + ''
      export PKG_CONFIG_PATH="${gsettingsSchemas}/share/pkgconfig''${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
    '';
    postPatch = ''
      cp -r ${gvdbSrc} subprojects/gvdb
      chmod -R u+w subprojects/gvdb
      patchShebangs src tools
      substituteInPlace src/frames/main.c \
        --replace-fail '"libadwaita-1.so.0"' '"${pkgs.libadwaita}/lib/libadwaita-1.so.0"'
    '';
    postFixup = "";
    doInstallCheck = false;
    passthru = {
      libmutter_api_version = "52";
      libdir = "${sookie}/lib/sookie-52";
    };
    meta = old.meta // { mainProgram = "sookie"; };
  });
  shell = pkgs.rustPlatform.buildRustPackage {
    pname = "cali-shell";
    version = "0.1.0";
    inherit src;
    cargoLock.lockFile = ../../Cargo.lock;
    cargoBuildFlags = [ "-p" "cali-shell" ];
    cargoTestFlags = [ "-p" "cali-shell" ];
    # The PAM test authenticates a nonexistent account and may delay in a
    # sandbox; all other shell tests can run normally.
    installPhase = ''
      mkdir -p $out/lib
      cp target/*/release/libcali_shell.a $out/lib/
    '';
  };
  services = pkgs.stdenv.mkDerivation {
    pname = "cali-services";
    version = "0.1.0";
    src = ../../services;
    nativeBuildInputs = [ pkgs.go ];
    buildPhase = ''
      export GOCACHE=$TMPDIR/go-cache GOPATH=$TMPDIR/go
      export GOPROXY=off GOSUMDB=off
      go mod edit -replace github.com/godbus/dbus/v5=${godbusSrc}
      go build -mod=mod -o bin/ ./cmd/...
    '';
    doCheck = true;
    checkPhase = "go test -mod=mod ./...";
    installPhase = "mkdir -p $out/bin; cp bin/* $out/bin/";
  };
  settings = pkgs.rustPlatform.buildRustPackage {
    pname = "cali-settings";
    version = "0.1.0";
    inherit src;
    cargoLock.lockFile = ../../Cargo.lock;
    cargoBuildFlags = [ "-p" "cali-settings" ];
    cargoTestFlags = [ "-p" "cali-settings" ];
    nativeBuildInputs = [ pkgs.pkg-config pkgs.wrapGAppsHook4 ];
    buildInputs = [ pkgs.gtk4 pkgs.libadwaita ];
  };
  calide = pkgs.stdenv.mkDerivation {
    pname = "calide";
    version = "0.1.0";
    inherit src;
    nativeBuildInputs = [ pkgs.zig_0_15 pkgs.pkg-config pkgs.makeWrapper pkgs.glib ];
    # libsookie-52.pc requires Sookie's own build inputs (pango, cairo, ...)
    # and the 51.x schemas, so the compositor build gets the same set.
    buildInputs = [ gsettingsSchemas sookie pkgs.at-spi2-core pkgs.pam ]
      ++ sookie.buildInputs ++ (sookie.propagatedBuildInputs or [ ]);
    dontConfigure = true;
    buildPhase = ''
      export PKG_CONFIG_PATH="${gsettingsSchemas}/share/pkgconfig:$PKG_CONFIG_PATH"
      export ZIG_GLOBAL_CACHE_DIR=$TMPDIR/zig-global ZIG_LOCAL_CACHE_DIR=$TMPDIR/zig-local
      cd compositor
      zig build -Dcpu=baseline -Doptimize=ReleaseSafe -Dsookie=true \
        -Dsookie-lib-dir=${sookie}/lib -Dshell-lib=${shell}/lib/libcali_shell.a --prefix ../out
      cd ..
    '';
    installPhase = ''
      cp ${services}/bin/* out/bin/
      cp ${settings}/bin/cali-settings out/bin/
      make install PREFIX=$out SYSCONFDIR=/etc DESTDIR=$TMPDIR/stage
      mkdir -p $out
      cp -r $TMPDIR/stage/$out/. $out/
      # PAM is declared by the NixOS module, not copied into the store's /etc.
      cp ${sookie}/share/gsettings-schemas/${sookie.name}/glib-2.0/schemas/*.xml $out/share/glib-2.0/schemas/
      glib-compile-schemas $out/share/glib-2.0/schemas
      wrapProgram $out/bin/cali-session \
        --prefix PATH : $out/bin:${lib.makeBinPath [ pkgs.dbus pkgs.systemd ]} \
        --prefix XDG_DATA_DIRS : $out/share/gsettings-schemas/$name:$out/share:${sookie}/share:${gsettingsSchemas}/share/gsettings-schemas/${gsettingsSchemas.name} \
        --prefix LD_LIBRARY_PATH : ${lib.makeLibraryPath [ pkgs.pam ]}
    '';
    passthru = { providedSessions = [ "cali" ]; inherit sookie services settings; };
    meta = { platforms = lib.platforms.linux; license = lib.licenses.gpl3Plus; };
  };
in
{ inherit sookie shell services settings calide; }
