// VSignal terminal integration. The owner attaches ONE EA, `VSignal`, once per terminal.
// Three builds of this one source, never combined:
//   VSignal          VSIGNAL_HUB                 reads the account, opens and closes the workers;
//                                                no order code, no notification code
//   VSignalTrader    VSIGNAL_DEMO_ORDER_SEND     Demo orders, no notification code
//   VSignalNotifier  VSIGNAL_DEMO_MOBILE_SEND    notifications, no order code
// VSignalCandles is the accepted candle observer (VSigGoldAutoSnapshot.mq5, VSIGNAL_MANAGED).
// Identity and facts come from VSignalConfig.txt, written by VSignal.app for this account only;
// the account type, login and server are still the terminal's own word, checked every time.
// Workers are opened by the hub only while VSignalWorkers.txt names them. A worker alone can do
// nothing: the trader needs the session file and a command, the notifier a message file.
#property strict
#ifdef VSIGNAL_HUB
#property description "Victory AI account hub"
#endif
#ifdef VSIGNAL_DEMO_ORDER_SEND
#property description "Victory AI Demo trader"
#endif
#ifdef VSIGNAL_DEMO_MOBILE_SEND
#property description "Victory AI notification worker"
#endif
#ifdef VSIGNAL_DEMO_ORDER_SEND
#ifdef VSIGNAL_DEMO_MOBILE_SEND
ORDER_AND_NOTIFICATION_CODE_ARE_NEVER_ONE_BUILD
#endif
#ifdef VSIGNAL_HUB
THE_HUB_NEVER_HOLDS_ORDER_CODE
#endif
#endif
#ifdef VSIGNAL_HUB
#ifdef VSIGNAL_DEMO_MOBILE_SEND
THE_HUB_NEVER_HOLDS_NOTIFICATION_CODE
#endif
#endif

string AccountBinding = "";
long ApprovedAccountLogin = 0;
int BrokerUtcOffsetSeconds = 0;
double ApprovedCommissionPerLot = -1; // reviewed broker commission; -1 refuses trading
string ApprovedServer = "";
string SYMBOL_NAME = "";

const long VSIGNAL_MAGIC = 26092023;
const string COMMAND_FILE = "VSignalDemoCommand.txt";
const string STATE_FILE = "VSignalDemoState.json";

string UtcText(datetime value)
{
   string text = TimeToString(value, TIME_DATE|TIME_SECONDS);
   StringReplace(text, ".", "-");
   StringReplace(text, " ", "T");
   return text + "+00:00";
}

bool Hex(const string value, const int length)
{
   if(StringLen(value) != length) return false;
   for(int i=0; i<length; i++)
   {
      ushort c = StringGetCharacter(value, i);
      if(!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
   }
   return true;
}

bool SafeComment(const string value)
{
   return StringLen(value) == 20 && StringSubstr(value, 0, 4) == "VSG:"
          && Hex(StringSubstr(value, 4), 16);
}

string Field(const string body, const string name)
{
   string lines[];
   int count = StringSplit(body, '\n', lines);
   string found = "";
   for(int i=0; i<count; i++)
   {
      string line = lines[i];
      StringTrimRight(line);
      if(StringFind(line, name+"=") == 0)
      {
         if(found != "") return ""; // duplicate is invalid
         found = StringSubstr(line, StringLen(name)+1);
      }
   }
   return found;
}

// Several workers read the same files: shared, and one brief conflict is tried again.
string ReadText(const string name)
{
   if(!FileIsExist(name)) return "";
   int file = FileOpen(name, FILE_READ|FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE)
   {
      Sleep(20);
      file = FileOpen(name, FILE_READ|FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   }
   if(file == INVALID_HANDLE) return "";
   string body = "";
   while(!FileIsEnding(file) && StringLen(body) < 4096) body += FileReadString(file)+"\n";
   FileClose(file);
   return body;
}

// Read again every time: a changed or missing configuration stops everything at once.
bool LoadConfig()
{
   string body = ReadText("VSignalConfig.txt");
   AccountBinding = ""; ApprovedAccountLogin = 0; ApprovedCommissionPerLot = -1;
   ApprovedServer = ""; SYMBOL_NAME = "";
   if(Field(body,"schema") != "1") return false;
   AccountBinding = Field(body,"account_binding");
   ApprovedAccountLogin = (long)StringToInteger(Field(body,"account_login"));
   ApprovedServer = Field(body,"server");
   SYMBOL_NAME = Field(body,"symbol");
   string offset = Field(body,"utc_offset_seconds"), fee = Field(body,"commission_per_lot");
   BrokerUtcOffsetSeconds = (int)StringToInteger(offset);
   if(fee != "") ApprovedCommissionPerLot = StringToDouble(fee);
   return offset != "" && ApprovedServer != "" && SYMBOL_NAME != "" && Hex(AccountBinding,32);
}

bool Identity()
{
   return LoadConfig() && Hex(AccountBinding, 32) && ApprovedAccountLogin >= 1000
          && AccountInfoInteger(ACCOUNT_LOGIN) == ApprovedAccountLogin
          && AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO
          && AccountInfoString(ACCOUNT_SERVER) == ApprovedServer
          && SymbolSelect(SYMBOL_NAME, true) && TerminalInfoInteger(TERMINAL_CONNECTED)
          && !MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_OPTIMIZATION)
          && !MQLInfoInteger(MQL_VISUAL_MODE);
}

bool Publish(const string temporary, const string destination, const string body,
             const bool overwrite=true)
{
   int file = FileOpen(temporary, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE) return false;
   uint written = FileWriteString(file, body);
   FileFlush(file);
   FileClose(file);
   if(written != StringLen(body)) { FileDelete(temporary); return false; }
   if(!FileMove(temporary, 0, destination, overwrite ? FILE_REWRITE : 0))
   { FileDelete(temporary); return false; }
   return true;
}

string Number(const double value, const int digits=8)
{
   return DoubleToString(value, digits);
}

string EntryComment(const ulong position)
{
   for(int i=0; i<HistoryDealsTotal(); i++)
   {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetInteger(deal, DEAL_POSITION_ID) != (long)position
         || HistoryDealGetInteger(deal, DEAL_ENTRY) != DEAL_ENTRY_IN
         || HistoryDealGetInteger(deal, DEAL_MAGIC) != VSIGNAL_MAGIC) continue;
      string comment = HistoryDealGetString(deal, DEAL_COMMENT);
      if(SafeComment(comment)) return comment;
      ulong order = (ulong)HistoryDealGetInteger(deal, DEAL_ORDER);
      comment = HistoryOrderGetString(order, ORDER_COMMENT);
      if(SafeComment(comment)) return comment;
   }
   return "";
}

double EntryFeeShare(const ulong position, const double closed_volume)
{
   double entry_volume = 0, entry_fees = 0;
   for(int i=0; i<HistoryDealsTotal(); i++)
   {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetInteger(deal, DEAL_POSITION_ID) != (long)position
         || HistoryDealGetInteger(deal, DEAL_ENTRY) != DEAL_ENTRY_IN
         || HistoryDealGetInteger(deal, DEAL_MAGIC) != VSIGNAL_MAGIC) continue;
      entry_volume += HistoryDealGetDouble(deal, DEAL_VOLUME);
      entry_fees -= HistoryDealGetDouble(deal, DEAL_COMMISSION)
                    + HistoryDealGetDouble(deal, DEAL_SWAP);
   }
   return entry_volume > 0 ? entry_fees*closed_volume/entry_volume : 0;
}

// A broker comment as plain text: at most 32 of the characters MT5 itself writes there.
string Plain(const string value)
{
   string out = "";
   for(int i=0; i<StringLen(value) && StringLen(out)<32; i++)
   {
      ushort c = StringGetCharacter(value, i);
      if((c>='0'&&c<='9')||(c>='a'&&c<='z')||(c>='A'&&c<='Z')||c==' '||c=='.'||c=='['||c==']'||c==':'||c=='%'||c=='-'||c=='/')
         out += ShortToString(c);
   }
   return out;
}

// A value the broker does not provide is left out, never written as zero.
string Positive(const string name, const double value, const int digits=8)
{
   return value > 0 && MathIsValidNumber(value) ? ",\""+name+"\":\""+Number(value,digits)+"\"" : "";
}

string Currency(const string name, const string value)
{
   if(StringLen(value) != 3) return "";
   for(int i=0; i<3; i++)
   {
      ushort c = StringGetCharacter(value,i);
      if(c < 'A' || c > 'Z') return "";
   }
   return ",\""+name+"\":\""+value+"\"";
}

// Facts about the symbol, read only. Nothing here can place or change an order.
string Specification(const double ask)
{
   string text = Positive("tick_value", SymbolInfoDouble(SYMBOL_NAME,SYMBOL_TRADE_TICK_VALUE))
      + Currency("profit_currency", SymbolInfoString(SYMBOL_NAME,SYMBOL_CURRENCY_PROFIT))
      + Currency("margin_currency", SymbolInfoString(SYMBOL_NAME,SYMBOL_CURRENCY_MARGIN));
   double margin = 0;
   if(OrderCalcMargin(ORDER_TYPE_BUY, SYMBOL_NAME, 1.0, ask, margin))
      text += Positive("margin_per_lot", margin, 2);
   long freeze = SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_FREEZE_LEVEL);
   long swap = SymbolInfoInteger(SYMBOL_NAME,SYMBOL_SWAP_MODE);
   text += ",\"freeze_level_points\":"+IntegerToString(MathMax(0,freeze))
      +",\"swap_mode\":"+IntegerToString(swap)
      +",\"swap_long\":\""+Number(SymbolInfoDouble(SYMBOL_NAME,SYMBOL_SWAP_LONG),4)+"\""
      +",\"swap_short\":\""+Number(SymbolInfoDouble(SYMBOL_NAME,SYMBOL_SWAP_SHORT),4)+"\""
      +",\"commission_reviewed\":"+(ApprovedCommissionPerLot >= 0 ? "true" : "false");
   const string days[7] = {"SUN","MON","TUE","WED","THU","FRI","SAT"};
   string sessions = "";
   for(int day=0; day<7; day++)
      for(uint index=0; index<10; index++)
      {
         datetime from = 0, to = 0;
         if(!SymbolInfoSessionTrade(SYMBOL_NAME,(ENUM_DAY_OF_WEEK)day,index,from,to)) break;
         sessions += days[day]+":"+IntegerToString((long)from)+"-"+IntegerToString((long)to)+";";
      }
   if(sessions != "") text += ",\"sessions\":\""+sessions+"\"";
   return text;
}

void ExportState()
{
   if(!Identity()) return;
   MqlTick tick;
   if(!SymbolInfoTick(SYMBOL_NAME, tick) || tick.bid <= 0 || tick.ask < tick.bid) return;
   int positions_total = PositionsTotal();
   int pending_orders_total = OrdersTotal();
   datetime from = TimeCurrent() - 7*86400;
   datetime through = TimeCurrent() + 60;
   if(positions_total > 100 || pending_orders_total > 100 || !HistorySelect(from, through)
      || HistoryOrdersTotal() > 500 || HistoryDealsTotal() > 500) return;
   int digits = (int)SymbolInfoInteger(SYMBOL_NAME, SYMBOL_DIGITS);
   double point = SymbolInfoDouble(SYMBOL_NAME, SYMBOL_POINT);
   double volume_min = SymbolInfoDouble(SYMBOL_NAME, SYMBOL_VOLUME_MIN);
   double volume_step = SymbolInfoDouble(SYMBOL_NAME, SYMBOL_VOLUME_STEP);
   double volume_max = SymbolInfoDouble(SYMBOL_NAME, SYMBOL_VOLUME_MAX);
   double contract = SymbolInfoDouble(SYMBOL_NAME, SYMBOL_TRADE_CONTRACT_SIZE);
   bool tradable = ApprovedCommissionPerLot >= 0
       && SymbolInfoInteger(SYMBOL_NAME, SYMBOL_TRADE_MODE) == SYMBOL_TRADE_MODE_FULL;
   if(digits < 1 || digits > 8 || point <= 0 || volume_min <= 0 || volume_step <= 0
      || volume_max < volume_min || contract <= 0) return;
   string login = IntegerToString(ApprovedAccountLogin);
   string masked = "****" + StringSubstr(login, StringLen(login)-3);
   string state = "{"+BuildFacts()+"\"account_binding\":\""+AccountBinding+"\","
      +"\"broker_utc_offset_seconds\":"+IntegerToString(BrokerUtcOffsetSeconds)+","
      +"\"is_demo\":true,"
      +"\"server\":\""+ApprovedServer+"\",\"login_masked\":\""+masked+"\","
      +"\"currency\":\""+AccountInfoString(ACCOUNT_CURRENCY)+"\","
      +"\"balance\":\""+Number(AccountInfoDouble(ACCOUNT_BALANCE),2)+"\","
      +"\"equity\":\""+Number(AccountInfoDouble(ACCOUNT_EQUITY),2)+"\","
      +"\"free_margin\":\""+Number(AccountInfoDouble(ACCOUNT_MARGIN_FREE),2)+"\","
      +"\"leverage\":"+IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE))+","
      +"\"read_at_utc\":\""+UtcText(TimeGMT())+"\","
      +"\"tick_at_utc\":\""+UtcText(tick.time-BrokerUtcOffsetSeconds)+"\","
      +"\"bid\":\""+Number(tick.bid,digits)+"\","
      +"\"ask\":\""+Number(tick.ask,digits)+"\","
      +"\"symbol_spec\":{\"symbol\":\""+SYMBOL_NAME+"\","
      +"\"volume_min\":\""+Number(volume_min)+"\","
      +"\"volume_step\":\""+Number(volume_step)+"\","
      +"\"volume_max\":\""+Number(volume_max)+"\","
      +"\"contract_size\":\""+Number(contract)+"\","
      +"\"point\":\""+Number(point,digits)+"\","
      +"\"tick_size\":\""+Number(SymbolInfoDouble(SYMBOL_NAME,SYMBOL_TRADE_TICK_SIZE),digits)+"\","
      +"\"execution_mode\":"+IntegerToString((int)SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_EXEMODE))+","
      +"\"digits\":"+IntegerToString(digits)+","
      +"\"commission_per_lot\":\""+Number(MathMax(0,ApprovedCommissionPerLot),2)+"\","
      +"\"filling_flags\":"+IntegerToString((int)SymbolInfoInteger(SYMBOL_NAME,SYMBOL_FILLING_MODE))+","
      +"\"stop_level_points\":"+IntegerToString((int)SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_STOPS_LEVEL))+","
      +"\"trade_allowed\":"+(tradable ? "true" : "false")+Specification(tick.ask)+"},"
      +"\"margin_mode\":"+IntegerToString((int)AccountInfoInteger(ACCOUNT_MARGIN_MODE))+","
      +"\"pending_orders_total\":"+IntegerToString(pending_orders_total)+","
      +"\"positions_total\":"+IntegerToString(positions_total)+",\"positions\":[";
   for(int i=0; i<positions_total; i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket)) return;
      string comment = PositionGetString(POSITION_COMMENT);
      // A broker may rewrite the position comment; the entry deal or order still names it.
      if(!SafeComment(comment)) comment = EntryComment((ulong)PositionGetInteger(POSITION_IDENTIFIER));
      if(i > 0) state += ",";
      state += "{\"ticket\":\""+IntegerToString(ticket)+"\",\"intent_comment\":\""+comment+"\","
         +"\"magic\":"+IntegerToString(PositionGetInteger(POSITION_MAGIC))+","
         +"\"direction\":\""+(PositionGetInteger(POSITION_TYPE)==POSITION_TYPE_BUY ? "BUY" : "SELL")+"\","
         +"\"lot\":\""+Number(PositionGetDouble(POSITION_VOLUME))+"\","
         +"\"entry\":\""+Number(PositionGetDouble(POSITION_PRICE_OPEN),digits)+"\","
         +"\"sl\":\""+Number(PositionGetDouble(POSITION_SL),digits)+"\","
         +"\"tp\":\""+Number(PositionGetDouble(POSITION_TP),digits)+"\","
         +"\"opened_utc\":\""+UtcText((datetime)PositionGetInteger(POSITION_TIME)-BrokerUtcOffsetSeconds)+"\"}";
   }
   state += "],\"history_complete\":true,\"history_from_utc\":\""
      +UtcText(from-BrokerUtcOffsetSeconds)+"\",\"history_through_utc\":\""
      +UtcText(through-BrokerUtcOffsetSeconds)+"\",\"closed_deals\":[";
   int exported = 0;
   for(int i=0; i<HistoryDealsTotal(); i++)
   {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0 || HistoryDealGetInteger(ticket, DEAL_ENTRY) != DEAL_ENTRY_OUT) continue;
      string comment = EntryComment((ulong)HistoryDealGetInteger(ticket, DEAL_POSITION_ID));
      if(!SafeComment(comment)) continue;
      long reason = HistoryDealGetInteger(ticket, DEAL_REASON);
      ulong closer = (ulong)HistoryDealGetInteger(ticket, DEAL_ORDER);
      long closer_reason = closer > 0 && HistoryOrderSelect(closer)
                           ? HistoryOrderGetInteger(closer, ORDER_REASON) : -1;
      if(exported++ > 0) state += ",";
      state += "{\"position_id\":\""+IntegerToString(HistoryDealGetInteger(ticket, DEAL_POSITION_ID))+"\","
         +"\"intent_comment\":\""+comment+"\",\"magic\":"+IntegerToString(VSIGNAL_MAGIC)+","
         +"\"exit_price\":\""+Number(HistoryDealGetDouble(ticket, DEAL_PRICE),digits)+"\","
         +"\"volume\":\""+Number(HistoryDealGetDouble(ticket, DEAL_VOLUME))+"\","
         +"\"exit_reason\":\""+(reason==DEAL_REASON_TP ? "TP" :
             (reason==DEAL_REASON_SL ? "SL" :
              (reason==DEAL_REASON_EXPERT ? "TIME_LIMIT" : "OTHER")))+"\","
         // The broker's own words, unread here: the engine classifies them.
         +"\"deal_reason\":"+IntegerToString(reason)+",\"order_reason\":"+IntegerToString(closer_reason)+","
         +"\"close_comment\":\""+Plain(HistoryDealGetString(ticket, DEAL_COMMENT))+"\","
         +"\"closed_utc\":\""+UtcText((datetime)HistoryDealGetInteger(ticket,DEAL_TIME)-BrokerUtcOffsetSeconds)+"\","
         +"\"gross\":\""+Number(HistoryDealGetDouble(ticket,DEAL_PROFIT),2)+"\","
         +"\"fees\":\""+Number(-HistoryDealGetDouble(ticket,DEAL_COMMISSION)
                                   -HistoryDealGetDouble(ticket,DEAL_SWAP)
                                   +EntryFeeShare((ulong)HistoryDealGetInteger(ticket,DEAL_POSITION_ID),
                                                  HistoryDealGetDouble(ticket,DEAL_VOLUME)),2)+"\"}";
   }
   state += "]}";
   Publish("VSignalDemoState.part", STATE_FILE, state);
}

void Refuse(const string id, const string reason)
{
   string key = Hex(id,64) ? id : "unknown";
   string path = "VSignalDemoRefusal_"+key+".txt";
   if(FileIsExist(path)) return;
   Publish("VSignalDemoRefusal.part", path,
           "command_id="+key+"\r\nreason="+reason+"\r\n", false);
   Print("Victory AI Demo command refused: "+reason);
}

void Receipt(const string id, const uint retcode, const ulong order,
             const ulong deal, const ulong position)
{
   string body = "command_id="+id+"\r\nretcode="+IntegerToString(retcode)
      +"\r\norder_ticket="+(order>0 ? IntegerToString(order) : "")
      +"\r\ndeal_ticket="+(deal>0 ? IntegerToString(deal) : "")
      +"\r\nposition_id="+(position>0 ? IntegerToString(position) : "")+"\r\n";
   Publish("VSignalDemoReceipt.part", "VSignalDemoReceipt_"+id+".txt", body);
}

#ifdef VSIGNAL_DEMO_ORDER_SEND
// The selected position's own comment, or the one its entry deal or order carried.
string OwnedComment(const ulong ticket)
{
   string comment = PositionGetString(POSITION_COMMENT);
   ulong identifier = (ulong)PositionGetInteger(POSITION_IDENTIFIER);
   if(!SafeComment(comment) && HistorySelectByPosition(identifier))
      comment = EntryComment(identifier);
   return PositionSelectByTicket(ticket) ? comment : "";
}

// 4B-2: an ordinary command needs the native session the host mirrored here.
// Same session id, same account binding, not expired, entries not paused
// (a protective close still passes). The legacy one-order UAT exists only in a
// build that also defines VSIGNAL_DEMO_UAT_SEND; the ordinary one refuses it.
const string SESSION_FILE = "VSignalDemoSession.txt";
bool SessionAllows(const string body, const bool closing)
{
   if(Field(body,"uat_only") == "1")
   {
#ifdef VSIGNAL_DEMO_UAT_SEND
      return true;
#else
      return false;
#endif
   }
   if(!FileIsExist(SESSION_FILE)) return false;
   int file = FileOpen(SESSION_FILE, FILE_READ|FILE_SHARE_READ|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE) return false;
   string session = "";
   while(!FileIsEnding(file)) session += FileReadString(file)+"\n";
   FileClose(file);
   string id = Field(session,"session_id");
   if(id == "" || id != Field(body,"session_id")) return false;
   if(Field(session,"account_binding") != AccountBinding) return false;
   if(TimeGMT() > (datetime)StringToInteger(Field(session,"expires_epoch"))) return false;
   // An entry without SL/TP needs the owner's explicit choice in this very session.
   if(!closing && Field(body,"unprotected") == "1" && Field(session,"unprotected") != "1")
      return false;
   return closing || Field(session,"entries") == "1";
}
#endif

void ProcessCommand()
{
#ifndef VSIGNAL_DEMO_ORDER_SEND
   return;
#else
   if(!FileIsExist(COMMAND_FILE)) return;
   if(!Identity()) { Refuse("", "ACCOUNT_IDENTITY"); return; }
   if(ApprovedCommissionPerLot < 0) { Refuse("", "COMMISSION_UNREVIEWED"); return; }
   int file = FileOpen(COMMAND_FILE, FILE_READ|FILE_SHARE_READ|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE) { Refuse("", "COMMAND_OPEN_FAILED"); return; }
   string body = "";
   while(!FileIsEnding(file)) body += FileReadString(file)+"\n";
   FileClose(file);
   string id = Field(body,"command_id");
   if(!Hex(id,64)) { Refuse(id, "COMMAND_ID_INVALID"); return; }
   if(Field(body,"account_binding") != AccountBinding)
   { Refuse(id, "ACCOUNT_BINDING_MISMATCH"); return; }
   if((long)StringToInteger(Field(body,"account_login")) != ApprovedAccountLogin)
   { Refuse(id, "ACCOUNT_LOGIN_MISMATCH"); return; }
   if(Field(body,"symbol") != SYMBOL_NAME) { Refuse(id, "SYMBOL_MISMATCH"); return; }
   if(Field(body,"action") != "TRADE_ACTION_DEAL")
   { Refuse(id, "ACTION_INVALID"); return; }
   if(Field(body,"magic") != IntegerToString(VSIGNAL_MAGIC))
   { Refuse(id, "MAGIC_INVALID"); return; }
   if(!SafeComment(Field(body,"comment"))) { Refuse(id, "COMMENT_INVALID"); return; }
   if(Field(body,"type_time") != "ORDER_TIME_GTC")
   { Refuse(id, "TIME_TYPE_INVALID"); return; }
   datetime expires = (datetime)StringToInteger(Field(body,"expires_epoch"));
   if(TimeGMT() > expires) { Refuse(id, "COMMAND_EXPIRED"); return; }
   if(expires > TimeGMT()+45) { Refuse(id, "EXPIRY_TOO_FAR"); return; }
   if(Field(body,"uat_only") == "1" && (PositionsTotal()!=0 || OrdersTotal()!=0))
   { Refuse(id, "UAT_BOOK_NOT_FLAT"); return; }
   string claim = "VSignalDemoClaim_"+id+".txt";
   if(FileIsExist(claim)) { Refuse(id, "DUPLICATE_CLAIM"); return; }
   if(FileIsExist("VSignalDemoReceipt_"+id+".txt"))
   { Refuse(id, "ALREADY_RECEIPTED"); return; }
   bool buy = Field(body,"type") == "ORDER_TYPE_BUY";
   if(!buy && Field(body,"type") != "ORDER_TYPE_SELL")
   { Refuse(id, "SIDE_INVALID"); return; }
   bool closing = Field(body,"close_only") == "1";
   ulong position_ticket = 0;
   if(closing)
   {
      string position_text = Field(body,"position");
      if(position_text == "" || StringLen(position_text) > 20)
      { Refuse(id, "CLOSE_POSITION_INVALID"); return; }
      position_ticket = (ulong)StringToInteger(position_text);
      if(position_ticket == 0 || !PositionSelectByTicket(position_ticket)
         || PositionGetString(POSITION_SYMBOL) != SYMBOL_NAME
         || PositionGetInteger(POSITION_MAGIC) != VSIGNAL_MAGIC
         || OwnedComment(position_ticket) != Field(body,"comment")
         || (buy && PositionGetInteger(POSITION_TYPE) != POSITION_TYPE_SELL)
         || (!buy && PositionGetInteger(POSITION_TYPE) != POSITION_TYPE_BUY))
      { Refuse(id, "CLOSE_OWNERSHIP_MISMATCH"); return; }
   }
   bool unprotected = Field(body,"unprotected") == "1";
   double lot = StringToDouble(Field(body,"volume"));
   double sl = StringToDouble(Field(body,"sl"));
   double tp = StringToDouble(Field(body,"tp"));
   double requested = StringToDouble(Field(body,"price"));
   MqlTick tick;
   if(!SymbolInfoTick(SYMBOL_NAME,tick) || tick.bid <= 0 || tick.ask < tick.bid)
   { Refuse(id, "TICK_INVALID"); return; }
   if(TimeGMT()-(tick.time-BrokerUtcOffsetSeconds) < 0
      || TimeGMT()-(tick.time-BrokerUtcOffsetSeconds) > 5)
   { Refuse(id, "TICK_STALE_OR_FUTURE"); return; }
   double point = SymbolInfoDouble(SYMBOL_NAME,SYMBOL_POINT);
   double tick_size = SymbolInfoDouble(SYMBOL_NAME,SYMBOL_TRADE_TICK_SIZE);
   double step = SymbolInfoDouble(SYMBOL_NAME,SYMBOL_VOLUME_STEP);
   double price = buy ? tick.ask : tick.bid;
   int deviation = (int)StringToInteger(Field(body,"deviation"));
   double minimum_stop = SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_STOPS_LEVEL)*point;
   if(SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_MODE) != SYMBOL_TRADE_MODE_FULL)
   { Refuse(id, "BROKER_TRADE_DISABLED"); return; }
   if(!MathIsValidNumber(lot) || !MathIsValidNumber(sl)
      || !MathIsValidNumber(tp) || !MathIsValidNumber(requested))
   { Refuse(id, "NUMERIC_INVALID"); return; }
   if(lot < SymbolInfoDouble(SYMBOL_NAME,SYMBOL_VOLUME_MIN)
      || lot > SymbolInfoDouble(SYMBOL_NAME,SYMBOL_VOLUME_MAX))
   { Refuse(id, "VOLUME_OUT_OF_RANGE"); return; }
   if(step <= 0 || MathAbs(lot/step-MathRound(lot/step)) > 0.000001)
   { Refuse(id, "VOLUME_STEP_INVALID"); return; }
   if(point <= 0 || deviation < 0 || deviation > 1000)
   { Refuse(id, "DEVIATION_INVALID"); return; }
   int mode = (int)SymbolInfoInteger(SYMBOL_NAME,SYMBOL_TRADE_EXEMODE);
   if(mode > 2 || Field(body,"execution_mode") != IntegerToString(mode))
   { Refuse(id, "EXECUTION_MODE_CHANGED"); return; }
   if(tick_size < point || MathAbs(tick_size-StringToDouble(Field(body,"tick_size"))) > point*0.000001)
   { Refuse(id, "TICK_SIZE_CHANGED"); return; }
   if(MathAbs(requested/tick_size-MathRound(requested/tick_size)) > 0.000001
      || (!closing && (MathAbs(sl/tick_size-MathRound(sl/tick_size)) > 0.000001
         || MathAbs(tp/tick_size-MathRound(tp/tick_size)) > 0.000001)))
   { Refuse(id, "PRICE_OFF_TICK_GRID"); return; }
   double max_spread = StringToDouble(Field(body,"max_spread"));
   if(max_spread <= 0 || tick.ask-tick.bid > max_spread+point*0.000001)
   { Refuse(id, "SPREAD_LIMIT"); return; }
   if(!closing)
   {
      double max_loss = StringToDouble(Field(body,"max_cash_loss"));
      double worst = price+(buy ? 1 : -1)*deviation*point;
      double fee = 2*MathCeil(lot*ApprovedCommissionPerLot*100-0.000001)/100;
      // Without a stop there is no distance to price: the engine's planned loss stands.
      double loss = unprotected ? fee
         : MathAbs(worst-sl)*lot*SymbolInfoDouble(SYMBOL_NAME,SYMBOL_TRADE_CONTRACT_SIZE)+fee;
      if(max_loss <= 0 || loss > max_loss+0.000001)
      { Refuse(id, "CASH_RISK_LIMIT"); return; }
   }
   if(MathAbs(price-requested) > deviation*point)
   { Refuse(id, "QUOTE_MOVED"); return; }
   if(closing && MathAbs(lot-PositionGetDouble(POSITION_VOLUME)) > 0.000001)
   { Refuse(id, "CLOSE_VOLUME_MISMATCH"); return; }
   if(!closing)
   {
      if(unprotected ? (sl != 0 || tp != 0) : (sl <= 0 || tp <= 0))
      { Refuse(id, "PROTECTIVE_EXIT_MISSING"); return; }
      if(!unprotected && ((buy && !(sl < tick.bid-minimum_stop && tp > tick.bid+minimum_stop))
         || (!buy && !(tp < tick.ask-minimum_stop && sl > tick.ask+minimum_stop))))
      { Refuse(id, "PROTECTIVE_EXIT_DISTANCE"); return; }
   }
   string fill = Field(body,"type_filling");
   int modes = (int)SymbolInfoInteger(SYMBOL_NAME,SYMBOL_FILLING_MODE);
   if(fill != "ORDER_FILLING_IOC" && fill != "ORDER_FILLING_FOK")
   { Refuse(id, "FILL_INVALID"); return; }
   if((fill == "ORDER_FILLING_IOC" && (modes & SYMBOL_FILLING_IOC)==0)
      || (fill == "ORDER_FILLING_FOK" && (modes & SYMBOL_FILLING_FOK)==0))
   { Refuse(id, "FILL_UNSUPPORTED"); return; }
   // Revalidated immediately before the claim and the broker call.
   if(!SessionAllows(body, closing)) { Refuse(id, "SESSION_NOT_CURRENT"); return; }
   // Claim before broker call. A crash can strand one intent, never replay it.
   if(!Publish("VSignalDemoClaim.part", claim, id, false))
   { Refuse(id, "CLAIM_PUBLISH_FAILED"); return; }
   MqlTradeRequest request = {};
   MqlTradeResult result = {};
   request.action = TRADE_ACTION_DEAL;
   request.symbol = SYMBOL_NAME;
   if(closing) request.position = position_ticket;
   request.type = buy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   request.volume = lot;
   request.price = price;
   if(!closing) { request.sl = sl; request.tp = tp; }
   request.deviation = deviation;
   request.magic = VSIGNAL_MAGIC;
   request.comment = Field(body,"comment");
   request.type_filling = fill=="ORDER_FILLING_IOC" ? ORDER_FILLING_IOC : ORDER_FILLING_FOK;
   request.type_time = ORDER_TIME_GTC;
   MqlTradeCheckResult checked = {};
   if(!OrderCheck(request,checked) || checked.retcode != 0)
   {
      Receipt(id, checked.retcode>0 ? checked.retcode : 10013, 0, 0, 0);
      return;
   }
   bool sent = OrderSend(request,result);
   ulong position = 0;
   if(result.deal > 0 && HistoryDealSelect(result.deal))
      position = (ulong)HistoryDealGetInteger(result.deal, DEAL_POSITION_ID);
   Receipt(id, sent ? result.retcode : (result.retcode>0 ? result.retcode : 10011),
           result.order, result.deal, position);
#endif
}

void ProcessMobile()
{
#ifndef VSIGNAL_DEMO_MOBILE_SEND
   return;
#else
   if(!Identity() || !FileIsExist("VSignalDemoMobileAlert.txt")) return;
   int file = FileOpen("VSignalDemoMobileAlert.txt", FILE_READ|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE) return;
   string body = "";
   while(!FileIsEnding(file)) body += FileReadString(file)+"\n";
   FileClose(file);
   string id = Field(body,"alert_id");
   string attempt = Field(body,"attempt");
   string pairing = Field(body,"pairing_id");
   string message = Field(body,"message");
   if(StringLen(id) < 1 || StringLen(id) > 12 || (long)StringToInteger(id) <= 0
      || (attempt != "1" && attempt != "2" && attempt != "3")
      || !Hex(pairing, 32) || Field(body,"account_binding") != AccountBinding
      || StringLen(message) < 1 || StringLen(message) > 160
      || (StringFind(message,"Victory AI") != 0 && StringFind(message,"VSignal") != 0)) return;
   // SendNotification allows 10 calls a minute: one per two timer passes at most.
   static datetime last_call = 0;
   if(TimeLocal() - last_call < 7) return;
   string key = id+"_"+attempt+"_"+pairing;
   string claim = "VSignalDemoMobileClaim_"+key+".txt";
   if(FileIsExist(claim) || FileIsExist("VSignalDemoMobileReceipt_"+key+".txt")) return;
   // Claim before the call. A crash strands one message, never repeats it.
   if(!Publish("VSignalDemoMobileClaim.part", claim, key, false)) return;
   bool accepted = false;
   int code = 0;
   if(TimeGMT() >= (datetime)StringToInteger(Field(body,"expires_epoch"))) code = 90001;
   else if(!TerminalInfoInteger(TERMINAL_NOTIFICATIONS_ENABLED)
           || !TerminalInfoInteger(TERMINAL_MQID)) code = 4517;
   else
   {
      last_call = TimeLocal();
      ResetLastError();
      accepted = SendNotification(message);
      if(!accepted) code = GetLastError();
   }
   string receipt = "alert_id="+id+"\r\nattempt="+attempt+"\r\npairing_id="+pairing+"\r\naccepted="
                    +(accepted ? "1" : "0")+"\r\ncode="+IntegerToString(code)+"\r\n";
   Publish("VSignalDemoMobileReceipt.part", "VSignalDemoMobileReceipt_"+key+".txt", receipt);
#endif
}

// What this compiled build contains, so the page and the launcher never have to guess.
string BuildFacts()
{
   bool order_code = false, notify_code = false;
#ifdef VSIGNAL_DEMO_ORDER_SEND
   order_code = true;
#endif
#ifdef VSIGNAL_DEMO_MOBILE_SEND
   notify_code = true;
#endif
   bool push = TerminalInfoInteger(TERMINAL_NOTIFICATIONS_ENABLED) != 0
               && TerminalInfoInteger(TERMINAL_MQID) != 0;
   return "\"ea\":{\"order_code\":"+(order_code ? "true" : "false")
      +",\"notify_code\":"+(notify_code ? "true" : "false")
      +",\"notify_enabled\":"+(notify_code ? "true" : "false")
      +",\"terminal_push\":"+(push ? "true" : "false")
      +",\"algo_allowed\":"+(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) != 0
          && MQLInfoInteger(MQL_TRADE_ALLOWED) != 0 && AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) != 0
          && AccountInfoInteger(ACCOUNT_TRADE_EXPERT) != 0 ? "true" : "false")
      +",\"read_only\":"+(order_code ? "false" : "true")+"},";
}

// Each worker says what it is, in its own file. The book is the hub's alone.
void ExportWorker(const string name)
{
   Publish("VSignal"+name+"State.part", "VSignal"+name+"State.json",
           "{"+BuildFacts()+"\"account_binding\":\""+AccountBinding+"\",\"read_at_utc\":\""
           +UtcText(TimeGMT())+"\"}");
}

#ifdef VSIGNAL_HUB
#include "VSignalHub.mqh"
#endif

int OnInit()
{
#ifdef VSIGNAL_HUB
   if(HubDuplicate()) return INIT_FAILED;
#endif
   if(MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION)) return INIT_FAILED;
   return EventSetTimer(2) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnTimer()
{
#ifdef VSIGNAL_HUB
   HubTimer();
#else
   if(!Identity()) return;
#ifdef VSIGNAL_DEMO_ORDER_SEND
   ProcessCommand();   // before anything else this worker does
   ExportWorker("Trader");
#endif
#ifdef VSIGNAL_DEMO_MOBILE_SEND
   ProcessMobile();
   ExportWorker("Notifier");
#endif
#endif
}
void OnDeinit(const int reason)
{
   EventKillTimer();
#ifdef VSIGNAL_HUB
   ClearMarks();
   Comment("");
#endif
}
