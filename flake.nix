{
  description = "CaliDE Wayland desktop and NixOS session module";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    sookie = {
      url = "github:CaliDE-Foundation/Sookie?ref=codex/sookie-shared-files-20261220";
      flake = false;
    };
    gvdb = {
      url = "git+https://gitlab.gnome.org/GNOME/gvdb.git?rev=b54bc5da25127ef416858a3ad92e57159ff565b3";
      flake = false;
    };
    godbus = {
      url = "github:godbus/dbus/v5.1.0";
      flake = false;
    };
  };

  outputs = { self, nixpkgs, sookie, gvdb, godbus, ... }:
    let
      system = "x86_64-linux";
      pkgs = import nixpkgs { inherit system; };
      built = import ./packaging/nix/default.nix {
        inherit pkgs;
        sookieSrc = sookie;
        gvdbSrc = gvdb;
        godbusSrc = godbus;
      };
      caliModule = { lib, pkgs, ... }: {
        imports = [ (import ./packaging/nix/module.nix) ];
        services.desktopManager.cali.package = lib.mkDefault self.packages.${pkgs.system}.calide;
      };
    in {
      packages.${system} = built // { default = built.calide; };

      overlays.default = final: _prev: {
        calide = (import ./packaging/nix/default.nix {
          pkgs = final;
          sookieSrc = sookie;
          gvdbSrc = gvdb;
          godbusSrc = godbus;
        }).calide;
      };

      nixosModules.default = caliModule;
      nixosModules.cali = caliModule;
    };
}
