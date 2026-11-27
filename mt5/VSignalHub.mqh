// The hub's own part: discovery before an account is bound, the workers afterwards.
// No order, notification or network call. Workers are opened with ChartOpen and a template that
// VSignal.app wrote; they get no permission this EA does not have.
#include "VSignalMarks.mqh"

const string WORKER_NAMES[4] = {"VSignalCandles","VSignalCandles","VSignalTrader","VSignalNotifier"};
const string WORKER_KEYS[4] = {"m15","h1","trader","notifier"};
const ENUM_TIMEFRAMES WORKER_PERIODS[4] = {PERIOD_M15,PERIOD_H1,PERIOD_M1,PERIOD_M1};
// Earlier, separately attached EAs. A terminal moved to one EA keeps their files, not their charts.
const string LEGACY[5] = {"VSigDemoBridge","VSigDemoTrader","VSigNotifier","VSigGoldAutoSnapshot",
                          "VSigDiscover"};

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
}


// Exactly one hub: the one on the older chart stays.
bool HubDuplicate()
{
   for(long chart = ChartFirst(); chart >= 0; chart = ChartNext(chart))
      if(chart != ChartID() && chart < ChartID()
         && ChartGetString(chart, CHART_EXPERT_NAME) == "VSignal") return true;
   return false;
}

string WORKERS = "";

void ManageWorkers()
{
   static datetime opened[4] = {0,0,0,0};
   static long pending[4] = {0,0,0,0};
   string wanted = ReadText("VSignalWorkers.txt");
   // Only the configuration of this very account: a list for another one opens nothing.
   bool ours = Field(wanted,"account_binding") == AccountBinding;
   bool seen[4] = {false,false,false,false};
   long close[];
   for(long chart = ChartFirst(); chart >= 0; chart = ChartNext(chart))
   {
      string name = ChartGetString(chart, CHART_EXPERT_NAME);
      if(name == "" || chart == ChartID()) continue;
      bool drop = name == "VSignal" && chart > ChartID();
      for(int i=0; i<5; i++) if(name == LEGACY[i]) drop = true;
      for(int i=0; i<4; i++)
      {
         if(name != WORKER_NAMES[i] || (i < 2 && ChartPeriod(chart) != WORKER_PERIODS[i])) continue;
         bool keep = ours && Field(wanted,WORKER_KEYS[i]) == "1" && !seen[i]
                     && ChartSymbol(chart) == SYMBOL_NAME;
         if(keep) seen[i] = true; else drop = true;
      }
      if(drop) { int n = ArraySize(close); ArrayResize(close, n+1); close[n] = chart; }
   }
   for(int i=0; i<ArraySize(close); i++) ChartClose(close[i]);
   WORKERS = "";
   for(int i=0; i<4; i++)
   {
      if(seen[i]) { WORKERS += WORKER_KEYS[i]+","; opened[i] = 0; pending[i] = 0; continue; }
      if(!ours || Field(wanted,WORKER_KEYS[i]) != "1") continue;
      if(TimeLocal()-opened[i] < 30) continue;   // one attempt at a time, never a stream of charts
      string file = "VSignalWorker_"+WORKER_KEYS[i]+".tpl";
      if(!FileIsExist(file)) { Print("Victory AI worker template missing: ", file); continue; }
      // ChartApplyTemplate only queues the load. Retry on our same chart instead of leaking charts.
      if(pending[i] != 0 && ChartSymbol(pending[i]) == SYMBOL_NAME
         && ChartGetString(pending[i], CHART_EXPERT_NAME) == "")
      {
         opened[i] = TimeLocal();
         if(!ChartApplyTemplate(pending[i], "\\Files\\"+file))
            Print("Victory AI worker template failed: ", WORKER_KEYS[i], " ", GetLastError());
         continue;
      }
      pending[i] = 0;
      opened[i] = TimeLocal();
      long chart = ChartOpen(SYMBOL_NAME, WORKER_PERIODS[i]);
      if(chart == 0) { Print("Victory AI worker chart failed: ", WORKER_KEYS[i], " ", GetLastError()); continue; }
      pending[i] = chart;
      if(!ChartApplyTemplate(chart, "\\Files\\"+file))
      { Print("Victory AI worker template failed: ", WORKER_KEYS[i], " ", GetLastError()); ChartClose(chart); pending[i] = 0; }
   }
}

void HubTimer()
{
   bool bound = LoadConfig();
   if(!bound) Discover();
   bool ok = bound && Identity();
   if(ok)
   {
      ExportState();
      ManageWorkers();
   }
   Publish("VSignalHub.part", "VSignalHub.json",
      "{"+BuildFacts()+"\"hub\":1,\"account_binding\":\""+AccountBinding
      +"\",\"identity\":"+(ok ? "true" : "false")
      +",\"bound\":"+(bound ? "true" : "false")
      +",\"demo\":"+(AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO ? "true" : "false")
      +",\"connected\":"+(TerminalInfoInteger(TERMINAL_CONNECTED) ? "true" : "false")
      +",\"measured_offset\":"+IntegerToString((long)TimeTradeServer()-(long)TimeGMT())
      +",\"workers\":\""+WORKERS+"\",\"read_at_utc\":\""+UtcText(TimeGMT())+"\"}");
   Comment(ok ? "Victory AI terhubung. Kendalikan dari aplikasi Victory AI." : bound
           ? "Victory AI: akun ini bukan akun Demo yang terdaftar, atau terminal belum tersambung."
           : "Victory AI: lanjutkan pendaftaran di aplikasi Victory AI.");
   if(ok) DrawMarks();   // last, and only when something changed
}
