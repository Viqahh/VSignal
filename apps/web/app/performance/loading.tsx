import { LoadingCard } from "../../components/ui/StateCard";

/**
 * The loading state is shapes only.
 *
 * No placeholder percentage, no sample figure, no greyed-out "0%" --
 * a number rendered while evidence is still being read would be a
 * fabricated performance value for as long as it is on screen, which
 * §C.4 forbids outright. `LoadingCard` is the same skeleton every other
 * page waits with.
 */
export default function PerformanceLoading() {
  return (
    <div className="vs-stack">
      <LoadingCard testId="performance-loading" />
      <LoadingCard />
    </div>
  );
}
