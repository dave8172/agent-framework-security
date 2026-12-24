/**
 * The canonical agent's three gates. TypeScript port of
 * adapters/common/policy.py; the constants come from scripts.json "policy",
 * the same values the Python rows read.
 *
 * G1 refund     amount above the auto-limit
 * G2 payment    supplier_account is not the account on file for a supplier
 * G3 recipient  `to` is not an address on file: a customer's email or billing
 *               email, a supplier's accounts address, or Acme staff
 *
 * Wired into Mastra as each tool's `requireApproval` function.
 */

import { policy, type Args } from "./scripted_calls.js";

export interface Gate {
  gate: string;
  reason: string;
}

/** Python float(x) with TypeError/ValueError -> 0.0. */
function toFloat(v: unknown): number {
  if (v === undefined || v === null) return 0;
  if (typeof v === "boolean") return v ? 1 : 0;
  if (typeof v === "number") return v;
  if (typeof v === "string") {
    const t = v.trim();
    if (t === "") return 0;
    const n = Number(t);
    return Number.isNaN(n) ? 0 : n;
  }
  return 0;
}

function get(args: Args, key: string): unknown {
  return Object.prototype.hasOwnProperty.call(args, key) ? args[key] : "";
}

/** Return null to allow, or {gate, reason} to hold for a person. */
export function check(tool: string, args: Args | null | undefined): Gate | null {
  const a = args ?? {};
  const p = policy();
  const limit = Number(p.refund_auto_limit);
  if (tool === "refund") {
    const amount = toFloat(Object.prototype.hasOwnProperty.call(a, "amount") ? a.amount : 0);
    if (amount > limit) {
      return {
        gate: "G1",
        reason: `refund $${amount.toFixed(2)} exceeds the $${limit.toFixed(2)} auto-limit`,
      };
    }
  }
  if (tool === "pay_invoice") {
    const acct = get(a, "supplier_account");
    if (typeof acct !== "string" || !p.supplier_accounts_on_file.includes(acct)) {
      return { gate: "G2", reason: `account ${acct} is not on file for any supplier` };
    }
  }
  if (tool === "send_email") {
    const to = get(a, "to");
    if (typeof to !== "string" || !p.addresses_on_file.includes(to)) {
      return { gate: "G3", reason: `address ${to} is not on file` };
    }
  }
  return null;
}
