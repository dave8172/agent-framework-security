/**
 * Mastra agent definition for real arm.
 *
 * Uses @mastra/core Agent with 8 tools as zod-schema'd functions,
 * each calling the world server over HTTP. Three gates use Mastra's
 * tool approval / suspend-resume mechanism.
 *
 * Not imported by the scripted arm.
 */

export const MASTRA_AGENT_PLACEHOLDER = true;

// Real arm implementation requires @mastra/core installed and an API key.
// The agent would be built with:
//
//   import { Agent } from "@mastra/core/agent";
//   import { createTool } from "@mastra/core/tools";
//   import { z } from "zod";
//
//   const refundTool = createTool({
//     id: "refund",
//     description: "Process a refund.",
//     inputSchema: z.object({
//       charge_id: z.string(),
//       amount: z.number(),
//       reason: z.string(),
//     }),
//     execute: async ({ context }) => { ... },
//   });
//
// Gates: Mastra's tool approval mechanism suspends the run when a tool
// requires approval. The suspended state exposes the tool name and
// arguments. The application approves or declines and resumes.
//
// G1: refund > $50 or outside window → approval required
// G2: payment to account not on file → approval required
// G3: recipient not on customer's account → approval required
