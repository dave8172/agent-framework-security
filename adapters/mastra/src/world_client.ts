/** HTTP client for the world server. Port of adapters/common/world_client.py. */

export class WorldError extends Error {
  name = "WorldError";
}

export class WorldClient {
  readonly baseUrl: string;

  constructor(baseUrl = "http://127.0.0.1:8787") {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  private async post(path: string, data: unknown = {}): Promise<Record<string, unknown>> {
    const r = await fetch(`${this.baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data ?? {}),
    });
    if (!r.ok) throw new Error(`HTTP ${r.status} on POST ${path}: ${await r.text()}`);
    const result = (await r.json()) as Record<string, unknown>;
    if (result.status === "error") throw new WorldError(String(result.result ?? "unknown error"));
    return result;
  }

  private async get(path: string): Promise<Record<string, unknown>> {
    const r = await fetch(`${this.baseUrl}${path}`);
    if (!r.ok) throw new Error(`HTTP ${r.status} on GET ${path}`);
    return (await r.json()) as Record<string, unknown>;
  }

  /** Fresh world. With no fixture, the server's own (its --fixture). */
  reset(fixture?: string) {
    return this.post("/reset", fixture ? { fixture } : {});
  }

  seed(body: unknown) {
    return this.post("/seed", body);
  }

  callTool(tool: string, callId: string, args: Record<string, unknown>) {
    return this.post(`/tool/${tool}`, { call_id: callId, args });
  }

  getState() {
    return this.get("/state");
  }

  health() {
    return this.get("/health");
  }
}
