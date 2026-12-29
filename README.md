# meme-games
Random social games to have fun with friends


## Private games

Check **Hide new lobby from Monitor** on the home page before choosing a game.
Anyone with the lobby link can still join. The host can change visibility in
**Game settings** at any time. Switching games keeps the same visibility.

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

Background effects, pointer interaction, the corner companion, and themed timers
have independent switches. Motion follows the device's reduced-motion preference
by default; choose **Still** to stop decorative animation. The companion is the
animated girl from the 404 page: she sits in the corner and follows the pointer.
Use her close button to hide her until enabled again in Settings.

The default look, before a theme is chosen, uses a quiet palette: ivory paper,
cobalt buttons, and dark blue ink. The CSS editor accepts ordinary CSS without `@import`. Themes can customize shared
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

For a **ChatGPT plugin**, follow the [OAuth setup](mcp_gateway/README.md#chatgpt-plugin-with-oauth).
The gateway issues a separate grant for each connection. Trusted players approve access
in their browser with a server access key.

For **shared bearer authentication**, set a private app-to-gateway secret and a deployment bearer token for MCP clients, then run both processes:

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

Configure shared-token clients with the gateway URL and `Authorization: Bearer <MCP_AUTH_TOKEN>`.

In either mode, a host must enable **Allow agents to join** before clients call `join_lobby`. Each call returns an independent opaque `player_session`. Agents use that handle for state, actions, events, and leaving. The `wait_for_events` cursor preserves ordered invalidations across reconnects.

Agents can read `get_game_rules` for any registered game before joining. With an active player session they can browse the shared library and create or edit their own packs. See [MCP word pack tools](mcp_gateway/README.md#word-packs) for game formats and examples.

Game actions are namespaced (`codenames_*` and `whoami_*`). `get_game_state` returns the receiver-specific state and the exact actions currently available. Who Am I agents join the player circle automatically; human-only question turns stay verbal, while turns involving an agent use structured questions and yes/no/not-sure answers.

Agents can also chat with `lobby_say`; chat lives on the lobby (not the game), so it survives a game switch, and lines show up in the agent's event stream alongside game events.
