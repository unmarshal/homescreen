{
  description = "homescreen: a daily page of what is worth going back to, from your browser history";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      # Linux schedules the daily run with cron or systemd, macOS with launchd.
      systems = [
        "aarch64-linux"
        "x86_64-linux"
        "aarch64-darwin"
      ];
      forAll = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
      python = pkgs: pkgs.python3.withPackages (ps: [
        ps.trafilatura
        ps.requests
      ]);
      runtime = pkgs: [
        (python pkgs)
        pkgs.bash
        pkgs.coreutils
        pkgs.findutils
        pkgs.gnugrep
        pkgs.gnused
        pkgs.gitMinimal
        pkgs.openssh # notes.repo over ssh
      ] ++ pkgs.lib.optional pkgs.stdenv.hostPlatform.isLinux pkgs.systemd; # systemctl, for install-serve
    in
    {
      packages = forAll (pkgs: rec {
        homescreen = pkgs.stdenvNoCC.mkDerivation {
          pname = "homescreen";
          version = "0.1.0";
          src = pkgs.lib.cleanSource ./.;
          nativeBuildInputs = [ pkgs.makeWrapper ];
          dontBuild = true;
          # The code reads its prompts and lib/ next to bin/, so the whole tree goes in share/. The model steps
          # call `claude` from PATH (not packaged: it is unfree and updates itself) or a local endpoint.
          installPhase = ''
            mkdir -p $out/share/homescreen $out/bin
            cp -r bin lib prompts skills mac SKILL.md AGENTS.md README.md config.example.toml LICENSE $out/share/homescreen/
            makeWrapper $out/share/homescreen/bin/homescreen $out/bin/homescreen \
              --prefix PATH : ${pkgs.lib.makeBinPath (runtime pkgs)}
          '';
          meta = {
            description = "A daily page of what is worth going back to, from your browser history";
            license = pkgs.lib.licenses.mit;
            mainProgram = "homescreen";
            platforms = systems;
          };
        };
        default = homescreen;
      });

      apps = forAll (pkgs: {
        default = {
          type = "app";
          program = "${self.packages.${pkgs.stdenv.hostPlatform.system}.default}/bin/homescreen";
        };
      });

      devShells = forAll (pkgs: {
        default = pkgs.mkShell {
          packages = runtime pkgs ++ [
            pkgs.sqlite
            pkgs.nixfmt
          ];
          # bin/ on PATH from wherever in the repo the shell starts (direnv's .envrc adds it too).
          shellHook = ''
            export PATH="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/bin:$PATH"
          '';
        };
      });

      # Cheap checks that need no data and no model: every module compiles, the scripts parse, SQLite has FTS5.
      checks = forAll (pkgs: {
        syntax = pkgs.runCommand "homescreen-syntax" { nativeBuildInputs = [ (python pkgs) pkgs.bash ]; } ''
          cp -r ${./lib} lib && chmod -R u+w lib
          python3 -m py_compile lib/*.py
          python3 -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE t USING fts5(x)')"
          bash -n ${./bin/homescreen}
          sh -n ${./mac/push.sh} && sh -n ${./mac/install.sh} && sh -n ${./mac/receive.sh}
          touch $out
        '';
      });

      formatter = forAll (pkgs: pkgs.nixfmt);

      homeManagerModules.default = import ./nix/home-module.nix self;
    };
}
