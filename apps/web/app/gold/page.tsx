import { notFound } from "next/navigation";
import { GoldMonitor } from "./GoldMonitor";
import { AccountConsole } from "../account/AccountConsole";

export const dynamic = "force-dynamic";

export default function GoldPage() {
  if (process.env.VSIGNAL_PLATFORM_ENABLED === "true") return <AccountConsole localEnabled={process.env.VSIGNAL_LOCAL_GOLD_ENABLED === "true"} />;
  if (process.env.VSIGNAL_LOCAL_GOLD_ENABLED !== "true") notFound();
  return <GoldMonitor />;
}
