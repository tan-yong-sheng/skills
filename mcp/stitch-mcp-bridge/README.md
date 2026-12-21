# stitch-mcp-bridge

A local Model Context Protocol server that gives an MCP client access to
Google Stitch. It speaks MCP over stdio and forwards tool discovery and tool
calls to `https://stitch.googleapis.com/mcp` over Streamable HTTP, with a
Google OAuth bearer token attached.

The bridge defines no tools of its own. It forwards `tools/list` and
`tools/call` to the upstream server and passes the results back unchanged,
so the tools your agent sees are the ones Google publishes.

## Requirements

- Bun 1.4 or newer
- gcloud on PATH
- A Google account with access to Stitch

## Credentials

The bridge mints its token from Application Default Credentials:

```bash
gcloud auth application-default login
```

The helper runs `gcloud auth application-default print-access-token` and
uses the token it prints. Run the same command to see what it will get.

The bridge writes nothing to disk. Application Default Credentials live in
the file gcloud itself maintains.

## Install

```bash
cd mcp/stitch-mcp-bridge
bun install
```

## Run

```bash
bun run src/index.ts
```

The bridge logs `Connected to Google Stitch MCP.` to stderr once it is
ready. stdout carries the MCP protocol.

## Register it with your client

```json
{
  "mcpServers": {
    "stitch": {
      "command": "bun",
      "args": ["run", "/absolute/path/to/skills/mcp/stitch-mcp-bridge/src/index.ts"]
    }
  }
}
```

## Environment variables

| Variable | Meaning |
|---|---|
| `STITCH_MCP_URL` | upstream server URL. Defaults to `https://stitch.googleapis.com/mcp`. |
| `STITCH_TOKEN_HELPER` | path to a replacement token helper. Defaults to `src/token.ts`. |
| `GOOGLE_CLOUD_PROJECT` | quota project the built-in helper sends as `x-goog-user-project`. Falls back to `gcloud config get-value project`. |

A replacement token helper sends its own headers, quota project included,
because the bridge forwards the helper's headers unchanged.

## Token lifetime

The bridge runs the token helper once at startup and attaches the token it
returns to every upstream request. A Google access token lives about an hour,
so a session that runs longer than that starts failing with HTTP 401.
Restart the bridge to pick up a new token.

## See also

- [`../README.md`](../README.md) - the other bridges, the credential
  storage and the conventions they share.
