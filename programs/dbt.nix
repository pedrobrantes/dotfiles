{ config, lib, pkgs, ... }:

let
  isAndroid = lib.hasInfix "android" config.custom.hostName;
  dbtEnv = pkgs.dbt.withAdapters (adapters: [
    adapters.dbt-postgres
    adapters.dbt-bigquery
  ]);
  dbtCli = pkgs.runCommand "dbt-cli" { } ''
    mkdir -p $out/bin
    ln -s ${dbtEnv}/bin/dbt $out/bin/dbt
  '';
in
{
  config = lib.mkIf (!isAndroid) {
    home.packages = [
      dbtCli
    ];

    programs.bash.shellAliases = {
      dbt-duck = "uvx --with dbt-duckdb dbt";
    };
  };
}
