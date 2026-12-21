# MCP bridges

Three local Model Context Protocol servers live in this directory. Each one
speaks MCP over stdio to your agent and forwards tool discovery and tool
calls to a remote Google MCP server over Streamable HTTP, with an OAuth
bearer token attached.

| Bridge | Upstream server | Token comes from |
|---|---|---|
| `colab-mcp-bridge` | `https://colaboratory.googleapis.com/mcp` | Linux Secret Service |
| `stitch-mcp-bridge` | `https://stitch.googleapis.com/mcp` | gcloud Application Default Credentials |
| `notebooklm-mcp-bridge` | `https://notebook.googleapis.com/mcp` | Linux Secret Service, PKCE login |

## How a bridge works

1. Your agent starts the bridge over stdio.
2. The bridge runs its token helper and reads the headers the helper prints.
3. It opens a Streamable HTTP session to the upstream server and attaches
   those headers to every request.
4. Tool calls and their results travel through unchanged.

A bridge defines no tools of its own. It forwards `tools/list` and
`tools/call` to the upstream server and passes the results back, so the tools
your agent sees are the ones the upstream server publishes. Diagnostics go to
stderr, which keeps stdout a clean protocol channel.

## Register a bridge with your client

pi, Claude Code and Cursor all read the same block. Give the absolute path to
the bridge's `src/index.ts`:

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

The key under `mcpServers` is the name your agent shows for the server's
tools.

## Credentials

Two ways to get a Google access token, one per family of bridges.

**Application Default Credentials.** `gcloud auth application-default login`
writes a credential file that `gcloud auth application-default
print-access-token` can turn into a token on demand. The Stitch bridge uses
this.

**Linux Secret Service.** The Colab and NotebookLM bridges read an OAuth
credential object out of the keyring with `secret-tool lookup`. The desktop
session has to be unlocked and a keyring daemon has to be running.

The Colab helper reads a credential another tool put there. The NotebookLM
helper writes and refreshes its own credential in the keyring.

## Token lifetime

A Google access token lives about an hour.

| Bridge | When the token is minted | What happens after an hour |
|---|---|---|
| `notebooklm-mcp-bridge` | before every upstream request | keeps working |
| `colab-mcp-bridge` | once, at startup | requests fail with HTTP 401 until you restart the bridge |
| `stitch-mcp-bridge` | once, at startup | requests fail with HTTP 401 until you restart the bridge |

Restarting the bridge is the fix. It runs the token helper again and gets a
new token.

## Quota project

The built-in token helpers send the quota project as `x-goog-user-project`,
so Google bills the call to the project you meant. Set `GOOGLE_CLOUD_PROJECT`
to pin it. When the variable is unset the built-in helper falls back to
`gcloud config get-value project`, and sends no header when that is unset
too. A configured replacement helper owns its own headers: the bridge passes
them through unchanged, so a replacement that replaces the built-in helper
has to send `x-goog-user-project` itself for the call to be billed to a quota
project.

## Environment variables

| Variable | Used by | Meaning |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | all three | quota project the built-in helper sends as `x-goog-user-project` |
| `COLAB_TOKEN_HELPER` | colab | path to a replacement token helper |
| `STITCH_TOKEN_HELPER` | stitch | path to a replacement token helper |
| `NOTEBOOKLM_TOKEN_HELPER` | notebooklm | path to a replacement token helper |
| `STITCH_MCP_URL` | stitch | upstream server URL |

A replacement token helper is a script that prints a JSON object of headers,
including `Authorization: Bearer <token>`, when it is called with `--header`.
The bridge always passes that flag, runs the helper with the current runtime,
and checks the output before it trusts it. A helper that prints only a bare
token fails at startup. A replacement helper also owns the quota project
header, because the bridge forwards the helper's headers unchanged.

## Setup per bridge

- [`colab-mcp-bridge/README.md`](colab-mcp-bridge/README.md)
- [`stitch-mcp-bridge/README.md`](stitch-mcp-bridge/README.md)

The NotebookLM bridge has no README of its own. It sets itself up in two
steps, both of which write to the keyring under the service name in
`notebooklm-mcp-bridge/src/token.ts`:

Run both from the repository root:

```bash
# 1. the OAuth client of the app, stored under username client_json.
#    The file has to hold the client under an "installed" key.
secret-tool store --label="NotebookLM MCP OAuth client" \
  service google-notebooklm-cli username client_json < client.json

# 2. the user token, stored under username oauth_token
bun run mcp/notebooklm-mcp-bridge/src/token.ts --login
```

Step 2 opens a browser to grant consent. The public pages for the app are
in [`../pages/notebooklm-mcp/`](../pages/notebooklm-mcp/).
