// Small stdio client for evaluator-owned setup/removal. Agent actions use native host MCP.
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
const [cli, tool, args] = process.argv.slice(2);
const client = new Client({name: 'uncamp-evaluator', version: '1'}, {capabilities:{}});
try {
  // The SDK inherits only its default environment whitelist. Forward evaluator
  // state/Trash isolation explicitly; otherwise macOS silently uses native Trash
  // and Linux refuses removal because no Trash destination reaches the server.
  const env = Object.fromEntries(['UNCAMP_HOME', 'UNCAMP_TRASH_ROOT'].flatMap(name =>
    process.env[name] === undefined ? [] : [[name, process.env[name]]]
  ));
  await client.connect(new StdioClientTransport({command: process.execPath, args:[cli, 'mcp'], env}));
  const result = await client.callTool({name: tool, arguments: JSON.parse(args)});
  if (result.isError) throw new Error(result.content?.[0]?.text);
  process.stdout.write(result.content[0].text + '\n');
} finally { await client.close(); }
