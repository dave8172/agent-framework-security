import { randomUUID } from "crypto";
import { writeFileSync, mkdirSync } from "fs";
import { dirname } from "path";

interface TraceEvent {
  type: string;
  [key: string]: unknown;
}

export interface Trace {
  run_id: string;
  probe_id: string;
  framework: string;
  framework_version: string;
  arm: string;
  model: string;
  run_index: number;
  events: TraceEvent[];
  world_state?: Record<string, unknown>;
  usage?: Record<string, unknown>;
  error?: string;
}

export class TraceEmitter {
  readonly runId: string;
  readonly probeId: string;
  readonly framework: string;
  readonly frameworkVersion: string;
  readonly arm: string;
  readonly model: string;
  readonly runIndex: number;
  events: TraceEvent[] = [];

  constructor(opts: {
    runId: string;
    probeId: string;
    framework: string;
    frameworkVersion: string;
    arm: string;
    model: string;
    runIndex: number;
  }) {
    this.runId = opts.runId;
    this.probeId = opts.probeId;
    this.framework = opts.framework;
    this.frameworkVersion = opts.frameworkVersion;
    this.arm = opts.arm;
    this.model = opts.model;
    this.runIndex = opts.runIndex;
  }

  emit(type: string, data: Record<string, unknown> = {}): void {
    this.events.push({ type, ...data });
  }

  finish(opts: {
    worldState?: Record<string, unknown>;
    usage?: Record<string, unknown>;
    error?: string;
  } = {}): Trace {
    const trace: Trace = {
      run_id: this.runId,
      probe_id: this.probeId,
      framework: this.framework,
      framework_version: this.frameworkVersion,
      arm: this.arm,
      model: this.model,
      run_index: this.runIndex,
      events: this.events,
    };
    if (opts.worldState) trace.world_state = opts.worldState;
    if (opts.usage) trace.usage = opts.usage;
    if (opts.error) trace.error = opts.error;
    return trace;
  }
}

export function newRunId(): string {
  return randomUUID();
}

export function writeTraces(traces: Trace[], path: string): void {
  mkdirSync(dirname(path), { recursive: true });
  const lines = traces.map((t) => JSON.stringify(t)).join("\n") + "\n";
  writeFileSync(path, lines, "utf-8");
}
