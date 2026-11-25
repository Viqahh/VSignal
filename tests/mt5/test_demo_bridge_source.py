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
    assert "input bool ReadOnlyOnly = true" in SOURCE
    assert "input bool EnableMobileSend = false" in SOURCE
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
    gate = SOURCE.index("#ifdef VSIGNAL_DEMO_ORDER_SEND")
    session_fn = SOURCE.index("bool SessionAllows(")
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
    assert "input bool ReadOnlyOnly = true" in SOURCE


def test_ordinary_send_build_refuses_legacy_uat_commands():
    body = SOURCE[SOURCE.index("bool SessionAllows("):SOURCE.index("void ProcessCommand()")]
    branch = body[body.index('Field(body,"uat_only") == "1"'):body.index("FileIsExist(SESSION_FILE)")]
    assert [line.strip() for line in branch.splitlines()[1:]][1:6] == [
        "#ifdef VSIGNAL_DEMO_UAT_SEND", "return true;", "#else", "return false;", "#endif"]
    assert SOURCE.count("return true;") >= 1 and "#define VSIGNAL_DEMO" not in SOURCE


def test_notification_path_is_separate_bounded_and_claimed_before_the_call():
    body = SOURCE[SOURCE.index("void ProcessMobile()"):SOURCE.index("int OnInit()")]
    assert SOURCE.count("SendNotification(message)") == 1 and "OrderSend" not in body
    order = [body.index(text) for text in (
        "#ifndef VSIGNAL_DEMO_MOBILE_SEND", "!EnableMobileSend || !Identity()",
        'Field(body,"account_binding") != AccountBinding', "last_call < 7",
        'key = id+"_"+attempt+"_"+pairing',
        'Publish("VSignalDemoMobileClaim.part"', "code = 90001", "TERMINAL_MQID",
        "SendNotification(message)", 'Publish("VSignalDemoMobileReceipt.part"')]
    assert order == sorted(order)
    assert "!Hex(pairing, 32)" in body and 'pairing_id="+pairing' in body
    orders = SOURCE[SOURCE.index("void ProcessCommand()"):SOURCE.index("void ProcessMobile()")]
    assert "MOBILE" not in orders.upper()
