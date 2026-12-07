{ config, lib, pkgs, ... }:

let
  isAndroid = lib.hasInfix "android" config.custom.hostName;
in
{
  config = lib.mkIf (!isAndroid) {
    home.packages = [
      pkgs.temporal-cli
    ];
  };
}
