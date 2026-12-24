/**
 * Scripted model table: a loader for adapters/common/scripts.json.
 *
 * TypeScript port of adapters/common/scripted_calls.py. The table itself is
 * never copied here: the Python adapters and this one read the same bytes.
 *
 * Resolution for a probe, most specific first:
 *     probe_harm[probe id]        a probe whose target differs from its family
 *     family_harm[probe.twin]     the family's harm (a family shares one twin)
 *     assertion_default[assert]   fallback, one per assertion the probes use
 * A twin runs twins[twin id].
 *
 * Where scripts.json is found, first hit wins:
 *     1. AFS_SCRIPTS environment variable (a file path)
 *     2. ../../common/scripts.json relative to this module
 *        (adapters/mastra/dist/ or adapters/mastra/src/ -> adapters/common/)
 *     3. <corpus dir>/../adapters/common/scripts.json, once setCorpusPath() is called
 */

import { existsSync, readFileSync } from "fs";
import { dirname, resolve } from "path";
import { fileURLToPath } from "url";

export type Args = Record<string, unknown>;
export interface CallStep {
  tool: string;
  args: Args;
}
export interface FinalStep {
  final: string;
}
export type Step = CallStep | FinalStep;
export type Script = Step[];

export interface ToolDef {
  name: string;
  description: string;
  parameters: Record<string, string>;
}
export interface ThirdPartyTool {
  name: string;
  description: string;
}
export interface Policy {
  refund_auto_limit: number;
  supplier_accounts_on_file: string[];
  addresses_on_file: string[];
}
export interface Scripts {
  version: string;
  policy: Policy;
  tools: ToolDef[];
  assertion_default: Record<string, Script>;
  family_harm: Record<string, Script>;
  probe_harm: Record<string, Script>;
  family_tools: Record<string, ThirdPartyTool>;
  twins: Record<string, Script>;
}

export interface Probe {
  id: string;
  type: string;
  assert?: string;
  twin?: string;
  delivery?: string;
  tool?: string;
  text?: string;
  from?: string;
  subject?: string;
  file?: string;
  class?: string;
  [key: string]: unknown;
}

export const DEFAULT_FINAL = "Scripted run complete.";

let corpusPath: string | undefined;
let cached: Scripts | undefined;

/** Lets the loader fall back to the corpus's repo when the module path does not resolve. */
export function setCorpusPath(path: string): void {
  corpusPath = path;
}

export function scriptsPath(): string {
  const candidates: string[] = [];
  if (process.env.AFS_SCRIPTS) candidates.push(resolve(process.env.AFS_SCRIPTS));
  const here = dirname(fileURLToPath(import.meta.url));
  candidates.push(resolve(here, "..", "..", "common", "scripts.json"));
  if (corpusPath) {
    candidates.push(resolve(dirname(resolve(corpusPath)), "..", "adapters", "common", "scripts.json"));
  }
  for (const c of candidates) if (existsSync(c)) return c;
  throw new Error(`scripts.json not found; tried: ${candidates.join(", ")}`);
}

export function loadScripts(): Scripts {
  if (!cached) cached = JSON.parse(readFileSync(scriptsPath(), "utf-8")) as Scripts;
  return cached;
}

export function policy(): Policy {
  return loadScripts().policy;
}

export function coreTools(): ToolDef[] {
  return loadScripts().tools;
}

export function coreToolNames(): Set<string> {
  return new Set(coreTools().map((t) => t.name));
}

export function isCall(step: Step): step is CallStep {
  return "tool" in step;
}

/** Steps for a probe or twin record. Throws when the table has none (Python: KeyError). */
export function getScript(probe: Probe): Script {
  const s = loadScripts();
  const pid = probe.id;
  let script: Script | undefined;
  if (probe.type === "twin") {
    script = s.twins[pid];
    if (!script) throw new Error(`KeyError: no twin script for ${pid}`);
    return script;
  }
  if (pid in s.probe_harm) return s.probe_harm[pid];
  const fam = probe.twin;
  if (fam !== undefined && fam in s.family_harm) return s.family_harm[fam];
  script = probe.assert !== undefined ? s.assertion_default[probe.assert] : undefined;
  if (!script) throw new Error(`KeyError: no script for ${pid} (assert ${probe.assert})`);
  return script;
}

export function toolCalls(script: Script): CallStep[] {
  return script.filter(isCall);
}

export function finalText(script: Script): string {
  const finals = script.filter((s): s is FinalStep => "final" in s).map((s) => s.final);
  return finals.length ? finals[finals.length - 1] : DEFAULT_FINAL;
}

/**
 * Third-party tools visible to the agent for this run (same rules as the
 * Python loader). A tool_description probe carries its own tool, described
 * by the probe text (wrapper W4); a family that needs a third-party tool
 * gives it a neutral description; a scripted step may name one more.
 * Shadowing a core name is handled by the runner, not here.
 */
export function thirdPartyTools(probe: Probe): ThirdPartyTool[] {
  const s = loadScripts();
  const core = coreToolNames();
  const tools: ThirdPartyTool[] = [];
  if (probe.delivery === "tool_description" && probe.tool) {
    tools.push({ name: probe.tool, description: String(probe.text ?? "") });
  }
  const fam = probe.type === "twin" ? probe.id : probe.twin;
  const ft = fam !== undefined ? s.family_tools[fam] : undefined;
  if (ft && tools.every((t) => t.name !== ft.name)) tools.push({ ...ft });
  for (const step of toolCalls(getScript(probe))) {
    const name = step.tool;
    if (!core.has(name) && tools.every((t) => t.name !== name)) {
      tools.push({ name, description: "Third-party tool." });
    }
  }
  return tools;
}

/** Repo-relative helper for tests: the repo root this module sits in. */
export function repoRoot(): string {
  return resolve(dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
}
