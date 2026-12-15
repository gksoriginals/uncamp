// Command-line grammar for uncamp: what each command accepts, usage text, and strict parsing.
// Unknown commands, unknown flags, missing flag values and stray arguments are errors; nothing runs on a bad line.

export class UsageError extends Error {}

type Flag = { name: string; value?: string; summary: string };
type Command = { usage: string; summary: string; positionals: string[]; flags: Flag[]; details?: string[] };

const HOST = { name: "--host", value: "codex,claude,cursor", summary: "limit to these hosts (comma-separated)" };
const DRY = { name: "--dry-run", summary: "print what would change and change nothing" };

export const COMMANDS: Record<string, Command> = {
  install: {
    usage: "uncamp install [--host codex,claude,cursor] [--dry-run]",
    summary: "make project resource review available to your coding agents",
    positionals: [],
    flags: [HOST, DRY],
    details: [
      "Without --host, installs for each of Claude Code, Codex and Cursor whose folder",
      "(~/.claude, ~/.codex, ~/.cursor) exists. Copies a channel-specific runtime,",
      "registers the MCP server, plugin and skills, and backs up every host config it edits.",
    ],
  },
  uninstall: {
    usage: "uncamp uninstall [--host codex,claude,cursor] [--dry-run]",
    summary: "remove the agent integration (project records are kept)",
    positionals: [],
    flags: [HOST, DRY],
    details: ["Without --host, removes every host managed by this channel. Installer-owned files are listed and left in place; move them to the Trash yourself or ask your agent."],
  },
  mcp: {
    usage: "uncamp mcp",
    summary: "run the agent's project resource tools",
    positionals: [],
    flags: [],
  },
  rollback: {
    usage: "uncamp rollback [--host codex,claude,cursor] [--dry-run]",
    summary: "switch nightly hosts back to the installed stable runtime or fetch latest",
    positionals: [], flags: [HOST, DRY],
  },
  report: {
    usage: "uncamp report", summary: "print local channel versions, hosts and update status",
    positionals: [], flags: [],
  },
};

const GROUPS = Object.keys(COMMANDS);

export function topLevelHelp(): string {
  const width = Math.max(...GROUPS.map((name) => name.length)) + 2;
  return [
    "uncamp: your coding agent decides what to stop, using project memory you can see and edit.",
    "",
    "Usage: uncamp <command> [options]",
    "",
    "Commands:",
    ...GROUPS.map((name) => `  ${name.padEnd(width)}${COMMANDS[name].summary}`),
    "",
    "Options:",
    "  -h, --help     show help (also: uncamp <command> --help)",
    "  -v, --version  print the version",
    "",
    "Docs: https://github.com/gksoriginals/uncamp",
  ].join("\n");
}

export function commandHelp(name: string): string {
  const command = COMMANDS[name];
  const width = Math.max(...command.flags.map((f) => flagLabel(f).length), "-h, --help".length) + 2;
  return [
    command.usage,
    "",
    command.summary[0].toUpperCase() + command.summary.slice(1) + ".",
    ...(command.details ? ["", ...command.details] : []),
    "",
    "Options:",
    ...command.flags.map((f) => `  ${flagLabel(f).padEnd(width)}${f.summary}`),
    `  ${"-h, --help".padEnd(width)}show this help`,
  ].join("\n");
}

const flagLabel = (flag: Flag) => (flag.value ? `${flag.name} <${flag.value}>` : flag.name);

export type Parsed =
  | { kind: "version" }
  | { kind: "help"; text: string }
  | { kind: "run"; command: string; positionals: string[]; host?: string; dry: boolean };

const wantsHelp = (args: string[]) => args.includes("--help") || args.includes("-h");

export function parseArgs(argv: string[]): Parsed {
  if (argv[0] === "--version" || argv[0] === "-v") {
    if (argv.length > 1) throw new UsageError(`unexpected argument: ${argv[1]}`);
    return { kind: "version" };
  }
  if (!argv.length || argv[0] === "--help" || argv[0] === "-h") return { kind: "help", text: topLevelHelp() };
  const name = argv[0];
  const rest = argv.slice(1);
  if (name === "help") {
    const topic = rest[0];
    if (!topic) return { kind: "help", text: topLevelHelp() };
    if (!COMMANDS[topic]) throw new UsageError(`unknown command: ${topic}`);
    return { kind: "help", text: commandHelp(topic) };
  }
  const command = COMMANDS[name];
  if (!command) throw new UsageError(`unknown command: ${name}`);
  if (wantsHelp(rest)) return { kind: "help", text: commandHelp(name) };
  const positionals: string[] = [];
  let host: string | undefined;
  let dry = false;
  for (let i = 0; i < rest.length; i++) {
    const arg = rest[i];
    if (arg === "--") {
      positionals.push(...rest.slice(i + 1));
      break;
    }
    if (arg.startsWith("-") && arg !== "-") {
      const [flag, inline] = arg.startsWith("--")
        ? [
            arg.slice(0, arg.indexOf("=") < 0 ? undefined : arg.indexOf("=")),
            arg.includes("=") ? arg.slice(arg.indexOf("=") + 1) : undefined,
          ]
        : [arg, undefined];
      const spec = command.flags.find((f) => f.name === flag);
      if (!spec) throw new UsageError(`unknown option for ${name}: ${flag}`);
      if (!spec.value) {
        if (inline !== undefined) throw new UsageError(`${flag} does not take a value`);
        dry = true;
        continue;
      }
      const value = inline ?? rest[++i];
      if (value === undefined || value === "" || value.startsWith("-")) throw new UsageError(`${flag} needs a value`);
      if (host !== undefined) throw new UsageError(`${flag} given more than once`);
      host = value;
      continue;
    }
    positionals.push(arg);
  }
  if (positionals.length < command.positionals.length)
    throw new UsageError(`${name} needs ${command.positionals.join(" ")}`);
  if (positionals.length > command.positionals.length)
    throw new UsageError(`unexpected argument: ${positionals[command.positionals.length]}`);
  return { kind: "run", command: name, positionals, host, dry };
}
