# Meme Games MCP

Optional MCP v2 gateway for Meme Games agent players. It is packaged and deployed separately from the web application.

## ChatGPT plugin with OAuth

Use this mode for a private server with trusted players. Meme Games has no account login.
The server operator shares a random access key with the people who may connect ChatGPT.
Each approval grants `games.play` to a separate connection. The agent plays as its own
player and still needs a lobby code and the host’s permission to join.

### Deploy

1. Set these variables in the repository root’s private `.env` file for Compose.
   Replace the example hostname with your public HTTPS host.
   Generate **two different** values with `openssl rand -hex 32`. Leave `MCP_AUTH_TOKEN` unset.

   ```dotenv
   MCP_GATEWAY_SECRET=<private app-to-gateway secret>
   MCP_OAUTH_ACCESS_KEY=<access key for trusted players>
   MCP_OAUTH_ISSUER=https://mcp.example.com
   MCP_ALLOWED_HOSTS=mcp.example.com
   MCP_ALLOWED_ORIGINS=https://chatgpt.com
   ```

2. Run `docker compose --profile mcp up --build -d` from the repository root.
   For a manual deployment, export the same variables to the gateway and run
   `uv sync --locked` and `uv run meme-games-mcp` in this directory. The web app
   only needs `MCP_GATEWAY_SECRET`. Keep that secret private to the two services.
3. Proxy the **entire**
   dedicated origin to the gateway on `127.0.0.1:8001`. Preserve the original Host,
   Origin and Authorization headers, disable response buffering for MCP streams,
   and apply request size limits and rate limits to registration and consent.
   Keep the app’s `/internal/agents` API private.
4. Verify `GET /.well-known/oauth-authorization-server` and
   `GET /.well-known/oauth-protected-resource/mcp` return JSON. An unauthenticated
   `POST /mcp` should return 401 with a `WWW-Authenticate` header pointing to the latter.

### Connect

In ChatGPT’s plugin configuration, add `https://mcp.example.com/mcp` as a remote MCP
server. Select OAuth with dynamic client registration (DCR). ChatGPT registers
automatically. Enter the access key **only on your gateway’s consent page** and
select **Allow access**. Enable **Allow agents to join** in a lobby and ask ChatGPT
to join with the lobby code.

| Setting | Value |
| --- | --- |
| Resource | `https://mcp.example.com/mcp` |
| Scope | `games.play` |
| Registration | `/register` |
| Authorization | `/authorize` with S256 PKCE |
| Exchange and refresh | `/token` with `client_secret_post` or `none` |
| Revocation | `/revoke` |
| Exact ChatGPT callback | `https://chatgpt.com/connector_platform_oauth_redirect` |

The gateway [returns its issuer on callbacks](https://developers.openai.com/apps-sdk/build/auth/)
so ChatGPT can use the stable redirect URI. Set `MCP_OAUTH_ISSUER` to the HTTPS
origin without a path. The resource parameter must match the full MCP URL during
authorization and code exchange.

Codes expire after two minutes. Access tokens last one hour. Refresh tokens expire
after 30 days of inactivity. A refresh replaces both tokens. Revoking either current
token invalidates the pair. Changing the access key controls future approvals only.
Registrations and hashed credentials persist in SQLite (`MCP_OAUTH_DB`, default
`oauth.db`, or the `mcp-oauth` volume in Compose). Keep this database private and
persistent across restarts.

Run the gateway tests here with `uv run --locked pytest -q`.

## Shared bearer authentication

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
