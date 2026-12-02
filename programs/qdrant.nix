{ config, lib, pkgs, ... }:

let
  isAndroid = lib.hasInfix "android" config.custom.hostName;
  dataDir = "${config.home.homeDirectory}/.local/share/qdrant";
  configFile = "${config.xdg.configHome}/qdrant/config.yaml";
in
{
  config = lib.mkIf (!isAndroid) {
    home.packages = [
      pkgs.qdrant
    ];

    xdg.configFile."qdrant/config.yaml".text = ''
      log_level: WARN
      telemetry_disabled: true

      storage:
        storage_path: ${dataDir}/storage
        snapshots_path: ${dataDir}/snapshots
        on_disk_payload: true

      service:
        host: 127.0.0.1
        http_port: 6333
        grpc_port: 6334
        enable_cors: false
    '';

    systemd.user.services.qdrant = {
      Unit = {
        Description = "Qdrant local vector database for AI agent semantic memory";
        After = [ "default.target" ];
      };
      Service = {
        ExecStartPre = "${pkgs.coreutils}/bin/mkdir -p ${dataDir}/storage ${dataDir}/snapshots";
        ExecStart = "${pkgs.qdrant}/bin/qdrant --config-path ${configFile}";
        Restart = "on-failure";
        RestartSec = 5;
      };
      Install = {
        WantedBy = [ "default.target" ];
      };
    };
  };
}
