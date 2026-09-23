#!/usr/bin/env python3
"""Zero-cost cross-asset capability preflight operator command (D159).

    python scripts/preflight_free_cross_asset_data.py preflight-free
    python scripts/preflight_free_cross_asset_data.py plan

``preflight-free`` runs the fixed probe plan once, sequentially, at one
request per probe with no retries, against provider **free tiers only**.
It never upgrades, purchases or recommends a paid plan: a refusal is
printed as a limitation.

``plan`` is offline -- it prints what *would* be requested and makes no
network call at all.

Safety, mechanically:

* the probe plan is closed, so **no provider ticker can be supplied on the
  command line**;
* credentials are read only through the package's own settings -- this
  script never opens, reads or prints ``.env`` and never dumps the
  environment;
* output carries instrument, provider, data kind, status, a count and a
  date only. No price, no raw payload, no URL, no header, no key.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ENGINE_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ENGINE_ROOT))

from app.cross_asset.capability import PROBE_PLAN, CapabilityStatus  # noqa: E402
from app.cross_asset.preflight import run_free_preflight  # noqa: E402
from app.cross_asset.settings import cross_asset_settings  # noqa: E402

_COLUMNS = "{:<10} {:<14} {:<18} {:<24} {:>5}  {}"


def _print_header() -> None:
    print(_COLUMNS.format(
        "INSTRUMENT", "PROVIDER", "DATA KIND", "STATUS", "N", "LATEST / NOTE"
    ))
    print("-" * 110)


def run_plan() -> int:
    """Offline. Shows the exact budget before anyone spends it."""
    print("ZERO-COST PREFLIGHT PLAN — NO REQUEST IS MADE BY THIS COMMAND")
    print(f"probes: {len(PROBE_PLAN)} (one request each, no retries)\n")
    _print_header()
    for probe in PROBE_PLAN:
        print(_COLUMNS.format(
            probe.instrument, probe.provider, probe.data_kind.value,
            "PLANNED", "-", f"candidate probe at {probe.timeframe or 'n/a'}",
        ))
    print("\ncredentials configured (presence only, values never read here):")
    for name, present in (
        ("TWELVE_DATA", cross_asset_settings.has_twelve_data_credential()),
        ("ALPHA_VANTAGE", cross_asset_settings.has_alpha_vantage_credential()),
        ("FMP", cross_asset_settings.has_fmp_credential()),
    ):
        print(f"  {name:<14} {'configured' if present else 'MISSING — will be skipped'}")
    return 0


def run_preflight() -> int:
    print("ZERO-COST CAPABILITY PREFLIGHT — FREE TIERS ONLY, NO PAID PLAN")
    print("Capability evidence only: no price is fetched for display, no signal,")
    print("no historical performance, and a refusal is recorded, never bypassed.\n")

    report = run_free_preflight()

    _print_header()
    for result in report:
        detail = result.latest_observation or ""
        if result.note:
            detail = f"{detail} {result.note}".strip()
        print(_COLUMNS.format(
            result.instrument, result.provider, result.data_kind.value,
            result.status.value, result.sample_count, detail[:60],
        ))

    print("\nlive requests spent:")
    for provider, count in sorted(report.requests_by_provider.items()):
        print(f"  {provider:<14} {count}")
    print(f"  {'TOTAL':<14} {report.total_requests}")

    missing = sorted({
        r.provider for r in report if r.status is CapabilityStatus.CREDENTIAL_MISSING
    })
    if missing:
        print("\nFREE credentials still needed (no paid plan required):")
        for provider in missing:
            print(f"  {provider}")

    passed = sum(1 for r in report if r.status is CapabilityStatus.PASS)
    print(f"\nPASS {passed} / {len(report)} probes.")
    # A blocked or unconfigured provider is information, not a failure of
    # this command: the point is to learn what free data exists.
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-cost cross-asset data capability preflight."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("plan", help="print the probe plan offline; makes no request")
    sub.add_parser("preflight-free", help="run the free-tier capability probes once")

    args = parser.parse_args(argv)
    return run_plan() if args.command == "plan" else run_preflight()


if __name__ == "__main__":
    raise SystemExit(main())
