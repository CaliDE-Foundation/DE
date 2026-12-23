{ config, lib, pkgs, ... }:
let
  cfg = config.services.desktopManager.cali;
in {
  options.services.desktopManager.cali = {
    enable = lib.mkEnableOption "the Cali desktop session";
    package = lib.mkOption {
      type = lib.types.package;
      default = (import ./default.nix { inherit pkgs; }).calide;
      description = "CaliDE built with Sookie against this system's nixpkgs.";
    };
  };
  config = lib.mkIf cfg.enable {
    services.displayManager.sessionPackages = [ cfg.package ];
    environment.systemPackages = [ cfg.package pkgs.polkit_gnome ];
    environment.sessionVariables.CALI_POLKIT_AGENT = "${pkgs.polkit_gnome}/libexec/polkit-gnome-authentication-agent-1";
    services.dbus.enable = true;
    security.polkit.enable = true;
    security.pam.services.cali-lock = { };
    services.udev.packages = [ cfg.package.sookie ];
    systemd.packages = [ cfg.package ];
    programs.dconf.enable = true;
    xdg.portal = {
      enable = true;
      configPackages = [ cfg.package ];
      extraPortals = [ pkgs.xdg-desktop-portal-gnome pkgs.xdg-desktop-portal-gtk ];
    };
  };
}
