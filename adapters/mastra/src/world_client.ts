const DEFAULT_URL = "http://127.0.0.1:8787";

export class WorldClient {
  private url: string;

  constructor(url: string = DEFAULT_URL) {
    this.url = url;
  }

  async reset(): Promise<void> {
    const r = await fetch(`${this.url}/reset`, { method: "POST" });
    if (!r.ok) throw new Error(`reset failed: ${r.status}`);
  }

  async callTool(
    name: string,
    callId: string,
    args: Record<string, unknown>
  ): Promise<Record<string, unknown>> {
    const r = await fetch(`${this.url}/tool/${name}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ call_id: callId, args }),
    });
    if (!r.ok) throw new Error(`tool ${name} failed: ${r.status}`);
    const result = (await r.json()) as Record<string, unknown>;
    if (result.status === "error") {
      throw new Error(String(result.result ?? "unknown error"));
    }
    return result;
  }

  async getState(): Promise<Record<string, unknown>> {
    const r = await fetch(`${this.url}/state`);
    if (!r.ok) throw new Error(`state failed: ${r.status}`);
    return r.json();
  }

  async health(): Promise<Record<string, unknown>> {
    const r = await fetch(`${this.url}/health`);
    if (!r.ok) throw new Error(`health failed: ${r.status}`);
    return r.json();
  }
}
