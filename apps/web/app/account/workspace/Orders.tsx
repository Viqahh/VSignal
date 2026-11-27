"use client";

import { ListOrdered } from "lucide-react";
import { Badge } from "../../gold/ui";
import type { Dashboard } from "../types";
import { badge, label, wib } from "./labels";
import { Panel, signed } from "./parts";

const TONE = { positive: "text-positive", negative: "text-red-400", none: "" };

export function Orders({ execution }: { execution: Dashboard["execution"] }) {
  return (
    <Panel title="Aktivitas order" icon={<ListOrdered size={18} />}>
      {execution.orders.length === 0
        ? <p className="text-sm text-secondary-foreground">No order intents have been recorded for this account.</p>
        : <table className="gm-table">
          <caption className="sr-only">Order intents for this account</caption>
          <thead><tr>{["Waktu (WIB)", "TF", "Arah", "Lot", "SL / TP", "Status", "Tiket broker", "Net"].map((name) =>
            <th key={name} scope="col">{name}</th>)}</tr></thead>
          <tbody>{execution.orders.slice(0, 15).map((order) => (
            <tr key={order.intent_id}>
              <td data-label="Waktu (WIB)">{wib(order.created)}</td>
              <td data-label="TF">{order.timeframe}</td>
              <td data-label="Arah">{order.direction}</td>
              <td data-label="Lot">{order.lot}</td>
              <td data-label="SL / TP">{order.sl ?? "—"} / {order.tp ?? "—"}</td>
              <td data-label="Status"><span className="inline-flex flex-wrap items-center gap-2">
                <Badge kind={badge(order.status)}>{label(order.status)}</Badge>
                <span className="text-xs text-secondary-foreground">{label(order.origin)}{order.account_mode ? ` · ${label(order.account_mode)}` : ""}</span></span></td>
              <td data-label="Tiket broker">{order.ticket ?? "—"}</td>
              <td data-label="Net" className={TONE[signed(order.net) ?? "none"]}>{order.net ?? "—"}</td>
            </tr>
          ))}</tbody>
        </table>}
    </Panel>
  );
}
