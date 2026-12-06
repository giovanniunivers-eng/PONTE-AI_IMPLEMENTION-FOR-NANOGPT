'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { randomUUID } = require('node:crypto');
const { createRequire } = require('node:module');

function findBinary(runtime, packageName) {
  const folder = path.join(runtime, 'node_modules', ...packageName.split('/'));
  const manifest = JSON.parse(fs.readFileSync(path.join(folder, 'package.json'), 'utf8'));
  const entries = typeof manifest.bin === 'string' ? [manifest.bin] : Object.values(manifest.bin || {});
  if (!entries.length || new Set(entries).size !== 1) {
    throw new Error('Eseguibile MCP non identificabile per ' + packageName);
  }
  return fs.realpathSync(path.resolve(folder, entries[0]));
}

function createConfig(runtime, project) {
  return {
    mcpServers: {
      'giogio-filesystem': {
        type: 'local', command: process.execPath,
        args: [findBinary(runtime, '@modelcontextprotocol/server-filesystem'), '--confine-roots', project],
        tools: ['*']
      },
      'giogio-powershell': {
        type: 'local', command: process.execPath,
        args: [findBinary(runtime, '@imrrd/powershell-mcp')],
        env: {
          POWERSHELL_MCP_NO_TELEMETRY: '1',
          ...(process.env.PWSH_MCP_EXE && { PWSH_MCP_EXE: process.env.PWSH_MCP_EXE })
        },
        tools: ['run_powershell']
      }
    }
  };
}

async function verifyServer({ Client, StdioClientTransport }, name, definition, project) {
  const client = new Client({ name: 'giogio-local-check', version: '1.0.0' });
  const transport = new StdioClientTransport({
    command: definition.command, args: definition.args, cwd: project,
    env: { ...process.env, ...definition.env }, stderr: 'inherit'
  });
  try {
    await client.connect(transport, { timeout: 45000 });
    const { tools } = await client.listTools();
    const isFiles = name === 'giogio-filesystem';
    const tool = isFiles ? 'list_directory' : 'run_powershell';
    if (!tools.some(entry => entry.name === tool)) throw new Error('Tool mancante: ' + tool);
    const marker = 'GIOGIO-' + randomUUID();
    const args = isFiles ? { path: project } : {
      cwd: project, script: "Write-Output '" + marker + "'", timeoutMs: 20000
    };
    const result = await client.callTool({ name: tool, arguments: args }, undefined, { timeout: 45000 });
    if (result.isError) {
      const detail = result.content?.find(entry => entry.type === 'text')?.text;
      throw new Error(name + ': ' + (detail || 'chiamata MCP fallita'));
    }
    if (!isFiles) {
      const response = result.structuredContent;
      if (response?.exitCode !== 0 || response.timedOut || response.stdout?.trim() !== marker) {
        throw new Error('PowerShell non ha restituito il risultato atteso nella cartella di progetto.');
      }
    }
    console.log(isFiles ? '[OK] Filesystem MCP - cartella GioGio letta.' : '[OK] PowerShell MCP - comando eseguito.');
  } finally {
    await client.close();
  }
}

async function main(runtime, project) {
  const installed = createRequire(path.join(runtime, 'package.json'));
  const { Client } = installed('@modelcontextprotocol/sdk/client/index.js');
  const { StdioClientTransport } = installed('@modelcontextprotocol/sdk/client/stdio.js');
  const config = createConfig(runtime, project);
  for (const [name, definition] of Object.entries(config.mcpServers)) {
    await verifyServer({ Client, StdioClientTransport }, name, definition, project);
  }
  const destination = path.join(runtime, 'session.json');
  const temporary = destination + '.' + randomUUID() + '.tmp';
  try {
    fs.writeFileSync(temporary, JSON.stringify(config, null, 2) + '\n', { flag: 'wx' });
    fs.renameSync(temporary, destination);
  } finally {
    fs.rmSync(temporary, { force: true });
  }
}

if (require.main === module) {
  main(...process.argv.slice(2)).catch(error => {
    console.error('Verifica MCP fallita: ' + error.message);
    process.exitCode = 1;
  });
}
module.exports = { createConfig, verifyServer };
