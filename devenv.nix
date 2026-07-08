{
  pkgs,
  lib,
  config,
  inputs,
  baseBuildInputs,
  ...
}:
let
  python = pkgs.python312;
  uvPackage = pkgs.uv;

  buildInputs = with pkgs; [
    python312
    stdenv.cc.cc
    clang
    cmake
    gcc
    pkg-config
    cargo
    rustc
    rustfmt
    maturin
  ];

  runtimePackages = with pkgs; [
    stdenv.cc.cc
    jq
    ripgrep
    uvPackage
    cargo
    rustc
    rustfmt
    maturin
    ollama.out
  ];

  SYNC_CMD = "uv sync --extra dev";

  _module.args.buildInputs = baseBuildInputs;
in
{
  dotenv.enable = true;
  dotenv.disableHint = true;

  packages = lib.unique (runtimePackages ++ buildInputs);

  env = {
    LD_LIBRARY_PATH =
      lib.makeLibraryPath (buildInputs ++ runtimePackages ++ [ pkgs.stdenv.cc.cc.lib ]);
    PYO3_PYTHON = "${python}/bin/python";
    UV_PYTHON = lib.mkForce "${python}/bin/python";
    UV_PYTHON_DOWNLOADS = "never";
  };

  languages.python = {
    enable = true;
    package = python;
    uv = {
      enable = true;
      package = uvPackage;
      sync = {
        enable = true;
        extras = [ "dev" ];
      };
    };
  };

  languages.rust.enable = true;

  outputs =
    lib.optionalAttrs (inputs ? pyproject-nix) (
      let
        workspace = inputs.uv2nix.lib.workspace.loadWorkspace {
          workspaceRoot = ./.;
        };

        overlay = workspace.mkPyprojectOverlay {
          sourcePreference = "wheel";
        };

        pythonSet =
          (pkgs.callPackage inputs.pyproject-nix.build.packages {
            python = pkgs.python312;
          }).overrideScope (lib.composeManyExtensions [
            inputs.pyproject-build-systems.overlays.default
            overlay
          ]);

        pythonApp = pythonSet.mkVirtualEnv "report-parser-env" workspace.deps.default;

        nativeDrv = pkgs.rustPlatform.buildRustPackage {
          pname = "report_parser_rust_backend";
          version = "0.1.0";
          src = ./rust/report_parser_rust_backend;
          cargoLock.lockFile = ./rust/report_parser_rust_backend/Cargo.lock;
          cargoBuildFlags = [ "--lib" ];
          doCheck = true;
          nativeBuildInputs = [ python ];
          PYO3_PYTHON = "${python}/bin/python";
        };

        nativeLibDrv = lib.getLib nativeDrv;

        nativeApp = pkgs.runCommand "report-parser-rust-backend-0.1.0" { } ''
          mkdir -p "$out/${python.sitePackages}"
          native_lib="$(find -L ${nativeLibDrv}/lib -type f -name 'libreport_parser_rust_backend*.so' | head -n 1)"
          test -n "$native_lib"
          cp "$native_lib" "$out/${python.sitePackages}/report_parser_rust_backend.so"
        '';
      in
      {
        python = pythonApp;
        native = nativeApp;
        native-raw = nativeDrv;
        app = pkgs.symlinkJoin {
          name = "report-parser-with-native";
          paths = [
            pythonApp
            nativeApp
          ];
        };
      }
    );

  scripts = {
    uvsnc.exec = ''
      ${SYNC_CMD}
    '';

    rust-build.exec = ''
      export UV_PYTHON="$PWD/.devenv/state/venv/bin/python"
      maturin develop --uv --manifest-path rust/report_parser_rust_backend/Cargo.toml
    '';

    rust-test.exec = ''
      cargo test --manifest-path rust/report_parser_rust_backend/Cargo.toml
    '';

    py-test.exec = ''
      pytest
    '';

    format.exec = ''
      cargo fmt --manifest-path rust/report_parser_rust_backend/Cargo.toml
      ruff format report_parser tests
      ruff check --fix report_parser tests
    '';
  };

  tasks = {
    "agent:sync" = {
      description = "Sync the Python environment for agent workflows";
      exec = "${SYNC_CMD}";
    };

    "agent:smoke" = {
      description = "Run focused parser checks";
      exec = ''
        cargo test --manifest-path rust/report_parser_rust_backend/Cargo.toml
        pytest
      '';
    };
  };

  enterShell = ''
    export SYNC_CMD="${SYNC_CMD}"
    if [ -f ".devenv/state/venv/bin/activate" ]; then
      source .devenv/state/venv/bin/activate
    fi
  '';
}
