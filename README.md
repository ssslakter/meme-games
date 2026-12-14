# meme-games
Random social games to have fun with friends

## How to run
1. Run locally
```sh
git clone https://github.com/ssslakter/meme-games
pixi run app
```
Choose a bind address or port with:
```sh
pixi run app --host 127.0.0.1 --port 9000
```
2. Run with docker compose
```sh
docker compose up -d
```
3. Build or run with Nix
```sh
nix build --no-link .#meme-games
nix build --no-link .#meme-games-mcp
nix develop --command meme-games --host 127.0.0.1 --port 8000
```

## Nix / NixOS (deploy-rs)

The flake exports `packages.<system>.default` (`meme-games`), `packages.<system>.meme-games-mcp`, `overlays.default`, `nixosModules.default` (`nixosModules.meme-games`), and `devShells.<system>.default`.

```nix
{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    meme-games.url = "github:ssslakter/meme-games";
    meme-games.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = { nixpkgs, meme-games, ... }: {
    nixosConfigurations.host = nixpkgs.lib.nixosSystem {
      system = "x86_64-linux";
      modules = [
        meme-games.nixosModules.default
        {
          services.meme-games = {
            enable = true;
            host = "127.0.0.1";
            port = 8000;
            forwardedAllowIps = "127.0.0.1";
          };
        }
      ];
    };
  };
}
```

`services.meme-games` stores `data.db` and `.sesskey` under `dataDir` (`/var/lib/meme-games` by default) and uploaded avatars under `userContentDir` (`${dataDir}/user-content` by default). Set `services.meme-games.mcp.enable = true` and provide `MCP_GATEWAY_SECRET` / `MCP_AUTH_TOKEN` via `environmentFile` to run `meme-games-mcp` alongside the web app.

## Contributing

For more info on used stack read [fasthtml](https://fastht.ml/docs) docs.

Run the tests with
```sh
pixi run test
```

## Themes

Open **Settings → Themes & atmosphere** to preview Christmas, Sakura, Autumn Grove,
Deep Sea, Evangelion, or Retro Web. Press **Save changes** to keep a theme. Existing
saved copies remain editable; choose a theme again to load its newest version.
Theme CSS and effect preferences stay in the current browser.

Background effects, pointer interaction, the Christmas companion, and themed timers
have independent switches. Motion follows the device's reduced-motion preference
by default; choose **Still** to stop decorative animation. Click the Christmas
companion for a snowfall burst, or use her close button to hide her until enabled
again in Settings.

The CSS editor accepts ordinary CSS without `@import`. Themes can customize shared
components through `.mg-navbar`, `.mg-game-card`, `.mg-round-center`, `.mg-label`,
and the existing color variables. These additional hooks control atmosphere and timers:

| CSS variable | Purpose |
| --- | --- |
| `--mg-theme-scene` | `christmas`, `sakura`, `autumn-grove`, `deep-sea`, `evangelion`, or `retro`; omit to disable the scene |
| `--mg-scene-color` | Optional CSS color for particles |
| `--mg-scene-opacity` | Scene opacity from `0` to `1` |
| `--mg-scene-speed` | Particle speed multiplier from `0.1` to `3` |
| `--mg-timer-circle-display` | `none` hides the standard ring |
| `--mg-timer-art-display` | `grid` enables the shared timer artwork |
| `--mg-timer-digital-display` | `grid` enables the segmented digital timer |
| `--mg-timer-heading`, `--mg-timer-caption` | Quoted text for the shared artwork |
| `--mg-timer-progress`, `--mg-timer-track` | Timer colors |

Artwork uses `.mg-timer-art`, `.mg-art-readout`, `.mg-art-track`, and
`.mg-art-progress`. The timer updates `--mg-timer-remaining` from `1` to `0`, so CSS
can draw any progress shape without another clock. Paused and urgent states use
`data-paused` and `data-urgent` on `.mg-visual-timer`. Themes supply light and dark
palettes with `html:not(.dark)` and `html.dark`.

Original theme illustrations and their generation prompts are documented in
[static/images/themes/README.md](static/images/themes/README.md).

## Agent players (optional)

The MCP gateway is a separate package in `mcp_gateway/`; the web application does not install its dependencies unless you opt in.

Set a private app-to-gateway secret and a deployment bearer token for MCP clients, then run both processes:

```sh
MCP_GATEWAY_SECRET=replace-private pixi run app
cd mcp_gateway
uv sync --locked
MCP_GATEWAY_SECRET=replace-private MCP_AUTH_TOKEN=replace-public uv run meme-games-mcp --host 127.0.0.1 --port 8001
```

Alternatively, start the optional Compose profile:

```sh
MCP_GATEWAY_SECRET=replace-private MCP_AUTH_TOKEN=replace-public docker compose --profile mcp up --build -d
```

Configure MCP clients with the gateway URL and `Authorization: Bearer <MCP_AUTH_TOKEN>`. A host must enable **Allow agents to join** before clients call `join_lobby`; each call returns an independent opaque `player_session`. Agents use that handle for state, actions, events, and leaving. The `wait_for_events` cursor preserves ordered invalidations across reconnects.

Game actions are namespaced (`codenames_*` and `whoami_*`). `get_game_state` returns the receiver-specific state and the exact actions currently available. Who Am I agents join the player circle automatically; human-only question turns stay verbal, while turns involving an agent use structured questions and yes/no/not-sure answers.

Agents can also chat with `lobby_say`; chat lives on the lobby (not the game), so it survives a game switch, and lines show up in the agent's event stream alongside game events.
