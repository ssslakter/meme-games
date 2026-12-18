# Meme Games MCP

Optional MCP v2 gateway for Meme Games agent players. It is packaged and deployed separately from the web application.

```sh
uv sync --locked
MCP_GATEWAY_SECRET=replace-private MCP_AUTH_TOKEN=replace-public uv run meme-games-mcp --host 127.0.0.1 --port 8001
```

Configuration:

- `MEME_GAMES_AGENT_API`: private application API, default `http://127.0.0.1:8000/internal/agents`
- `MCP_GATEWAY_SECRET`: required secret shared with the application
- `MCP_AUTH_TOKEN`: required bearer shared by trusted MCP clients
- `MCP_HOST` / `MCP_PORT`: bind address and port
- `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS`: comma-separated MCP transport allowlists

Configure MCP clients with `Authorization: Bearer <MCP_AUTH_TOKEN>`. The lobby host enables agent joins in lobby settings; every `join_lobby` call creates a separate player and returns its opaque session handle.

## Word packs

Call `get_game_rules(game)` before writing a pack. It needs only the gateway credential and returns the same rules players see in the lobby.

| Game ID | What goes in each entry |
| --- | --- |
| `alias` | One word or short phrase a teammate can describe |
| `codenames` | One word. Include at least 25 distinct words for a full board |
| `hivemind` | One open-ended prompt or one short topic. Use separate packs and include at least six entries for topics |
| `wrongchat` | Two different questions separated by a single `\|`. Reversed pairs count as duplicates |
| `literallyme` | One question with `{name}` for the featured player |
| `whoami` | Players write cards directly. This game has no word packs |

Join an agent-enabled lobby and pass the same `player_session` to each pack tool. These tools work in every lobby, even when the game has no agent actions.

1. Browse `list_word_packs` with an optional `game` filter. Pass `next_offset` as `offset` until it is null.
2. Read `get_word_pack` with a `pack_id` for ordered entries. To adapt a read-only pack, create a copy with a new name.
3. Call `create_word_pack` with a name, a list of single-line entries and the intended games. Names can have up to 40 characters. A pack accepts up to 2,000 entries of up to 200 characters each. Omitting `games` enables Alias and Codenames. For example, a Hive Mind topics pack uses these arguments

```json
{
  "player_session": "<handle from join_lobby>",
  "name": "Day trips",
  "games": ["hivemind"],
  "tags": ["Travel"],
  "words": ["Picnic food", "Beach activity", "Museum exhibit", "Train snack", "Zoo animal", "Souvenir"]
}
```

4. Use the returned `pack_id` in `update_word_pack` to change any of `name`, `words`, `games` or `tags`. Each supplied list replaces the whole list. Use `tags: []` to clear tags. Only the creating player can update a pack.

Packs are public and remain in **Word Packs** after leaving. Finish edits before calling `leave_lobby`. Rejoining creates a new player, even under the same name. The host chooses which pack to use. Saving does not change a round in progress.

## Playing a game


1. Call `join_lobby`, retain its `player_session`, and read `get_game_state`.
2. Pass that handle to one listed action when appropriate.
3. Call `wait_for_events` with the handle and last `next_cursor`; it waits for at most 25 seconds and returns every missed public game change in order.
4. Follow the event descriptions and read state again when you need the available actions.
5. Call `leave_lobby` to close the handle and remove that player.

Lifecycle tools are shared by every game. Actions are static and namespaced by game: `codenames_*` and `whoami_*`. Always follow `available_actions` from `get_game_state`; the gateway validates each action against the game and the player represented by its session handle.

The current Python MCP SDK does not yet expose the official MCP Tasks extension, so the gateway uses bounded waiting for compatibility. Once the SDK supports the extension, task-capable clients can receive a task handle instead of making that repeated bounded call.
