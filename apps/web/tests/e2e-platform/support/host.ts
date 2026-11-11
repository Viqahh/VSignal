import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

const REPO = path.resolve(__dirname, "../../../../..");
// A worktree has no virtual environment of its own; VSIGNAL_PYTHON names
// the interpreter in that case, exactly as the config does for the engine.
const PYTHON =
  process.env.VSIGNAL_PYTHON ?? path.join(REPO, "services/engine/.venv/bin/python");
const BACKEND = "http://127.0.0.1:8099";

/**
 * One host, driving the real agent CLI as its own process.
 *
 * Nothing here speaks to the engine itself: the host is the agent, with its
 * own device identity, its own durable state file and its own token held in
 * its own environment -- never in a file the website can read.
 */
export class Host {
  readonly device: string;
  readonly state: string;
  token = "";

  constructor(name: string) {
    // Each synthetic host is its own device. The agent derives a real
    // fingerprint from the machine, which two accounts on one laptop would
    // share; that is not what the product means by a host.
    this.device = `vsignal-e2e-${name}-0123456789abcdef`;
    this.state = path.join(mkdtempSync(path.join(tmpdir(), "vsignal-agent-")), "state.json");
  }

  private run(args: string[]): string {
    return execFileSync(PYTHON, ["-m", "mt5.vsignal_agent", "--backend", BACKEND, ...args], {
      cwd: REPO,
      encoding: "utf8",
      timeout: 120_000,
      env: {
        ...process.env,
        PYTHONPATH: `${REPO}:${path.join(REPO, "services/engine")}`,
        VSIGNAL_AGENT_DEVICE: this.device,
        // This host is a synthetic one, and the engine's guard has to be told
        // so in the process that builds the capture.
        VSIGNAL_PLATFORM_SYNTHETIC: "true",
        ...(this.token ? { VSIGNAL_AGENT_TOKEN: this.token } : {}),
      },
    });
  }

  /** Redeem the single-use code the website printed. */
  enroll(code: string): Record<string, string> {
    const issued = JSON.parse(this.run(["enroll", "--code", code, "--label", "e2e host"]));
    this.token = issued.agent_token;
    return issued;
  }

  /** A bounded run of the real loop: observe, decide, enter. */
  observe(timeframes = ["M15", "H1"], ticks = 1): Record<string, unknown> {
    const output = this.run([
      "run",
      "--state", this.state,
      "--synthetic-capture",
      "--ticks", String(ticks),
      "--tick-seconds", "1",
      "--grace-seconds", "0",
      ...timeframes.flatMap((frame) => ["--timeframe", frame]),
    ]);
    return JSON.parse(output.trim().split("\n").at(-1) ?? "{}");
  }

  status(): Record<string, unknown> {
    return JSON.parse(this.run(["status", "--state", this.state]));
  }

  /** What the CLI does when the run is refused: its reason, not a stack. */
  attempt(timeframes = ["M15"]): { ok: boolean; output: string } {
    try {
      return { ok: true, output: JSON.stringify(this.observe(timeframes)) };
    } catch (cause) {
      const error = cause as { stdout?: string; stderr?: string; message?: string };
      return {
        ok: false,
        output: `${error.stdout ?? ""}${error.stderr ?? ""}${error.message ?? ""}`,
      };
    }
  }
}
