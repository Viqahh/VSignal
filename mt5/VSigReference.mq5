// Victory AI reference feed. One chart in a dedicated terminal; no send APIs.
#property strict
#property description "Victory AI read-only multi-market reference feed"

const ENUM_TIMEFRAMES PERIODS[6] = {PERIOD_M1,PERIOD_M5,PERIOD_M15,PERIOD_M30,PERIOD_H1,PERIOD_H4};
const string PERIOD_NAMES[6] = {"M1","M5","M15","M30","H1","H4"};
string names[32], broker_symbols[32];
int market_count = 0, cursor = 0;
datetime last_backfill[192];
datetime last_exported_bar[192];
long approved_login = 0;
string approved_server = "";

bool SafeName(const string value,const int max_length=32)
{
   if(StringLen(value)<1 || StringLen(value)>max_length) return false;
   for(int i=0;i<StringLen(value);i++)
   {
      ushort c=StringGetCharacter(value,i);
      if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')
           ||c=='.'||c=='_'||c=='#'||c=='-')) return false;
   }
   return true;
}

string Clean(const string value)
{
   string result="";
   for(int i=0;i<StringLen(value) && i<96;i++)
   {
      ushort c=StringGetCharacter(value,i);
      result+=(c>=32 && c<127 && c!='"' && c!='\\') ? ShortToString(c) : " ";
   }
   return result;
}

bool Configured()
{
   if(!FileIsExist("VSignalReferenceOnly.marker")) return false;
   int file=FileOpen("VSignalReference.txt",FILE_READ|FILE_TXT|FILE_ANSI,0,CP_UTF8);
   if(file==INVALID_HANDLE) return false;
   int count=0;
   string login="",server="";
   bool valid=true, schema=false;
   while(!FileIsEnding(file))
   {
      string line=FileReadString(file);
      StringTrimRight(line);
      if(line=="schema=1") { if(schema) valid=false; schema=true; }
      else if(StringFind(line,"login=")==0) { if(login!="") valid=false; login=StringSubstr(line,6); }
      else if(StringFind(line,"server=")==0) { if(server!="") valid=false; server=StringSubstr(line,7); }
      else if(StringFind(line,"market=")==0)
      {
         string value=StringSubstr(line,7);
         int separator=StringFind(value,"|");
         if(separator<=0 || count>=32) { valid=false; break; }
         string canonical=StringSubstr(value,0,separator);
         string symbol=StringSubstr(value,separator+1);
         if(!SafeName(canonical)||!SafeName(symbol)) { valid=false; break; }
         for(int i=0;i<count;i++) if(names[i]==canonical) valid=false;
         if(!valid) break;
         names[count]=canonical;
         broker_symbols[count]=symbol;
         count++;
      }
      else if(line!="") { valid=false; break; }
   }
   FileClose(file);
   if(!valid || !schema || count==0 || StringLen(login)<4 || StringLen(login)>16
      || !SafeName(server,64)) return false;
   for(int i=0;i<StringLen(login);i++)
      if(StringGetCharacter(login,i)<'0'||StringGetCharacter(login,i)>'9') return false;
   approved_login=(long)StringToInteger(login);
   approved_server=server;
   market_count=count;
   return AccountInfoInteger(ACCOUNT_LOGIN)==approved_login
      && AccountInfoString(ACCOUNT_SERVER)==approved_server
      && TerminalInfoInteger(TERMINAL_CONNECTED)
      && !MQLInfoInteger(MQL_TESTER) && !MQLInfoInteger(MQL_OPTIMIZATION);
}

string Sessions(const string symbol,const bool quotes)
{
   string result="";
   for(int day=0;day<7;day++)
      for(uint index=0;index<10;index++)
      {
         datetime from=0,to=0;
         bool found=quotes ? SymbolInfoSessionQuote(symbol,(ENUM_DAY_OF_WEEK)day,index,from,to)
                           : SymbolInfoSessionTrade(symbol,(ENUM_DAY_OF_WEEK)day,index,from,to);
         if(!found) break;
         result+=IntegerToString(day)+":"+IntegerToString((long)from)+"-"
            +IntegerToString((long)to)+";";
      }
   return result;
}

void ExportPage(const int market,const int period)
{
   string symbol=broker_symbols[market],canonical=names[market];
   if(!SymbolSelect(symbol,true)) return;
   if(SymbolInfoInteger(symbol,SYMBOL_CUSTOM)) return;
   long mode=SymbolInfoInteger(symbol,SYMBOL_CHART_MODE);
   if(mode!=SYMBOL_CHART_MODE_BID && mode!=SYMBOL_CHART_MODE_LAST) return;
   MqlRates bars[];
   int slot=market*6+period;
   // 30s plus the bounded 24s sweep stays within the adapter's 60s freshness gate.
   bool backfill=last_backfill[slot]==0 || TimeGMT()-last_backfill[slot]>=30;
   if(!backfill)
   {
      MqlRates latest[];
      if(CopyRates(symbol,PERIODS[period],1,1,latest)!=1
         || latest[0].time==last_exported_bar[slot]) return;
   }
   int requested=backfill ? 121 : 3;
   int count=CopyRates(symbol,PERIODS[period],1,requested,bars);
   if(count<1 || count>requested) return;
   string payload="{\"schema\":1,\"login\":\""+IntegerToString(approved_login)
      +"\",\"server\":\""+approved_server+"\",\"instrument\":\""+canonical
      +"\",\"symbol\":\""+symbol+"\",\"timeframe\":\""+PERIOD_NAMES[period]
      +"\",\"read_utc_epoch\":"+IntegerToString((long)TimeGMT())
      +",\"broker_epoch\":"+IntegerToString((long)TimeTradeServer())
      +",\"quote_basis\":\""+(mode==SYMBOL_CHART_MODE_BID ? "BID" : "LAST")
      +"\",\"currency_base\":\""+SymbolInfoString(symbol,SYMBOL_CURRENCY_BASE)
      +"\",\"currency_profit\":\""+SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT)
      +"\",\"description\":\""+Clean(SymbolInfoString(symbol,SYMBOL_DESCRIPTION))
      +"\",\"contract_size\":\""+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE),8)
      +"\",\"tick_size\":\""+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE),8)
      +"\",\"digits\":"+IntegerToString(SymbolInfoInteger(symbol,SYMBOL_DIGITS))
      +",\"trade_calc_mode\":"+IntegerToString(SymbolInfoInteger(symbol,SYMBOL_TRADE_CALC_MODE))
      +",\"sessions\":\""+Sessions(symbol,false)
      +"\",\"quote_sessions\":\""+Sessions(symbol,true)+"\",\"bars\":[";
   for(int i=0;i<count;i++)
   {
      if(i>0) payload+=",";
      payload+="{\"time\":"+IntegerToString((long)bars[i].time)
         +",\"open\":\""+DoubleToString(bars[i].open,8)
         +"\",\"high\":\""+DoubleToString(bars[i].high,8)
         +"\",\"low\":\""+DoubleToString(bars[i].low,8)
         +"\",\"close\":\""+DoubleToString(bars[i].close,8)+"\"}";
   }
   payload+="]}";
   string target="VSignalReference_"+canonical+"_"+PERIOD_NAMES[period]+".json";
   string temporary=target+".part";
   int file=FileOpen(temporary,FILE_WRITE|FILE_TXT|FILE_ANSI,0,CP_UTF8);
   if(file==INVALID_HANDLE) return;
   uint written=FileWriteString(file,payload);
   FileFlush(file);
   FileClose(file);
   if(written!=StringLen(payload)) { FileDelete(temporary); return; }
   if(!FileMove(temporary,0,target,FILE_REWRITE)) FileDelete(temporary);
   else
   {
      last_exported_bar[slot]=bars[count-1].time;
      if(backfill) last_backfill[slot]=TimeGMT();
   }
}

int OnInit()
{
   if(MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION)
      || !FileIsExist("VSignalReferenceOnly.marker")) return INIT_FAILED;
   return EventSetTimer(1) ? INIT_SUCCEEDED : INIT_FAILED;
}

void OnDeinit(const int reason) { EventKillTimer(); }

void OnTimer()
{
   if(!Configured()) return;
   // Eight pages per second bound terminal work without extra charts.
   for(int i=0;i<8;i++)
   {
      if(cursor>=market_count*6) cursor=0;
      ExportPage(cursor/6,cursor%6);
      cursor++;
   }
}
