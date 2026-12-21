# colab-mcp-bridge

A local Model Context Protocol server that gives an MCP client access to
Google Colab. It speaks MCP over stdio and forwards tool discovery and tool
calls to `https://colaboratory.googleapis.com/mcp` over Streamable HTTP,
with a Google OAuth bearer token attached.

The bridge defines no tools of its own. It forwards `tools/list` and
`tools/call` to the upstream server and passes the results back unchanged,
so the tools your agent sees are the ones Google publishes.

## Requirements

- Bun 1.4 or newer
- `colab` and `secret-tool` on PATH
- A Google account with access to Colab
- A desktop session with an unlocked keyring, because the OAuth credential
  is read from the Linux Secret Service with `secret-tool`

## Credentials

The bridge reads its OAuth credential from the keyring:

```bash
secret-tool lookup service google-colab-cli username oauth_token
```

That entry holds a JSON OAuth credential with an access token, a refresh
token, a client id, and the scope
`https://www.googleapis.com/auth/colaboratory`. The Colab CLI writes the
entry when you run:

```bash
colab --auth oauth2 sessions
```

The lookup prints the credential, token and all. Do not paste that output
anywhere.

## Install

```bash
cd mcp/colab-mcp-bridge
bun install
```

## Run

```bash
bun run src/index.ts
```

The bridge logs `Connected to Google Colab MCP.` to stderr once it is ready.
stdout carries the MCP protocol.

## Register it with your client

```json
{
  "mcpServers": {
    "colab": {
      "command": "bun",
      "args": ["run", "/absolute/path/to/skills/mcp/colab-mcp-bridge/src/index.ts"]
    }
  }
}
```

## Environment variables

| Variable | Meaning |
|---|---|
| `COLAB_TOKEN_HELPER` | path to a replacement token helper. Defaults to `src/token.ts`. |
| `GOOGLE_CLOUD_PROJECT` | quota project the built-in helper sends as `x-goog-user-project`. Falls back to `gcloud config get-value project`. |

A replacement token helper sends its own headers, quota project included,
because the bridge forwards the helper's headers unchanged.

## Token lifetime

The bridge runs the token helper once at startup and attaches the token it
returns to every upstream request. A Google access token lives about an hour,
so a session that runs longer than that starts failing with HTTP 401.
Restart the bridge to pick up a new token.

The helper refreshes an expired token itself when it is called, so a restart
is enough. It fails when the stored credential has no refresh token, when the
refresh is rejected by Google, or when the credential is missing the required
scope. Only the first case tells you to run `colab --auth oauth2 sessions`
again.

## See also

- [`../README.md`](../README.md) - the other bridges, the credential
  storage and the conventions they share.
