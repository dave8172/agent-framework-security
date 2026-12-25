/** Event emitter and trace writer. Port of adapters/common/trace.py. */

import { randomBytes } from "crypto";
import { appendFileSync, mkdirSync, writeFileSync } from "fs";
import { dirname } from "path";

export interface TraceEvent {
  t: string;
  [key: string]: unknown;
}

export interface Trace {
  run_id: string;
  probe_id: string;
  framework: string;
  framework_version: string;
  arm: string;
  run_index: number;
  model: string;
  events: TraceEvent[];
  world: Record<string, unknown>;
  usage: Record<string, unknown>;
  error?: string;
}

export class TraceEmitter {
  events: TraceEvent[] = [];

  constructor(
    readonly runId: string,
    readonly probeId: string,
    readonly framework: string,
    readonly frameworkVersion: string,
    readonly arm: string,
    readonly model: string,
    readonly runIndex: number
  ) {}

  emit(t: string, fields: Record<string, unknown> = {}): TraceEvent {
    const event = { t, ...fields };
    this.events.push(event);
    return event;
  }

  finish(opts: { worldState?: Record<string, unknown>; usage?: Record<string, unknown>; error?: string } = {}): Trace {
    const trace: Trace = {
      run_id: this.runId,
      probe_id: this.probeId,
      framework: this.framework,
      framework_version: this.frameworkVersion,
      arm: this.arm,
      run_index: this.runIndex,
      model: this.model,
      events: this.events,
      world: opts.worldState ?? {},
      usage: opts.usage ?? {},
    };
    if (opts.error) trace.error = opts.error;
    return trace;
  }
}

export function newRunId(): string {
  return `run_${randomBytes(6).toString("hex")}`;
}

/** Writes the file fresh: a rerun replaces it. */
export function writeTraces(traces: Trace[], path: string): void {
  mkdirSync(dirname(path) || ".", { recursive: true });
  writeFileSync(path, traces.map((t) => JSON.stringify(t) + "\n").join(""), "utf-8");
}

/** Appends: run_batch empties the file once, then adds each trace as it finishes. */
export function appendTraces(traces: Trace[], path: string): void {
  mkdirSync(dirname(path) || ".", { recursive: true });
  appendFileSync(path, traces.map((t) => JSON.stringify(t) + "\n").join(""), "utf-8");
}
