{ self }:
{
  config,
  lib,
  pkgs,
  utils,
  ...
}:
let
  cfg = config.services.meme-games;

  defaultAppHost =
    if cfg.host == "0.0.0.0" || cfg.host == "::" then
      "127.0.0.1"
    else if lib.hasInfix ":" cfg.host && !lib.hasPrefix "[" cfg.host then
      "[${cfg.host}]"
    else
      cfg.host;

  userContentInsideDataDir =
    cfg.userContentDir == cfg.dataDir || lib.hasPrefix "${cfg.dataDir}/" cfg.userContentDir;

  readWritePaths =
    lib.optional (cfg.dataDir != "/var/lib/meme-games") cfg.dataDir
    ++ lib.optional (!userContentInsideDataDir) cfg.userContentDir;

  baseServiceConfig = {
    Type = "simple";
    User = cfg.user;
    Group = cfg.group;
    Restart = "on-failure";
    RestartSec = "5s";
    TimeoutStopSec = 30;
    NoNewPrivileges = true;
    PrivateTmp = true;
    PrivateDevices = true;
    ProtectSystem = "strict";
    ProtectHome = true;
    ProtectKernelTunables = true;
    ProtectKernelModules = true;
    ProtectKernelLogs = true;
    ProtectControlGroups = true;
    ProtectClock = true;
    ProtectHostname = true;
    RestrictNamespaces = true;
    RestrictRealtime = true;
    RestrictSUIDSGID = true;
    LockPersonality = true;
    MemoryDenyWriteExecute = true;
    RestrictAddressFamilies = [
      "AF_INET"
      "AF_INET6"
      "AF_UNIX"
    ];
    SystemCallArchitectures = "native";
    SystemCallFilter = [
      "@system-service"
      "~@privileged"
      "~@resources"
    ];
    CapabilityBoundingSet = "";
    AmbientCapabilities = "";
  };
in
{
  options.services.meme-games = {
    enable = lib.mkEnableOption "Meme Games web application";

    package = lib.mkOption {
      type = lib.types.package;
      default = self.packages.${pkgs.stdenv.hostPlatform.system}.meme-games;
      defaultText = lib.literalExpression "inputs.meme-games.packages.\${pkgs.stdenv.hostPlatform.system}.meme-games";
      description = "The meme-games package to run.";
    };

    host = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Address for the Meme Games HTTP server to bind.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 8000;
      description = "TCP port for the Meme Games HTTP server.";
    };

    forwardedAllowIps = lib.mkOption {
      type = lib.types.str;
      default = "127.0.0.1";
      description = "Trusted proxy addresses passed via FORWARDED_ALLOW_IPS.";
    };

    dataDir = lib.mkOption {
      type = lib.types.str;
      default = "/var/lib/meme-games";
      description = "Directory holding data.db and .sesskey.";
    };

    userContentDir = lib.mkOption {
      type = lib.types.str;
      default = "${cfg.dataDir}/user-content";
      description = "Directory holding uploaded user avatars.";
    };

    environmentFile = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional environment file path (e.g. containing MCP_GATEWAY_SECRET).";
    };

    user = lib.mkOption {
      type = lib.types.str;
      default = "meme-games";
      description = "User account under which meme-games services run.";
    };

    group = lib.mkOption {
      type = lib.types.str;
      default = "meme-games";
      description = "Group under which meme-games services run.";
    };

    openFirewall = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = "Open the Meme Games HTTP port in the firewall.";
    };

    mcp = {
      enable = lib.mkEnableOption "Meme Games MCP gateway for agent players";

      package = lib.mkOption {
        type = lib.types.package;
        default = self.packages.${pkgs.stdenv.hostPlatform.system}.meme-games-mcp;
        defaultText = lib.literalExpression "inputs.meme-games.packages.\${pkgs.stdenv.hostPlatform.system}.meme-games-mcp";
        description = "The meme-games-mcp package to run.";
      };

      host = lib.mkOption {
        type = lib.types.str;
        default = "127.0.0.1";
        description = "Address for the MCP gateway HTTP server to bind.";
      };

      port = lib.mkOption {
        type = lib.types.port;
        default = 8001;
        description = "TCP port for the MCP gateway HTTP server.";
      };

      appUrl = lib.mkOption {
        type = lib.types.str;
        default = "http://${defaultAppHost}:${toString cfg.port}/internal/agents";
        description = "Private Meme Games internal agent API URL passed via MEME_GAMES_AGENT_API.";
      };

      allowedHosts = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [
          "127.0.0.1:*"
          "localhost:*"
        ];
        description = "Allowed Host header patterns passed via MCP_ALLOWED_HOSTS.";
      };

      allowedOrigins = lib.mkOption {
        type = lib.types.listOf lib.types.str;
        default = [
          "http://127.0.0.1:${toString cfg.mcp.port}"
          "http://localhost:${toString cfg.mcp.port}"
        ];
        description = "Allowed Origin header values passed via MCP_ALLOWED_ORIGINS.";
      };

      environmentFile = lib.mkOption {
        type = lib.types.nullOr lib.types.str;
        default = cfg.environmentFile;
        defaultText = lib.literalExpression "config.services.meme-games.environmentFile";
        description = "Environment file path containing MCP_GATEWAY_SECRET and MCP_AUTH_TOKEN.";
      };

      openFirewall = lib.mkOption {
        type = lib.types.bool;
        default = false;
        description = "Open the MCP gateway HTTP port in the firewall.";
      };
    };
  };

  config = lib.mkIf (cfg.enable || cfg.mcp.enable) {
    users.users = lib.mkIf (cfg.user == "meme-games") {
      meme-games = {
        isSystemUser = true;
        group = cfg.group;
        home = cfg.dataDir;
      };
    };

    users.groups = lib.mkIf (cfg.group == "meme-games") {
      meme-games = { };
    };

    networking.firewall.allowedTCPPorts =
      lib.optional (cfg.enable && cfg.openFirewall) cfg.port
      ++ lib.optional (cfg.mcp.enable && cfg.mcp.openFirewall) cfg.mcp.port;

    systemd.tmpfiles.rules =
      lib.optional (
        cfg.enable && cfg.dataDir != "/var/lib/meme-games"
      ) "d ${cfg.dataDir} 0700 ${cfg.user} ${cfg.group} -"
      ++ lib.optional (
        cfg.enable && !userContentInsideDataDir
      ) "d ${cfg.userContentDir} 0700 ${cfg.user} ${cfg.group} -";

    systemd.services.meme-games = lib.mkIf cfg.enable {
      description = "Meme Games web application";
      after = [ "network-online.target" ];
      wants = [ "network-online.target" ];
      wantedBy = [ "multi-user.target" ];

      environment = {
        DB_PATH = "${cfg.dataDir}/data.db";
        USER_CONTENT_DIR = cfg.userContentDir;
        FORWARDED_ALLOW_IPS = cfg.forwardedAllowIps;
      };

      serviceConfig =
        baseServiceConfig
        // {
          ExecStart = utils.escapeSystemdExecArgs [
            (lib.getExe cfg.package)
            "--host"
            cfg.host
            "--port"
            (toString cfg.port)
          ];
          UMask = "0077";
        }
        // lib.optionalAttrs (cfg.environmentFile != null) {
          EnvironmentFile = cfg.environmentFile;
        }
        // lib.optionalAttrs (cfg.dataDir == "/var/lib/meme-games") {
          StateDirectory = "meme-games";
          StateDirectoryMode = "0700";
        }
        // lib.optionalAttrs (readWritePaths != [ ]) {
          ReadWritePaths = readWritePaths;
        };
    };

    systemd.services.meme-games-mcp = lib.mkIf cfg.mcp.enable {
      description = "Meme Games MCP gateway";
      after = [ "network-online.target" ] ++ lib.optional cfg.enable "meme-games.service";
      wants = [ "network-online.target" ] ++ lib.optional cfg.enable "meme-games.service";
      wantedBy = [ "multi-user.target" ];

      environment = {
        MEME_GAMES_AGENT_API = cfg.mcp.appUrl;
        MCP_ALLOWED_HOSTS = lib.concatStringsSep "," cfg.mcp.allowedHosts;
        MCP_ALLOWED_ORIGINS = lib.concatStringsSep "," cfg.mcp.allowedOrigins;
      };

      serviceConfig =
        baseServiceConfig
        // {
          ExecStart = utils.escapeSystemdExecArgs [
            (lib.getExe cfg.mcp.package)
            "--host"
            cfg.mcp.host
            "--port"
            (toString cfg.mcp.port)
          ];
        }
        // lib.optionalAttrs (cfg.mcp.environmentFile != null) {
          EnvironmentFile = cfg.mcp.environmentFile;
        };
    };
  };
}
