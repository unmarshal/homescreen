# home-manager module: the daily run and the LAN page, as systemd user units on Linux and launchd agents on macOS.
# It replaces `homescreen install-cron` and `homescreen install-serve`: remove the cron line, or on macOS the
# agents those wrote (~/Library/LaunchAgents/local.homescreen-{daily,serve}.plist), if you used them.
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
  serveArgs = [
    "${pkgs.python3}/bin/python3"
    "${cfg.package}/share/homescreen/lib/serve.py"
    cfg.serve.address
    (toString cfg.serve.port)
  ];
  inherit (pkgs.stdenv.hostPlatform) isDarwin;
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
      description = "Linux: systemd OnCalendar for the daily run; leave time for the History push to land first.";
    };
    time = {
      hour = lib.mkOption {
        type = lib.types.ints.between 0 23;
        default = 6;
        description = "macOS: the hour of the daily run (launchd runs it on wake if the Mac was asleep).";
      };
      minute = lib.mkOption {
        type = lib.types.ints.between 0 59;
        default = 30;
      };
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

  config = lib.mkIf cfg.enable (
    lib.mkMerge [
      { home.packages = [ cfg.package ]; }

      (lib.mkIf (!isDarwin) {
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
            StartLimitIntervalSec = 0;
          };
          Service = {
            Environment = env;
            ExecStart = lib.concatStringsSep " " serveArgs;
            Restart = "on-failure";
            RestartSec = "15s";
          };
          Install.WantedBy = [ "default.target" ];
        };
      })

      (lib.mkIf isDarwin {
        launchd.agents.homescreen = {
          enable = true;
          config = {
            ProgramArguments = [
              "${cfg.package}/bin/homescreen"
              "daily"
            ];
            EnvironmentVariables = {
              HOMESCREEN_DATA = cfg.dataDir;
              PATH = lib.concatStringsSep ":" cfg.path;
            };
            StartCalendarInterval = [
              {
                Hour = cfg.time.hour;
                Minute = cfg.time.minute;
              }
            ];
            StandardOutPath = "${cfg.dataDir}/logs/cron.log";
            StandardErrorPath = "${cfg.dataDir}/logs/cron.log";
          };
        };

        launchd.agents.homescreen-serve = lib.mkIf cfg.serve.enable {
          enable = true;
          config = {
            ProgramArguments = serveArgs;
            EnvironmentVariables.HOMESCREEN_DATA = cfg.dataDir;
            RunAtLoad = true;
            KeepAlive = true;
            StandardOutPath = "${cfg.dataDir}/logs/serve.log";
            StandardErrorPath = "${cfg.dataDir}/logs/serve.log";
          };
        };
      })
    ]
  );
}
