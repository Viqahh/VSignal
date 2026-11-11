import { execFileSync, spawn } from "node:child_process";
import { isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = resolve(fileURLToPath(new URL("..", import.meta.url)));
const port = process.argv[2] ?? "3168";
const deployment = [
  "VERCEL", "CI", "NETLIFY", "K_SERVICE", "AWS_LAMBDA_FUNCTION_NAME",
  "FLY_APP_NAME", "RENDER", "DYNO",
].some((key) => process.env[key]);

if (
  !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535 ||
  process.platform !== "darwin" || deployment ||
  process.env.VSIGNAL_PERFORMANCE_UI_ENABLED === "true" ||
  process.env.VSIGNAL_PERFORMANCE_SHOWCASE === "true" ||
  process.env.VSIGNAL_PUBLIC_HISTORICAL_RELEASE === "true" ||
  !isAbsolute(process.env.VSIGNAL_HISTORICAL_RELEASE_ARTIFACT_PATH ?? "") ||
  !isAbsolute(process.env.VSIGNAL_HISTORICAL_RELEASE_MANIFEST_PATH ?? "")
) {
  console.error("BLOCKED local historical preview startup");
  process.exit(1);
}

const child = spawn(process.execPath, [resolve(webRoot, "node_modules/next/dist/bin/next"),
  "start", "-H", "127.0.0.1", "-p", port], {
  cwd: webRoot,
  env: { ...process.env, NODE_ENV: "production", VSIGNAL_LOCAL_HISTORICAL_PREVIEW: "true" },
  stdio: "inherit",
});
let verified = false;
let attempts = 0;
const check = setInterval(() => {
  try {
    const output = execFileSync("/usr/sbin/lsof", ["-nP", "-F", "n", "-a", "-p", String(child.pid), "-iTCP", "-sTCP:LISTEN"],
      { encoding: "utf8", timeout: 1000, maxBuffer: 4096 });
    const sockets = output.split("\n").filter((line) => line.startsWith("n"));
    if (sockets.length && sockets.every((line) => line === `n127.0.0.1:${port}`)) {
      verified = true;
      clearInterval(check);
      console.log("PASS local historical preview bound to IPv4 loopback");
      return;
    }
    if (sockets.length) throw Error("unexpected listener");
  } catch (error) {
    if (error.message === "unexpected listener") attempts = 100;
  }
  if (++attempts >= 50) {
    clearInterval(check);
    console.error("BLOCKED local historical preview: loopback listener not verified");
    child.kill();
    process.exitCode = 1;
  }
}, 100);

for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => child.kill(signal));
child.on("exit", (code) => {
  clearInterval(check);
  if (!verified) process.exitCode = 1;
  else process.exitCode = code ?? 1;
});
