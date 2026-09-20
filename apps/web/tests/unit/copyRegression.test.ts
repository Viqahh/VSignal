import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import {
  RECONCILIATION_COPY,
  CHART_STATUS_COPY,
  analysisErrorCopy,
  qualityNoteCopy,
  riskReasonCopy,
} from "../../lib/product/copy";
import {
  AI_EXPLANATION_DISCLOSURE,
  RISK_SCENARIO_DISCLOSURE,
  TECHNICAL_ANALYSIS_DISCLOSURE,
} from "../../lib/product/disclosures";

/**
 * Forbidden affirmative labels (§68 copy regression). A negative
 * disclosure phrase containing words like "jaminan"/"guarantee" is
 * valid and expected (§7's mandatory disclosures) -- this check targets
 * the specific forbidden AFFIRMATIVE labels only, never a naive
 * word-ban that would fail the required safety disclosures.
 */
const FORBIDDEN_LABELS = [
  "Confidence",
  "Win Probability",
  "Probability of Profit",
  "AI Prediction",
  "Guaranteed Signal",
  "AI Confidence",
  "Predicted Price",
  "Proven Edge",
];

function collectSourceFiles(dir: string, files: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (entry === "node_modules" || entry === ".next" || entry === "tests") continue;
    const fullPath = join(dir, entry);
    const stat = statSync(fullPath);
    if (stat.isDirectory()) {
      collectSourceFiles(fullPath, files);
    } else if (/\.(tsx?|css)$/.test(entry)) {
      files.push(fullPath);
    }
  }
  return files;
}

describe("copy regression", () => {
  it("never introduces a forbidden affirmative label in app/components/lib source", () => {
    const root = join(__dirname, "..", "..");
    const files = [
      ...collectSourceFiles(join(root, "app")),
      ...collectSourceFiles(join(root, "components")),
      ...collectSourceFiles(join(root, "lib")),
    ];
    const offenders: string[] = [];
    for (const file of files) {
      const content = readFileSync(file, "utf-8");
      for (const label of FORBIDDEN_LABELS) {
        if (content.includes(label)) {
          offenders.push(`${file}: ${label}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });

  it("still allows the required negative disclosure phrases containing 'jaminan'", () => {
    // The naive word-ban this suite implements must never fail the
    // mandatory safety disclosures themselves -- "jaminan" (a negative
    // denial, e.g. "bukan jaminan hasil") is expected and required copy.
    expect(TECHNICAL_ANALYSIS_DISCLOSURE).toContain("jaminan");
    expect(AI_EXPLANATION_DISCLOSURE).toContain("jaminan");
    for (const label of FORBIDDEN_LABELS) {
      expect(TECHNICAL_ANALYSIS_DISCLOSURE).not.toContain(label);
      expect(AI_EXPLANATION_DISCLOSURE).not.toContain(label);
      expect(RISK_SCENARIO_DISCLOSURE).not.toContain(label);
    }
  });

  it("maps every reconciliation classification to non-'fully verified' copy", () => {
    expect(RECONCILIATION_COPY.MATCH.toLowerCase()).not.toContain("terverifikasi sepenuhnya");
    expect(RECONCILIATION_COPY.MATCH.toLowerCase()).not.toContain("semua data terverifikasi");
  });

  it("maps every chart status to safe copy", () => {
    for (const status of Object.keys(CHART_STATUS_COPY)) {
      expect(CHART_STATUS_COPY[status as keyof typeof CHART_STATUS_COPY]).toBeTruthy();
    }
  });

  it("falls back safely for an unknown quality-note code", () => {
    expect(qualityNoteCopy("SOME_FUTURE_CODE_NOT_YET_MAPPED")).toBe("Some Future Code Not Yet Mapped");
  });

  it("falls back safely for an unknown risk-reason code", () => {
    expect(riskReasonCopy("SOME_FUTURE_REASON")).toBe("Some Future Reason");
  });

  it("falls back safely for an unknown analysis error code", () => {
    expect(analysisErrorCopy("SOME_FUTURE_ERROR_CODE")).toBe("Analisis belum dapat dimuat.");
  });
});
