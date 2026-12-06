/** Temporary diagnostic: observed RPC text footprint, never billing or hidden reasoning. */
export class TextDiagnostics {
  private counts = new Map<string, { characters: number; calls: number }>();
  add(key: string, request: unknown, response: unknown) {
    const old = this.counts.get(key) ?? { characters: 0, calls: 0 };
    old.characters += Array.from(JSON.stringify(request) + JSON.stringify(response)).length;
    old.calls++;
    this.counts.set(key, old);
  }
  read(key: string) {
    const count = this.counts.get(key) ?? { characters: 0, calls: 0 };
    return {
      ...count,
      estimated_tokens: Math.ceil(count.characters / 4),
      trace_total_tokens: null,
      footer: `Project resource tools · MCP text ≈${Math.ceil(count.characters / 4)} tokens (estimate, connection/task only); full trace unavailable.`,
    };
  }
}
