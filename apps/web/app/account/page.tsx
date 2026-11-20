import { notFound } from "next/navigation";
import { AccountConsole } from "./AccountConsole";

export const dynamic = "force-dynamic";

export default function AccountPage() {
  // The same availability gate the engine applies. Off, there is no page.
  if (process.env.VSIGNAL_PLATFORM_ENABLED !== "true") notFound();
  return <AccountConsole accountOnly />;
}
