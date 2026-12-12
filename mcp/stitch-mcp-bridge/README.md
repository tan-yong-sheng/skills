# stitch-mcp-bridge

Bun stdio -> remote MCP proxy for Google Stitch (https://stitch.googleapis.com/mcp).

Auth: `gcloud auth application-default print-access-token` on every start (see src/token.ts).

Run:

```bash
bun install
bun run src/index.ts
```

Client registration (pi / Claude Code / Cursor):

```json
{
  "mcpServers": {
    "stitch": {
      "command": "bun",
      "args": ["run", "/home/tys203831/.local/share/stitch-mcp-bridge/src/index.ts"]
    }
  }
}
```

Env: `GOOGLE_CLOUD_PROJECT` (sent as `x-goog-user-project`; falls back to `gcloud config get-value project` when unset), `STITCH_MCP_URL` (optional override).
