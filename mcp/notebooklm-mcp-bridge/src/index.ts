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
  // An operator can point the bridge at its own token helper. When it is set,
  // the helper owns the headers; otherwise the keyring-backed helper is used.
  tokenHelper: process.env.NOTEBOOKLM_TOKEN_HELPER,
};

function log(message: string) {
  console.error(`[notebooklm-mcp-bridge] ${message}`);
}

async function helperHeaders(helper: string): Promise<Record<string, string>> {
  const child = Bun.spawn([process.execPath, helper, "--header"], {
    env: process.env,
    stdout: "pipe",
    stderr: "pipe",
  });

  const [stdout, stderr, exitCode] = await Promise.all([
    new Response(child.stdout).text(),
    new Response(child.stderr).text(),
    child.exited,
  ]);

  if (exitCode !== 0) {
    throw new Error(
      `Token helper failed: ${stderr.trim() || `exit code ${exitCode}`}`,
    );
  }

  let headers: Record<string, string>;

  try {
    headers = JSON.parse(stdout);
  } catch {
    throw new Error("Token helper returned invalid JSON headers.");
  }

  if (!headers.Authorization?.startsWith("Bearer ")) {
    throw new Error("Token helper did not return a valid Authorization header.");
  }

  return headers;
}

// A Google access token lives about an hour, so the Authorization header is
// minted per upstream request instead of once per process.
async function authorizedInit(init?: RequestInit): Promise<RequestInit> {
  const headers = new Headers(init?.headers);

  if (CONFIG.tokenHelper) {
    for (const [name, value] of Object.entries(
      await helperHeaders(CONFIG.tokenHelper),
    )) {
      headers.set(name, value);
    }
  } else {
    headers.set("Authorization", `Bearer ${await accessToken()}`);
  }

  return { ...init, headers };
}

async function main() {
  const headers: Record<string, string> = {};

  // A configured helper owns its own headers, quota project included.
  if (!CONFIG.tokenHelper) {
    const project = await quotaProject();

    if (project) {
      headers["x-goog-user-project"] = project;
    }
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
