import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";
import { PacingSummarySchema } from "../src/schemas/pacing-meta";
import { RenderPropsSchema } from "../src/schemas/render-props";

describe("PacingSummary & RenderProps D4 Zod Parity", () => {
  const samplePath = path.resolve(__dirname, "../src/fixtures/render_props.sample.json");
  const loadSample = () => JSON.parse(fs.readFileSync(samplePath, "utf-8"));

  const validSummary = {
    peakEndOk: true,
    zeigarnikGaps: 0,
    attentionStagnationCount: 1,
    subtitleOverloadCount: 0,
    warningCount: 1,
  };

  it("parses valid camelCase PacingSummary", () => {
    const parsed = PacingSummarySchema.parse(validSummary);
    expect(parsed.peakEndOk).toBe(true);
    expect(parsed.attentionStagnationCount).toBe(1);
  });

  it("accepts legacy render_props without pacingSummary, null, and valid object", () => {
    const legacy = loadSample();
    expect(legacy.pacingSummary).toBeUndefined();
    expect(RenderPropsSchema.parse(legacy).pacingSummary).toBeUndefined();

    const withNull = { ...loadSample(), pacingSummary: null };
    expect(RenderPropsSchema.parse(withNull).pacingSummary).toBeNull();

    const withSummary = { ...loadSample(), pacingSummary: validSummary };
    const parsed = RenderPropsSchema.parse(withSummary);
    expect(parsed.pacingSummary).toEqual(validSummary);
  });

  it("rejects snake_case, extra keys, negative ints, floats, and wrong types", () => {
    const invalidSummaries: unknown[] = [
      { ...validSummary, peak_end_ok: true },
      { ...validSummary, generatedAt: "2026-12-03T00:00:00Z" },
      { ...validSummary, zeigarnikGaps: -1 },
      { ...validSummary, warningCount: 1.5 },
      { ...validSummary, peakEndOk: "true" },
      { peakEndOk: true },
    ];

    for (const bad of invalidSummaries) {
      expect(() => PacingSummarySchema.parse(bad)).toThrow();
      expect(() =>
        RenderPropsSchema.parse({ ...loadSample(), pacingSummary: bad })
      ).toThrow();
    }

    // snake_case key at RenderProps root must also fail strict schema
    expect(() =>
      RenderPropsSchema.parse({ ...loadSample(), pacing_summary: validSummary })
    ).toThrow();
  });
});
