// VSignal broker discovery. Reads facts about the account and its gold symbols; it has no
// inputs, no trade call, no notification and no network call. Attach to any chart once.
#property strict

string Safe(const string value)
{
   string out = "";
   for(int i=0; i<StringLen(value) && i<96; i++)
   {
      ushort c = StringGetCharacter(value, i);
      out += (c >= 32 && c < 127 && c != '"' && c != '\\') ? ShortToString(c) : " ";
   }
   return out;
}

bool IsGold(const string name)
{
   string upper = name;
   StringToUpper(upper);
   return StringFind(upper,"XAUUSD") >= 0 || StringFind(upper,"GOLD") == 0;
}

string Num(const double value, const int digits=8) { return DoubleToString(value, digits); }

void Discover()
{
   string symbols = "";
   int found = 0;
   for(int i=0; i<SymbolsTotal(false) && found<20; i++)
   {
      string name = SymbolName(i, false);
      if(!IsGold(name)) continue;
      SymbolSelect(name, true);
      MqlTick tick;
      bool quoted = SymbolInfoTick(name, tick) && tick.bid > 0;
      if(found++ > 0) symbols += ",";
      symbols += "{\"symbol\":\""+Safe(name)+"\",\"description\":\""
         +Safe(SymbolInfoString(name,SYMBOL_DESCRIPTION))+"\",\"profit_currency\":\""
         +Safe(SymbolInfoString(name,SYMBOL_CURRENCY_PROFIT))
         +"\",\"digits\":"+IntegerToString(SymbolInfoInteger(name,SYMBOL_DIGITS))
         +",\"contract_size\":\""+Num(SymbolInfoDouble(name,SYMBOL_TRADE_CONTRACT_SIZE))
         +"\",\"volume_min\":\""+Num(SymbolInfoDouble(name,SYMBOL_VOLUME_MIN))
         +"\",\"volume_step\":\""+Num(SymbolInfoDouble(name,SYMBOL_VOLUME_STEP))
         +"\",\"volume_max\":\""+Num(SymbolInfoDouble(name,SYMBOL_VOLUME_MAX))
         +"\",\"tick_size\":\""+Num(SymbolInfoDouble(name,SYMBOL_TRADE_TICK_SIZE))
         +"\",\"tick_value\":\""+Num(SymbolInfoDouble(name,SYMBOL_TRADE_TICK_VALUE))
         +"\",\"trade_mode\":"+IntegerToString(SymbolInfoInteger(name,SYMBOL_TRADE_MODE))
         +",\"execution_mode\":"+IntegerToString(SymbolInfoInteger(name,SYMBOL_TRADE_EXEMODE))
         +",\"filling_flags\":"+IntegerToString(SymbolInfoInteger(name,SYMBOL_FILLING_MODE))
         +",\"quoted\":"+(quoted ? "true" : "false")
         +",\"spread\":\""+Num(quoted ? tick.ask-tick.bid : 0)
         +"\",\"tick_server_epoch\":"+IntegerToString(quoted ? (long)tick.time : 0)+"}";
   }
   long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   string body = "{\"schema\":1,\"read_epoch\":"+IntegerToString((long)TimeGMT())
      +",\"server_epoch\":"+IntegerToString((long)TimeTradeServer())
      +",\"connected\":"+(TerminalInfoInteger(TERMINAL_CONNECTED) ? "true" : "false")
      +",\"login\":\""+IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN))
      +"\",\"server\":\""+Safe(AccountInfoString(ACCOUNT_SERVER))
      +"\",\"company\":\""+Safe(AccountInfoString(ACCOUNT_COMPANY))
      +"\",\"trade_mode\":\""+(mode == ACCOUNT_TRADE_MODE_DEMO ? "DEMO"
                              : mode == ACCOUNT_TRADE_MODE_REAL ? "REAL" : "CONTEST")
      +"\",\"currency\":\""+Safe(AccountInfoString(ACCOUNT_CURRENCY))
      +"\",\"leverage\":"+IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE))
      +",\"margin_mode\":"+IntegerToString(AccountInfoInteger(ACCOUNT_MARGIN_MODE))
      +",\"expert_allowed\":"+(AccountInfoInteger(ACCOUNT_TRADE_EXPERT) ? "true" : "false")
      +",\"terminal_build\":"+IntegerToString(TerminalInfoInteger(TERMINAL_BUILD))
      +",\"symbols\":["+symbols+"]}";
   int file = FileOpen("VSignalDiscovery.part", FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE) return;
   FileWriteString(file, body);
   FileFlush(file);
   FileClose(file);
   FileMove("VSignalDiscovery.part", 0, "VSignalDiscovery.json", FILE_REWRITE);
   Comment("VSignal: data akun terbaca. Lanjutkan di aplikasi VSignal.");
}

int OnInit() { return EventSetTimer(5) ? INIT_SUCCEEDED : INIT_FAILED; }
void OnTimer() { Discover(); }
void OnDeinit(const int reason) { EventKillTimer(); Comment(""); }
