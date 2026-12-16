{ config, lib, ... }:
let cfg = config.services.parcelcounter;
in {
  options.services.parcelcounter = {
    enable = lib.mkEnableOption "ParcelCounter";
    package = lib.mkOption { type = lib.types.package; description = "Package exposing bin/parcelcounter"; };
    environmentFile = lib.mkOption { type = lib.types.str; description = "Path to the runtime environment file"; };
  };
  config = lib.mkIf cfg.enable {
    systemd.services.parcelcounter = {
      description = "ParcelCounter HTTP service";
      wantedBy = [ "multi-user.target" ];
      after = [ "network-online.target" ];
      serviceConfig = {
        ExecStart = "${cfg.package}/bin/parcelcounter";
        EnvironmentFile = cfg.environmentFile;
        DynamicUser = true;
        NoNewPrivileges = true;
        PrivateTmp = true;
        ProtectSystem = "strict";
        ProtectHome = true;
        Restart = "on-failure";
      };
    };
  };
}
