# home-manager module: the daily run as a systemd user timer, and the LAN page as a user service.
# It replaces `homescreen install-cron` and `homescreen install-serve`; remove the cron line if you used those.
# config.toml stays yours, in the data directory: this module only schedules and serves.
self:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.services.homescreen;
  env = [ "HOMESCREEN_DATA=${cfg.dataDir}" ];
in
{
  options.services.homescreen = {
    enable = lib.mkEnableOption "homescreen, the daily page of what is worth going back to";
    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
      description = "The homescreen package.";
    };
    dataDir = lib.mkOption {
      type = lib.types.str;
      default = "${config.home.homeDirectory}/.local/share/homescreen";
      description = "Where the history, labels, scores and page live (HOMESCREEN_DATA). Never in the repo.";
    };
    schedule = lib.mkOption {
      type = lib.types.str;
      default = "*-*-* 06:30:00";
      description = "systemd OnCalendar for the daily run; leave time for the History push to land first.";
    };
    path = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ "${config.home.homeDirectory}/.local/bin" ];
      description = "Extra PATH entries for the daily run, such as where the `claude` CLI is installed.";
    };
    serve = {
      enable = lib.mkEnableOption "serving the page on the LAN";
      address = lib.mkOption {
        type = lib.types.str;
        description = "LAN address to bind. The page names your interests: never a public address.";
      };
      port = lib.mkOption {
        type = lib.types.port;
        default = 8092;
      };
    };
  };

  config = lib.mkIf cfg.enable {
    home.packages = [ cfg.package ];

    systemd.user.services.homescreen = {
      Unit.Description = "homescreen daily run";
      Service = {
        Type = "oneshot";
        Environment = env ++ [ "PATH=${lib.concatStringsSep ":" cfg.path}" ];
        ExecStart = "${cfg.package}/bin/homescreen daily";
      };
    };

    systemd.user.timers.homescreen = {
      Unit.Description = "homescreen daily run";
      Timer = {
        OnCalendar = cfg.schedule;
        Persistent = true; # a machine that was off at the time runs it on wake
      };
      Install.WantedBy = [ "timers.target" ];
    };

    systemd.user.services.homescreen-serve = lib.mkIf cfg.serve.enable {
      Unit = {
        Description = "Serve the homescreen page on the LAN";
        After = [ "network-online.target" ];
      };
      Service = {
        Environment = env;
        ExecStart = "${pkgs.python3}/bin/python3 ${cfg.package}/share/homescreen/lib/serve.py ${cfg.serve.address} ${toString cfg.serve.port}";
        Restart = "on-failure";
      };
      Install.WantedBy = [ "default.target" ];
    };
  };
}
