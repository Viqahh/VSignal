import { notFound } from "next/navigation";
import { GoldMonitor } from "../GoldMonitor";

export const dynamic = "force-dynamic";

export default function LocalGoldPage() {
  if (process.env.VSIGNAL_PLATFORM_ENABLED === "true" || process.env.VSIGNAL_LOCAL_GOLD_ENABLED !== "true") notFound();
  return <GoldMonitor />;
}
