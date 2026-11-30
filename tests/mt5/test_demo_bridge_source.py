"""Source contract checks only; MetaEditor compilation is a separate UAT gate."""

from pathlib import Path

from mt5.demo_terminal import COMMAND_FILE, MOBILE_FILE, RECEIPT_PREFIX, STATE_FILE

SOURCE = (Path(__file__).resolve().parents[2] / "mt5/VSigDemoBridge.mq5").read_text()


def test_terminal_file_names_match_host_and_order_send_is_compile_gated():
    for name in (COMMAND_FILE, STATE_FILE, MOBILE_FILE, RECEIPT_PREFIX):
        assert name in SOURCE
    order_gate = SOURCE.index("#ifndef VSIGNAL_DEMO_ORDER_SEND")
    send = SOURCE.index("OrderSend(request,result)")
    end = SOURCE.index("#endif", order_gate)
    assert order_gate < send < end
    mobile_gate = SOURCE.index("#ifndef VSIGNAL_DEMO_MOBILE_SEND")
    notification = SOURCE.index("SendNotification(message)")
    assert mobile_gate < notification < SOURCE.index("#endif", mobile_gate)
    assert "\ninput " not in SOURCE  # one EA, no settings to load
    assert "StarEA" not in SOURCE[SOURCE.index("void ExportState()"):]


def test_terminal_exports_fields_needed_for_broker_reconciliation():
    for field in ("account_binding", "broker_utc_offset_seconds", "tick_at_utc",
                  "positions_total", "pending_orders_total", "point", "history_complete", "history_from_utc",
                  "history_through_utc", "closed_deals", "order_ticket", "deal_ticket",
                  "position_id", "intent_comment", "magic", "sl", "tp",
                  "filling_flags", "stop_level_points", "FILL_UNSUPPORTED",
                  "tick_size", "execution_mode", "SPREAD_LIMIT", "CASH_RISK_LIMIT",
                  "PRICE_OFF_TICK_GRID", "QUOTE_MOVED"):
        assert field in SOURCE
    assert 'Field(body,"uat_only") == "1" && (PositionsTotal()!=0 || OrdersTotal()!=0)' in SOURCE


def test_manual_close_uses_owned_entry_not_exit_deal_magic():
    export = SOURCE.split('"closed_deals\\":[', 1)[1].split('state += "]}";', 1)[0]
    assert 'EntryComment((ulong)HistoryDealGetInteger(ticket, DEAL_POSITION_ID))' in export
    assert 'EntryFeeShare((ulong)HistoryDealGetInteger(ticket,DEAL_POSITION_ID)' in export
    assert 'HistoryDealGetInteger(ticket, DEAL_MAGIC)' not in export
    assert 'HistoryDealGetInteger(deal, DEAL_MAGIC) != VSIGNAL_MAGIC' in SOURCE


def test_send_build_requires_the_native_session_immediately_before_the_claim():
    session_fn = SOURCE.index("bool SessionAllows(")
    gate = SOURCE.rindex("#ifdef VSIGNAL_DEMO_ORDER_SEND", 0, session_fn)
    assert gate < session_fn < SOURCE.index("#endif", gate)
    check = SOURCE.index('if(!SessionAllows(body, closing)) { Refuse(id, "SESSION_NOT_CURRENT")')
    claim = SOURCE.index('Publish("VSignalDemoClaim.part"')
    send = SOURCE.index("OrderSend(request,result)")
    assert check < claim < send
    for rule in ('id != Field(body,"session_id")',
                 'Field(session,"account_binding") != AccountBinding',
                 'TimeGMT() > (datetime)StringToInteger(Field(session,"expires_epoch"))',
                 'return closing || Field(session,"entries") == "1";'):
        assert rule in SOURCE
    # The no-send build still compiles OrderSend out and keeps ReadOnlyOnly true.
    assert "#ifndef VSIGNAL_DEMO_ORDER_SEND\n   return;" in SOURCE
    assert 'Field(session,"account_binding") != AccountBinding' in SOURCE


def test_ordinary_send_build_refuses_legacy_uat_commands():
    body = SOURCE[SOURCE.index("bool SessionAllows("):SOURCE.index("void ProcessCommand()")]
    branch = body[body.index('Field(body,"uat_only") == "1"'):body.index("FileIsExist(SESSION_FILE)")]
    assert [line.strip() for line in branch.splitlines()[1:]][1:6] == [
        "#ifdef VSIGNAL_DEMO_UAT_SEND", "return true;", "#else", "return false;", "#endif"]
    assert SOURCE.count("return true;") >= 1 and "#define VSIGNAL_DEMO" not in SOURCE


def test_notification_path_is_separate_bounded_and_claimed_before_the_call():
    body = SOURCE[SOURCE.index("void ProcessMobile()"):SOURCE.index("// What this compiled build")]
    assert SOURCE.count("SendNotification(message)") == 1 and "OrderSend" not in body
    order = [body.index(text) for text in (
        "#ifndef VSIGNAL_DEMO_MOBILE_SEND", "!Identity() ||",
        'Field(body,"account_binding") != AccountBinding', "last_call < 7",
        'key = id+"_"+attempt+"_"+pairing',
        'Publish("VSignalDemoMobileClaim.part"', "code = 90001", "TERMINAL_MQID",
        "SendNotification(message)", 'Publish("VSignalDemoMobileReceipt.part"')]
    assert order == sorted(order)
    assert "!Hex(pairing, 32)" in body and 'pairing_id="+pairing' in body
    orders = SOURCE[SOURCE.index("void ProcessCommand()"):SOURCE.index("void ProcessMobile()")]
    assert "MOBILE" not in orders.upper()


HUB = (Path(__file__).resolve().parents[2] / "mt5/VSignalHub.mqh").read_text()


def test_order_and_notification_code_are_never_one_build_and_binaries_match_their_source():
    import hashlib

    root = Path(__file__).resolve().parents[2] / "mt5"
    head = SOURCE[:SOURCE.index("string AccountBinding")]
    for word in ("ORDER_AND_NOTIFICATION_CODE", "THE_HUB_NEVER_HOLDS_ORDER_CODE",
                 "THE_HUB_NEVER_HOLDS_NOTIFICATION_CODE"):
        assert word in head
    lines = [line.split() for line in (root / "ea-manifest.sha256").read_text().splitlines()]
    assert {name for _, name in lines} == {
        "VSigDemoBridge.mq5", "VSignalHub.mqh", "VSignalMarks.mqh", "VSigGoldAutoSnapshot.mq5",
        "VSigReference.mq5", "VSignal.ex5", "VSignalTrader.ex5", "VSignalNotifier.ex5",
        "VSignalCandles.ex5", "VSignalReference.ex5"}
    for wanted, name in lines:  # a source change without a rebuild fails here
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == wanted, name


def test_the_hub_holds_no_order_notification_or_network_call_and_opens_only_named_workers():
    for call in ("OrderSend", "SendNotification", "WebRequest", "PositionClose", "input ",
                 "EventChartCustom", "ObjectCreate"):
        assert call not in HUB
    body = HUB[HUB.index("void ManageWorkers()"):HUB.index("void HubTimer()")]
    assert 'Field(wanted,"account_binding") == AccountBinding' in body
    assert body.index("if(!ours ||") < body.index("ChartOpen(")
    assert body.index("if(pending[i] != 0") < body.index("ChartOpen(")
    assert 'ChartApplyTemplate(pending[i], "\\\\Files\\\\"+file)' in body
    timer = HUB[HUB.index("void HubTimer()"):]
    assert timer.index("Identity()") < timer.index("ManageWorkers()")


def test_marks_only_draw_and_come_last_so_nothing_waits_for_them():
    marks = (Path(__file__).resolve().parents[2] / "mt5/VSignalMarks.mqh").read_text()
    for call in ("OrderSend", "SendNotification", "WebRequest", "FileOpen", "Publish", "Sleep(",
                 "EventChartCustom", "FileDelete", "FileMove"):
        assert call not in marks
    timer = HUB[HUB.index("void HubTimer()"):]
    assert timer.index("ExportState()") < timer.index("Publish(") < timer.index("DrawMarks()")
    # Trades are the broker's deals and positions alone; a signal is never one.
    trades = marks[marks.index("void DrawTrades("):marks.index("void DrawMarks()")]
    assert "HistoryDealGetTicket" in trades and "rows" not in trades
    signals = marks[marks.index("void DrawSignals("):marks.index("void DrawTrades(")]
    assert "not an order" in signals and "clrGold" not in signals
    assert 'Field(signals, "account_binding") != AccountBinding' in marks


def test_each_worker_does_its_own_thing_only():
    timer = SOURCE[SOURCE.index("void OnTimer()"):SOURCE.index("void OnDeinit")]
    order = timer[timer.index("VSIGNAL_DEMO_ORDER_SEND"):timer.index("VSIGNAL_DEMO_MOBILE_SEND")]
    assert "ProcessCommand" in order and "ProcessMobile" not in order
    assert "ExportState" not in timer  # the account book is the hub's alone


def test_an_entry_without_levels_needs_the_session():
    allows = SOURCE[SOURCE.index("bool SessionAllows("):SOURCE.index("void ProcessCommand()")]
    assert 'Field(session,"unprotected") != "1"' in allows
