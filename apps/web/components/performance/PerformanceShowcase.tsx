import { Notice } from "../ui/Notice";
import { PerformanceControls } from "./PerformanceControls";
import { Panel } from "./Panel";
import type { EvidenceClassId, HistoricalDimensionId, PerformanceTargetId } from "../../lib/contracts/performance";
import { PERFORMANCE_SHOWCASE_NOTICE } from "../../lib/product/disclosures";

/** Public presentation only. No evidence loader is reachable from this component. */
export function PerformanceShowcase({ evidence, target, targetLabel, dimension, dimensionLabel }: {
  evidence: EvidenceClassId;
  target: PerformanceTargetId;
  targetLabel: string;
  dimension: HistoricalDimensionId;
  dimensionLabel: string;
}) {
  const historical = evidence === "historical";
  return <div className="vs-stack">
    <Notice tone="warning">{PERFORMANCE_SHOWCASE_NOTICE}</Notice>
    <PerformanceControls evidence={evidence} target={target} dimension={dimension} showcase />
    <section className="grid gap-4 lg:grid-cols-2" aria-label="Jenis evaluasi">
      <Panel title={historical ? "Historis · simulasi" : "Forward · pengamatan"}>
        <p data-testid="showcase-target" className="text-sm text-foreground">Target: {targetLabel}</p>
        <p className="mt-2 text-sm leading-relaxed text-secondary-foreground">
          {historical
            ? `Hasil historis memakai periode dan kebijakan evaluasi yang dibekukan. Perbandingan ${dimensionLabel.toLowerCase()} hanya tersedia bagi pembaca yang berwenang.`
            : "Hasil forward berasal dari sinyal yang diamati setelah diterbitkan. Angka tampil hanya jika bukti dan batas sampelnya memenuhi syarat."}
        </p>
        <p className="mt-3 text-sm text-secondary-foreground">Pilihan di atas mengubah penjelasan tampilan saja; bukti tidak diambil.</p>
      </Panel>
      <Panel title="Membaca hasil sinyal">
        <dl className="space-y-3 text-sm">
          <div><dt className="font-semibold text-foreground">TP Hit Rate</dt><dd className="text-secondary-foreground">Porsi target yang mencapai TP di antara hasil TP atau SL yang selesai; selalu dibaca bersama ukuran sampel.</dd></div>
          <div><dt className="font-semibold text-foreground">Resolution Rate</dt><dd className="text-secondary-foreground">Porsi hasil yang mencapai TP atau SL di antara target yang telah diselesaikan.</dd></div>
          <div><dt className="font-semibold text-foreground">Trading Win Rate</dt><dd className="text-secondary-foreground">Memerlukan bukti eksekusi dan biaya tersendiri. Metrik ini belum tersedia di Signal Performance.</dd></div>
        </dl>
      </Panel>
    </section>
    <p className="text-sm text-secondary-foreground">Punya akun Gold Monitor? <a href="/account#kinerja" className="font-semibold text-primary underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">Lihat Trading Performance akun</a>.</p>
  </div>;
}
