import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { accessToken, quotaProject } from "./token.ts";

const CONFIG = {
  upstreamUrl: "https://notebook.googleapis.com/mcp",
};

function log(message: string) {
  console.error(`[notebooklm-mcp-bridge] ${message}`);
}

// A Google access token lives about an hour, so the Authorization header is
// minted per upstream request instead of once per process.
async function authorizedInit(init?: RequestInit): Promise<RequestInit> {
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${await accessToken()}`);

  return { ...init, headers };
}

async function main() {
  const project = await quotaProject();
  const headers: Record<string, string> = {};

  if (project) {
    headers["x-goog-user-project"] = project;
  }

  const upstreamTransport = new StreamableHTTPClientTransport(
    new URL(CONFIG.upstreamUrl),
    {
      requestInit: {
        headers,
      },
      fetch: async (url, init) => fetch(url, await authorizedInit(init)),
    },
  );

  const upstream = new Client(
    {
      name: "notebooklm-mcp-bridge",
      version: "1.0.0",
    },
    {
      capabilities: {},
    },
  );

  await upstream.connect(upstreamTransport);

  const downstream = new Server(
    {
      name: "gemini-notebook",
      version: "1.0.0",
    },
    {
      capabilities: {
        tools: {},
      },
    },
  );

  downstream.setRequestHandler(ListToolsRequestSchema, async () => {
    const result = await upstream.listTools();
    return { tools: result.tools };
  });

  downstream.setRequestHandler(CallToolRequestSchema, async (request) => {
    const { name, arguments: args } = request.params;

    return await upstream.callTool({
      name,
      arguments: args,
    });
  });

  const stdioTransport = new StdioServerTransport();

  await downstream.connect(stdioTransport);

  log("Connected to the Gemini Notebook MCP server.");
}

main().catch((error) => {
  log(error instanceof Error ? error.message : String(error));
  process.exit(1);
});
