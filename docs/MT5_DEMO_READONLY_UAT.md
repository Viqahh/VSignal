# MT5 Demo read-only connection UAT

**Held:** real Monex source rights and current capture approval are unverified. Do not run this on a terminal until the owner and PM record those rights and the evidence below. This runbook sends no order or notification.

## Permission and setup

1. Record owner, Demo account (redacted), exact `Monex-Demo` server and `XAUUSD.m`, host device fingerprint, permitted M15/H1 capture interval, expiry and revocation method. Issue a **new** source-rights and read-only approval; the G2 fixture and old approvals cannot be reused. Keep a copy of the approval ID and reviewer decision.
2. On the isolated owner's MT5 terminal, use **File → Open Data Folder**. Copy `mt5/VSigGoldAutoSnapshot.mq5` to `MQL5/Experts`, compile in MetaEditor, and attach one instance to `XAUUSD.m` M15 and a second to H1 with each chart's matching `SNAPSHOT_PERIOD`. Copy `mt5/VSigDemoBridge.mq5` only if full-book read observation is separately permitted; compile with **neither send macro defined**, leave `ReadOnlyOnly=true`, `EnableMobileSend=false`, `ApprovedCommissionPerLot=-1`, and attach it to its own `XAUUSD.m` chart. Verify StarEA remains untouched.
3. Record the terminal build and compiler output, account trade mode, server, masked login, symbol specification, Bid/Ask with tick time, M15/H1 last closed and next running opens, host UTC time and broker server time. Establish a dated server-minus-UTC and DST rule from independent evidence. An unknown or changing offset blocks verification; do not fill in a guessed value.
4. Run the backend in an isolated, owner-authorized **real** deployment with per-user workspace and device enrollment. Never set synthetic capture or a paid market-data provider by accident. A genuine canonical comparison additionally needs a separately approved reference-provider budget and current M15/H1 `ApprovedPolicy` files. Verify both policies' source rights, UTC mapping, freshness, quote and comparison bounds, and expiry before starting the agent.

## Connection check

1. Enroll this host from `/account`, then on that host run `python -m mt5.vsignal_agent device` and compare the **full** fingerprint with the enrolled record. Export the agent token as `VSIGNAL_AGENT_TOKEN` in that host's private environment only.
2. After review deliberately enables `REAL_CAPTURE_AUTHORIZED` in the host build, start the existing scheduler without a browser:

   ```sh
   python -m mt5.vsignal_agent --backend http://127.0.0.1:8000 run \
     --state /private/tmp/vsignal-uat/agent-state.json \
     --mt5-files '/path/from/MT5/Open Data Folder/MQL5/Files' \
     --timeframe M15 --timeframe H1
   ```

   If full-book read observation was separately approved, install a **read-only** per-user `demo-execution-approval.json` bound to the enrolled device, account binding and reviewed UTC offset, then add `--demo-bridge` with private `VSIGNAL_MT5_DEMO_BINDING` and `VSIGNAL_MT5_DEMO_LOGIN`. Keep `DEMO_SEND_AUTHORIZED`, `HOST_DEMO_COMMAND_AUTHORIZED` and both EA send macros off. The EA may report `trade_allowed=false` while commission is unreviewed; this is a valid read-only observation and cannot arm execution.

3. In `/gold`, enable monitoring separately for M15 and H1. For each completed bar, retain the challenge nonce, fresh snapshot filename and digest, raw broker closed/running opens, host before/after UTC and monotonic elapsed, approved offset, reference bar identity and final backend verdict. A `VERIFIED` cycle must be for the **current** completed bar and its own timeframe; a historical VERIFIED view is not authority.
4. Repeat with a stale tick, mismatched challenge, absent H1 file, wrong server/symbol, host clock jump and expired or withdrawn approval. Each must refuse or degrade with **zero** order commands. Revoke the device and confirm the host becomes `NOT_REPORTING` after its heartbeat window. Do not recover a bar merely to obtain a decision.

## Acceptance and stop

Accept only a redacted evidence bundle containing current permissions, MetaEditor compile log, two independent time/DST observations, both timeframe captures, backend journals, device binding and negative-case results. `VSignalDemoCommand.txt`, broker order tickets and handset receipts must be absent. Stop the agent, disable monitoring and revoke the device/approval if the broker identity, clock, freshness or feed comparison disagrees. No code gate is flipped by passing this runbook.
