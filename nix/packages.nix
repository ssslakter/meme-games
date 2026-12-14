{ pkgs, systems }:
let
  inherit (pkgs) lib;

  python = pkgs.python3.override {
    packageOverrides = final: prev: {
      python-fasthtml = prev.python-fasthtml.overridePythonAttrs (old: {
        postPatch = (old.postPatch or "") + ''
          substituteInPlace fasthtml/core.py \
            --replace-warn "async for state in self.ls(app): yield state" "async with self.ls(app) as state: yield state" \
            --replace-warn "if anno is dict: return data" "if anno is dict: return conn.scope.get('session', {}) if 'session'.startswith(arg.lower()) else data"
        '';
      });

      starlette-prometheus =
        if prev ? starlette-prometheus && prev.starlette-prometheus != null then
          prev.starlette-prometheus
        else
          final.buildPythonPackage {
            pname = "starlette-prometheus";
            version = "0.10.0";
            format = "wheel";
            src = pkgs.fetchPypi {
              pname = "starlette_prometheus";
              version = "0.10.0";
              format = "wheel";
              dist = "py3";
              python = "py3";
              hash = "sha256-iy+ZdJX4CfAThzeNrVR2sqHPL7LZuWFkOU7/3sstg4A=";
            };
            dependencies = [
              final.prometheus-client
              final.starlette
            ];
            pythonImportsCheck = [ "starlette_prometheus" ];
          };

      monsterui =
        if prev ? monsterui && prev.monsterui != null then
          prev.monsterui
        else
          final.buildPythonPackage {
            pname = "monsterui";
            version = "1.0.36";
            format = "wheel";
            src = pkgs.fetchPypi {
              pname = "monsterui";
              version = "1.0.36";
              format = "wheel";
              dist = "py3";
              python = "py3";
              hash = "sha256-JMOGmoNlxlFqux/aqfhNpCXDLg/o0tWNMg7SgOcZuG0=";
            };
            dependencies = [
              final.python-fasthtml
              final.fastcore
              final.lxml
              final.mistletoe
            ];
            pythonImportsCheck = [ "monsterui" ];
          };
    };
  };

  ps = python.pkgs;

  meme-games = ps.buildPythonApplication {
    pname = "meme-games";
    version = "0.1.0";
    pyproject = true;

    src = lib.fileset.toSource {
      root = ../.;
      fileset = lib.fileset.unions [
        ../pyproject.toml
        ../MANIFEST.in
        ../LICENSE
        (lib.fileset.fileFilter (file: !file.hasExt "pyc") ../meme_games)
        ../static
        ../media
      ];
    };

    build-system = [ ps.setuptools ];

    dependencies = [
      ps.python-fasthtml
      ps.fastcore
      ps.monsterui
      ps.starlette-prometheus
    ]
    ++ ps.uvicorn.optional-dependencies.standard;

    doCheck = false;

    pythonImportsCheck = [
      "meme_games"
      "meme_games.cli"
    ];

    postInstall = ''
      mkdir -p "$out/share/meme-games"
      cp -r static media "$out/share/meme-games/"
    '';

    makeWrapperArgs = [
      "--set-default"
      "ASSETS_DIR"
      "${placeholder "out"}/share/meme-games"
    ];

    meta = {
      description = "A collection of social meme games";
      license = lib.licenses.mit;
      mainProgram = "meme-games";
      platforms = systems;
    };
  };

  meme-games-mcp = ps.buildPythonApplication {
    pname = "meme-games-mcp";
    version = "0.1.0";
    pyproject = true;

    src = lib.fileset.toSource {
      root = ../mcp_gateway;
      fileset = lib.fileset.unions [
        ../mcp_gateway/pyproject.toml
        (lib.fileset.fileFilter (file: !file.hasExt "pyc") ../mcp_gateway/src)
      ];
    };

    build-system = [ ps.setuptools ];
    nativeBuildInputs = [ ps.pythonRelaxDepsHook ];
    pythonRelaxDeps = [ "starlette" ];

    dependencies = [
      ps.httpx
      ps.mcp
      ps.starlette
      ps.uvicorn
    ]
    ++ ps.uvicorn.optional-dependencies.standard;

    doCheck = false;

    pythonImportsCheck = [
      "meme_games_mcp"
      "meme_games_mcp.cli"
    ];

    meta = {
      description = "Opt-in MCP gateway for Meme Games agent players";
      license = lib.licenses.mit;
      mainProgram = "meme-games-mcp";
      platforms = systems;
    };
  };

  devPython = python.withPackages (
    p:
    [
      p.python-fasthtml
      p.fastcore
      p.monsterui
      p.starlette-prometheus
      p.mcp
      p.pytest
      p.pytest-asyncio
      p.pip-tools
    ]
    ++ p.uvicorn.optional-dependencies.standard
  );
in
{
  inherit
    meme-games
    meme-games-mcp
    devPython
    ;
}
