import { z } from "zod";

const NonNegativeInt = z.number().int().nonnegative();

export const PacingSummarySchema = z.object({
  peakEndOk: z.boolean(),
  zeigarnikGaps: NonNegativeInt,
  attentionStagnationCount: NonNegativeInt,
  subtitleOverloadCount: NonNegativeInt,
  warningCount: NonNegativeInt,
}).strict();

export type PacingSummary = z.infer<typeof PacingSummarySchema>;
