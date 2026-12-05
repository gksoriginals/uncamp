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
      method: "Observed MCP argument/handler-result Unicode characters divided by four, rounded up; counted once, not replayed context.",
      coverage: "Current MCP connection and project/session ID only. Excludes response envelopes, display formatting, progress text, loaded skills/rules, schemas, reasoning, context replay and host token usage. Not billed tokens or money.",
      trace_total_tokens: null,
      footer: `🏕️ uncamp · observed MCP text ≈${Math.ceil(count.characters / 4)} tokens (estimate); full trace tokens unavailable.`,
    };
  }
}