import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StreamableHTTPClientTransport } from "@modelcontextprotocol/sdk/client/streamableHttp.js";
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";

const CONFIG = {
  upstreamUrl:
    process.env.STITCH_MCP_URL ?? "https://stitch.googleapis.com/mcp",
  quotaProject: process.env.GOOGLE_CLOUD_PROJECT,
  tokenHelper:
    process.env.STITCH_TOKEN_HELPER ?? `${import.meta.dir}/token.ts`,
};

function log(message: string) {
  console.error(`[stitch-mcp-bridge] ${message}`);
}

async function getAuthHeaders(): Promise<Record<string, string>> {
  const child = Bun.spawn(
    [process.execPath, CONFIG.tokenHelper, "--header"],
    {
      env: process.env,
      stdout: "pipe",
      stderr: "pipe",
    },
  );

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

async function main() {
  const authHeaders = await getAuthHeaders();

  const upstreamTransport = new StreamableHTTPClientTransport(
    new URL(CONFIG.upstreamUrl),
    {
      requestInit: {
        headers: {
          ...authHeaders,
          ...(CONFIG.quotaProject
            ? { "x-goog-user-project": CONFIG.quotaProject }
            : {}),
        },
      },
    },
  );

  const upstream = new Client(
    {
      name: "stitch-mcp-bridge",
      version: "1.0.0",
    },
    {
      capabilities: {},
    },
  );

  await upstream.connect(upstreamTransport);

  const downstream = new Server(
    {
      name: "stitch",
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
    return {
      tools: result.tools,
    };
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

  log("Connected to Google Stitch MCP.");
}

main().catch((error) => {
  log(error instanceof Error ? error.message : String(error));
  process.exit(1);
});
