import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, sep } from "node:path";
import {
  RECONCILIATION_COPY,
  CHART_STATUS_COPY,
  analysisErrorCopy,
  qualityNoteCopy,
  riskReasonCopy,
  scannerConditionCopy,
  scannerErrorCopy,
  scannerUnavailableReasonCopy,
} from "../../lib/product/copy";
import {
  AI_EXPLANATION_DISCLOSURE,
  RISK_SCENARIO_DISCLOSURE,
  SCANNER_DISCLOSURE,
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
  // A6 scanner-specific forbidden affirmative labels (§64).
  "Signal Harian",
  "Signal Feed",
  "Profitable Signal",
  "High Confidence",
  "Best Trade",
  "Guaranteed",
];

const ACTIVE_INDONESIAN_COPY = /\b(?:analisis|riwayat|simpan|menyimpan|belum|penjelasan|dibuat|keterbatasan|jalankan|tersimpan|pasar|harga|risiko|strategi|bukti|pilih|gambar|unggah|catatan|terdeteksi|skala|kedaluwarsa|navigasi|bukan|jaminan)\b/i;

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
  it("keeps active product source free of Indonesian presentation copy", () => {
    const root = join(__dirname, "..", "..");
    const files = [
      ...collectSourceFiles(join(root, "app")),
      ...collectSourceFiles(join(root, "components")),
      ...collectSourceFiles(join(root, "lib")),
    ];
    const indonesianDemoPaths = ["account", "gold"].map((page) => join(root, "app", page) + sep);
    const offenders = files.filter((file) => {
      if (indonesianDemoPaths.some((path) => file.startsWith(path))) return false;
      const content = readFileSync(file, "utf-8")
        .replace(/\/\*[\s\S]*?\*\//g, "")
        .replace(/^\s*\/\/.*$/gm, "");
      return ACTIVE_INDONESIAN_COPY.test(content);
    });
    expect(offenders).toEqual([]);
  });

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

  it("still allows required negative disclosure phrases containing 'guarantee'", () => {
    // The naive word-ban this suite implements must never fail the
    // mandatory safety disclosures themselves -- "guarantee" in a negative
    // denial is expected and required copy.
    expect(TECHNICAL_ANALYSIS_DISCLOSURE).toContain("guarantee");
    expect(AI_EXPLANATION_DISCLOSURE).toContain("guarantee");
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
    expect(analysisErrorCopy("SOME_FUTURE_ERROR_CODE")).toBe("Analysis could not be loaded.");
  });

  it("A6 scanner disclosure carries the required negative-disclosure wording", () => {
    expect(SCANNER_DISCLOSURE).toContain("not a validated signal");
    for (const label of FORBIDDEN_LABELS) {
      expect(SCANNER_DISCLOSURE).not.toContain(label);
    }
  });

  it("maps every A6 scanner condition to safe, non-affirmative copy", () => {
    const conditions = [
      "TECHNICAL_BIAS_BUY",
      "TECHNICAL_BIAS_SELL",
      "BREAKOUT_HIGH20",
      "BREAKDOWN_LOW20",
    ];
    for (const condition of conditions) {
      const copy = scannerConditionCopy(condition);
      expect(copy).toBeTruthy();
      for (const label of FORBIDDEN_LABELS) {
        expect(copy).not.toContain(label);
      }
    }
  });

  it("falls back safely for an unknown scanner condition code", () => {
    expect(scannerConditionCopy("SOME_FUTURE_CONDITION")).toBe("Some Future Condition");
  });

  it("falls back safely for an unknown scanner unavailable reason", () => {
    expect(scannerUnavailableReasonCopy("SOME_FUTURE_REASON")).toBe(
      "Market data is unavailable for this scanner snapshot.",
    );
    expect(scannerUnavailableReasonCopy(null)).toBe(
      "Market data is unavailable for this scanner snapshot.",
    );
  });

  it("falls back safely for an unknown scanner error code", () => {
    expect(scannerErrorCopy("SOME_FUTURE_ERROR_CODE")).toBe("Scanner is currently unavailable. Try again.");
    expect(scannerErrorCopy(undefined)).toBe("Scanner is currently unavailable. Try again.");
  });
});
