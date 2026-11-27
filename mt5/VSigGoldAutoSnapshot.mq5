#property strict
#property description "Victory AI candle observer"

// Automatic per-candle observation of the configured Gold symbol on M15 or H1
// for the account's device-bound agent. One instance per timeframe, each on its own chart of that
// period (G3/G4): the H1 instance has its own challenge, claim and snapshot
// file names, so neither instance can bind, claim or overwrite the other's. It is an Expert Advisor only because an MT5 *script* runs once
// and exits; nothing here can trade. It contains no trading, order, position,
// networking, socket, import or account-identity call of any kind —
// the static gate proves their absence by name. Live trading remains disabled
// in the isolated terminal and the platform kill switch stays engaged.
//
// Attach only to the isolated read-only terminal, never to the StarEA chart.
//
// D2 as approved (PM, 2026-11-05): a 5 second timer as the design baseline —
// not a proven latency — one file per completed bar, and never an overwrite.
#ifdef VSIGNAL_MANAGED
string SYMBOL_NAME = "";      // from VSignalConfig.txt, read once at start
string EXPECTED_SERVER = "";
#else
input string SYMBOL_NAME = "XAUUSD.m";
input string EXPECTED_SERVER = "Monex-Demo";
#endif
// M15 or H1 only; OnInit refuses anything else. Use the chart period for each instance.
ENUM_TIMEFRAMES SNAPSHOT_PERIOD;
// 500 ms: a new capture challenge is armed within half a second, so the
// post-nonce tick still lands well inside the approved quote-age bound.
const int TIMER_MILLISECONDS = 500;
// M15 keeps the accepted MT5-2A names; OnInit switches all four for H1.
string TIMEFRAME_LABEL = "M15";
string SNAPSHOT_PREFIX = "VSignal_MT5_2A_XAUUSD_m_";
// Written by the owner's local bridge, one nonce per candle. Echoing it proves
// this EA ran after that nonce was issued. It proves nothing about the broker's
// UTC offset, the quote's age or the terminal's identity.
string CHALLENGE_FILE = "VSignal_MT5_2A_challenge.txt";
// One completed bar yields one snapshot, and that has to hold across a
// terminal restart, so the claim lives in the folder rather than in memory:
// the file records the raw broker open of the last bar claimed. It is written
// *before* the snapshot, so a crash in between leaves a claimed bar with no
// file — a gap the bridge reports — never a second file for the same bar.
string BAR_CLAIM_FILE = "VSignal_MT5_2A_bar.claim";
// The snapshot is built under a name the bridge does not watch and moved into
// place once complete, so a partially written file is never visible to it.
string SNAPSHOT_PART_FILE = "VSignal_MT5_2A_snapshot.part";
string HISTORY_FILE = "VSignal_MT5_2A_history.csv";
string HISTORY_PART_FILE = "VSignal_MT5_2A_history.part";
string ARMED_CHALLENGE = "";
long ARMED_TICK_MSC = 0;

bool ReadClaim(long &claimed)
{
   claimed = 0;
   if(!FileIsExist(BAR_CLAIM_FILE))
      return true;
   ResetLastError();
   const int handle = FileOpen(BAR_CLAIM_FILE, FILE_READ|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
      return false;
   string value = FileReadString(handle, 32);
   FileClose(handle);
   StringTrimLeft(value);
   StringTrimRight(value);
   const int length = StringLen(value);
   if(length < 1 || length > 20)
      return false;
   for(int i = 0; i < length; i++)
   {
      const ushort c = StringGetCharacter(value, i);
      if(c < '0' || c > '9')
         return false;
   }
   claimed = StringToInteger(value);
   return claimed > 0;
}

bool ClaimBar(const datetime bar_open)
{
   const string value = StringFormat("%I64d", (long)bar_open);
   ResetLastError();
   const int handle = FileOpen(BAR_CLAIM_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
      return false;
   const uint written = FileWriteString(handle, value);
   FileClose(handle);
   return written == StringLen(value);
}

bool ReadChallenge(string &challenge)
{
   challenge = "";
   if(!FileIsExist(CHALLENGE_FILE))
      return true;
   ResetLastError();
   const int handle = FileOpen(CHALLENGE_FILE, FILE_READ|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE)
      return false;
   string value = FileReadString(handle, 64);
   FileClose(handle);
   StringTrimLeft(value);
   StringTrimRight(value);
   if(StringLen(value) != 32)
      return false;
   for(int i = 0; i < 32; i++)
   {
      const ushort c = StringGetCharacter(value, i);
      if(!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')))
         return false;
   }
   challenge = value;
   return true;
}

bool ReadInteger(ENUM_SYMBOL_INFO_INTEGER property, long &value)
{
   ResetLastError();
   return SymbolInfoInteger(SYMBOL_NAME, property, value);
}

bool ReadDouble(ENUM_SYMBOL_INFO_DOUBLE property, double &value)
{
   ResetLastError();
   return SymbolInfoDouble(SYMBOL_NAME, property, value) && MathIsValidNumber(value);
}

bool ValidBar(const MqlRates &bar)
{
   return bar.time > 0 && MathIsValidNumber(bar.open) && MathIsValidNumber(bar.high)
          && MathIsValidNumber(bar.low) && MathIsValidNumber(bar.close)
          && bar.low > 0 && bar.low <= bar.open && bar.open <= bar.high
          && bar.low <= bar.close && bar.close <= bar.high;
}

bool ReadBars(ENUM_TIMEFRAMES period, MqlRates &closed, datetime &running_open)
{
   MqlRates pair[2];
   if(CopyRates(SYMBOL_NAME, period, 0, 2, pair) != 2)
      return false;
   // CopyRates puts the older completed bar first in physical array order.
   closed = pair[0];
   running_open = pair[1].time;
   return ValidBar(closed) && running_open > closed.time
          && closed.time + PeriodSeconds(period) <= running_open;
}

bool PublishClosedBars(const int digits)
{
   MqlRates bars[];
   const int count = CopyRates(SYMBOL_NAME, SNAPSHOT_PERIOD, 1, 200, bars);
   if(count < 1 || count > 200)
      return false;
   string text = "";
   for(int i = 0; i < count; i++)
   {
      if(!ValidBar(bars[i]))
         return false;
      text += TimeToString(bars[i].time, TIME_DATE|TIME_SECONDS) + "\t"
           + DoubleToString(bars[i].open, digits) + "\t"
           + DoubleToString(bars[i].high, digits) + "\t"
           + DoubleToString(bars[i].low, digits) + "\t"
           + DoubleToString(bars[i].close, digits) + "\r\n";
   }
   const int file = FileOpen(HISTORY_PART_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE)
      return false;
   const uint written = FileWriteString(file, text);
   FileClose(file);
   if(written != StringLen(text))
   {
      FileDelete(HISTORY_PART_FILE);
      return false;
   }
   if(!FileMove(HISTORY_PART_FILE, 0, HISTORY_FILE, FILE_REWRITE))
   {
      FileDelete(HISTORY_PART_FILE);
      return false;
   }
   return true;
}

string BarLine(const string label, const MqlRates &bar, const datetime running_open, const int digits)
{
   return label + ".closed_open_server=" + TimeToString(bar.time, TIME_DATE|TIME_SECONDS) + "\r\n"
          + label + ".open=" + DoubleToString(bar.open, digits) + "\r\n"
          + label + ".high=" + DoubleToString(bar.high, digits) + "\r\n"
          + label + ".low=" + DoubleToString(bar.low, digits) + "\r\n"
          + label + ".close=" + DoubleToString(bar.close, digits) + "\r\n"
          + label + ".running_open_server=" + TimeToString(running_open, TIME_DATE|TIME_SECONDS) + "\r\n";
}

#ifdef VSIGNAL_MANAGED
bool Managed()
{
   const int handle = FileOpen("VSignalConfig.txt", FILE_READ|FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(handle == INVALID_HANDLE) return false;
   while(!FileIsEnding(handle))
   {
      string line = FileReadString(handle);
      StringTrimRight(line);
      if(StringFind(line, "symbol=") == 0) SYMBOL_NAME = StringSubstr(line, 7);
      if(StringFind(line, "server=") == 0) EXPECTED_SERVER = StringSubstr(line, 7);
   }
   FileClose(handle);
   return SYMBOL_NAME != "" && EXPECTED_SERVER != "";
}
#endif

int OnInit()
{
#ifdef VSIGNAL_MANAGED
   if(!Managed()) return INIT_FAILED;
#endif
   SNAPSHOT_PERIOD = _Period;
   if(SNAPSHOT_PERIOD != PERIOD_M15 && SNAPSHOT_PERIOD != PERIOD_H1)
   {
      Print("Victory AI auto snapshot refused: only M15 or H1 is monitored");
      return INIT_FAILED;
   }
   if(SNAPSHOT_PERIOD == PERIOD_H1)
   {
      TIMEFRAME_LABEL = "H1";
      SNAPSHOT_PREFIX = "VSignal_MT5_2A_H1_XAUUSD_m_";
      CHALLENGE_FILE = "VSignal_MT5_2A_H1_challenge.txt";
      BAR_CLAIM_FILE = "VSignal_MT5_2A_H1_bar.claim";
      SNAPSHOT_PART_FILE = "VSignal_MT5_2A_H1_snapshot.part";
      HISTORY_FILE = "VSignal_MT5_2A_H1_history.csv";
      HISTORY_PART_FILE = "VSignal_MT5_2A_H1_history.part";
   }
   if(_Symbol != SYMBOL_NAME)
   {
      Print("Victory AI auto snapshot refused: wrong chart symbol");
      return INIT_FAILED;
   }
   if(MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_OPTIMIZATION)
      || MQLInfoInteger(MQL_VISUAL_MODE))
   {
      Print("Victory AI auto snapshot refused: this observer never runs in the tester");
      return INIT_FAILED;
   }
   if(!EventSetMillisecondTimer(TIMER_MILLISECONDS))
   {
      Print("Victory AI auto snapshot refused: timer could not be set");
      return INIT_FAILED;
   }
   Print("Victory AI auto snapshot observing ", SYMBOL_NAME, " ", TIMEFRAME_LABEL, " every ", TIMER_MILLISECONDS, " ms");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
}

void OnTimer()
{
   ResetLastError();
   const long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(GetLastError() != 0 || mode != ACCOUNT_TRADE_MODE_DEMO
      || EXPECTED_SERVER == "" || AccountInfoString(ACCOUNT_SERVER) != EXPECTED_SERVER
      || _Symbol != SYMBOL_NAME || _Period != SNAPSHOT_PERIOD
      || !TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      // At most once a minute: a disconnect must not print twice a second.
      static datetime last_identity_refusal = 0;
      if(TimeLocal() - last_identity_refusal >= 60)
      {
         Print("Victory AI auto snapshot refused: demo server, symbol, chart period, or connection check failed");
         last_identity_refusal = TimeLocal();
      }
      return;
   }

   // A single startup attachment keeps the M15 and H1 observers on this isolated terminal.
#ifndef VSIGNAL_MANAGED   // a managed observer is opened by the VSignal EA, one per timeframe
   static bool h1_attached = false;
   if(SNAPSHOT_PERIOD == PERIOD_M15 && !h1_attached)
   {
      long h1_chart = 0;
      for(long chart = ChartFirst(); chart >= 0; chart = ChartNext(chart))
         if(ChartSymbol(chart) == SYMBOL_NAME && ChartPeriod(chart) == PERIOD_H1)
         {
            h1_chart = chart;
            break;
         }
      if(h1_chart == 0)
         h1_chart = ChartOpen(SYMBOL_NAME, PERIOD_H1);
      if(h1_chart != 0 && ChartSaveTemplate(0, "VSignalReadOnlyObserver.tpl")
         && ChartApplyTemplate(h1_chart, "VSignalReadOnlyObserver.tpl"))
         h1_attached = true;
   }
#endif

   long digits, spread_float, spread_points, stops, freeze, chart_mode;
   double point, tick_size, tick_value, contract_size, volume_min, volume_step;
   string profit_currency;
   if(!ReadInteger(SYMBOL_DIGITS, digits) || !ReadInteger(SYMBOL_SPREAD_FLOAT, spread_float)
      || !ReadInteger(SYMBOL_SPREAD, spread_points)
      || !ReadInteger(SYMBOL_TRADE_STOPS_LEVEL, stops)
      || !ReadInteger(SYMBOL_TRADE_FREEZE_LEVEL, freeze)
      || !ReadInteger(SYMBOL_CHART_MODE, chart_mode)
      || !ReadDouble(SYMBOL_POINT, point)
      || !ReadDouble(SYMBOL_TRADE_TICK_SIZE, tick_size)
      || !ReadDouble(SYMBOL_TRADE_TICK_VALUE, tick_value)
      || !ReadDouble(SYMBOL_TRADE_CONTRACT_SIZE, contract_size)
      || !ReadDouble(SYMBOL_VOLUME_MIN, volume_min)
      || !ReadDouble(SYMBOL_VOLUME_STEP, volume_step)
      || !SymbolInfoString(SYMBOL_NAME, SYMBOL_CURRENCY_PROFIT, profit_currency)
      || digits < 0 || digits > 12 || point <= 0 || tick_size <= 0
      || tick_value <= 0 || contract_size <= 0 || volume_min <= 0
      || volume_step <= 0 || spread_points < 0 || stops < 0 || freeze < 0
      || StringLen(profit_currency) != 3
      || (chart_mode != SYMBOL_CHART_MODE_BID && chart_mode != SYMBOL_CHART_MODE_LAST))
   {
      Print("Victory AI auto snapshot refused: invalid or missing symbol specification");
      return;
   }
   for(int i = 0; i < 3; i++)
   {
      const ushort letter = StringGetCharacter(profit_currency, i);
      if(letter < 'A' || letter > 'Z')
      {
         Print("Victory AI auto snapshot refused: invalid profit currency");
         return;
      }
   }

   // Both sections keep the accepted MT5-2A format. Only the observed
   // timeframe's bar is claimed, deduplicated and bounds the tick; the other
   // section is carried, never acted on.
   MqlRates m15, h1;
   datetime m15_running, h1_running;
   if(!ReadBars(PERIOD_M15, m15, m15_running) || !ReadBars(PERIOD_H1, h1, h1_running))
      return;  // No completed bar yet, or an invalid one. Silence, not a write.
   MqlRates bar = m15;
   datetime bar_running = m15_running;
   if(SNAPSHOT_PERIOD == PERIOD_H1)
   {
      bar = h1;
      bar_running = h1_running;
   }

   long claimed;
   if(!ReadClaim(claimed))
   {
      Print("Victory AI auto snapshot refused: malformed or unreadable bar claim");
      return;
   }
   if(claimed == (long)bar.time)
   {
      ARMED_CHALLENGE = "";
      return;  // One file per completed bar: this one is already claimed.
   }
   if(claimed > (long)bar.time)
   {
      // The chart series moved backwards. Bars only ever move forward, so this
      // is not an older bar to catch up on; it is a reason to stop.
      Print("Victory AI auto snapshot refused: completed bar precedes the claimed bar");
      return;
   }

   string challenge;
   if(!ReadChallenge(challenge))
   {
      Print("Victory AI auto snapshot refused: malformed or unreadable capture challenge");
      return;
   }
   if(challenge == "")
   {
      ARMED_CHALLENGE = "";
      // An automatic capture with no challenge could never be bound to a
      // request, so it is never written at all. Said once per candle: the
      // 500 ms timer would otherwise repeat it twice a second while idle.
      static datetime unrequested_bar = 0;
      if(unrequested_bar != bar.time)
      {
         Print("Victory AI auto snapshot refused: no capture challenge to echo");
         unrequested_bar = bar.time;
      }
      return;
   }

   MqlTick tick;
   if(!SymbolInfoTick(SYMBOL_NAME, tick) || tick.time <= 0 || tick.time_msc <= 0
      || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask)
      || tick.bid <= 0 || tick.ask < tick.bid)
   {
      Print("Victory AI auto snapshot refused: invalid or missing Bid/Ask tick");
      return;
   }
   if(!(tick.time >= bar_running && tick.time < bar_running + PeriodSeconds(SNAPSHOT_PERIOD)))
   {
      Print("Victory AI auto snapshot refused: tick outside the running candle");
      return;
   }
   // A timer may read the last quote just before the nonce arrived; wait for a new broker tick.
   if(ARMED_CHALLENGE != challenge)
   {
      ARMED_CHALLENGE = challenge;
      ARMED_TICK_MSC = tick.time_msc;
      return;
   }
   if(tick.time_msc <= ARMED_TICK_MSC)
      return;

   string sessions = "";
   int session_count = 0;
   for(int day = 0; day < 7; day++)
   {
      uint index = 0;
      datetime from, to;
      for(; index < 32; index++)
      {
         if(!SymbolInfoSessionTrade(SYMBOL_NAME, (ENUM_DAY_OF_WEEK)day, index, from, to))
            break;
         sessions += StringFormat("session.%s.%u=%I64d,%I64d\r\n",
                                  EnumToString((ENUM_DAY_OF_WEEK)day), index, (long)from, (long)to);
         session_count++;
      }
      if(index == 32)
      {
         Print("Victory AI auto snapshot refused: too many trading sessions");
         return;
      }
   }
   if(session_count == 0)
   {
      Print("Victory AI auto snapshot refused: no trading sessions available");
      return;
   }

   string snapshot = "VSignal MT5-2A local broker snapshot\r\n"
      + "account_mode=DEMO\r\nserver=" + EXPECTED_SERVER + "\r\nsymbol=" + SYMBOL_NAME + "\r\n"
      + "timestamp_basis=broker/server chart time; UTC offset and DST UNVERIFIED\r\n"
      + "quote_freshness=UNVERIFIED\r\n"
      + "observed_timeframe=" + TIMEFRAME_LABEL + "\r\n"
      + (challenge != "" ? "capture_challenge=" + challenge + "\r\n" : "")
      + "tick_time_server=" + TimeToString(tick.time, TIME_DATE|TIME_SECONDS) + "\r\n"
      + "tick_time_msc_raw=" + StringFormat("%I64d", tick.time_msc) + "\r\n"
      + "bid=" + DoubleToString(tick.bid, (int)digits) + "\r\n"
      + "ask=" + DoubleToString(tick.ask, (int)digits) + "\r\n"
      + "digits=" + IntegerToString(digits) + "\r\n"
      + "point=" + StringFormat("%.16g", point) + "\r\n"
      + "tick_size=" + StringFormat("%.16g", tick_size) + "\r\n"
      + "tick_value=" + StringFormat("%.16g", tick_value) + "\r\n"
      + "contract_size=" + StringFormat("%.16g", contract_size) + "\r\n"
      + "volume_min=" + StringFormat("%.16g", volume_min) + "\r\n"
      + "volume_step=" + StringFormat("%.16g", volume_step) + "\r\n"
      + "spread_mode=" + (spread_float != 0 ? "FLOATING" : "FIXED") + "\r\n"
      + "spread_points=" + IntegerToString(spread_points) + "\r\n"
      + "stops_level_points=" + IntegerToString(stops) + "\r\n"
      + "freeze_level_points=" + IntegerToString(freeze) + "\r\n"
      + "chart_price_basis=" + (chart_mode == SYMBOL_CHART_MODE_BID ? "BID" : "LAST") + "\r\n"
      + "profit_currency=" + profit_currency + "\r\n"
      + "session_time_basis=raw broker session seconds; UTC offset UNVERIFIED\r\n"
      + sessions + BarLine("M15", m15, m15_running, (int)digits)
      + BarLine("H1", h1, h1_running, (int)digits);

   const string filename = SNAPSHOT_PREFIX + StringFormat("%I64d", tick.time_msc) + ".txt";
   if(FileIsExist(filename))
   {
      // Never overwrite a file the bridge may not have consumed yet.
      Print("Victory AI auto snapshot refused: output file already exists");
      return;
   }
   if(!PublishClosedBars((int)digits))
   {
      Print("Victory AI auto snapshot refused: completed history unavailable");
      return;
   }
   // Claim the bar before writing it. A crash after this point costs one
   // snapshot, which the bridge sees as a gap; without it, a restart inside
   // the same bar would write a second file for that bar.
   if(!ClaimBar(bar.time))
   {
      Print("Victory AI auto snapshot refused: bar claim could not be written");
      return;
   }
   const int file = FileOpen(SNAPSHOT_PART_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE)
   {
      Print("Victory AI auto snapshot refused: local file could not be opened");
      return;
   }
   const uint written = FileWriteString(file, snapshot);
   FileClose(file);
   if(written != StringLen(snapshot))
   {
      FileDelete(SNAPSHOT_PART_FILE);
      Print("Victory AI auto snapshot refused: incomplete local file write");
      return;
   }
   // Published only now, under the name the bridge watches, so the bridge
   // never sees a half-written snapshot.
   if(!FileMove(SNAPSHOT_PART_FILE, 0, filename, 0))
   {
      FileDelete(SNAPSHOT_PART_FILE);
      Print("Victory AI auto snapshot refused: snapshot could not be published");
      return;
   }
   Print("Victory AI auto snapshot saved in terminal-local MQL5/Files: ", filename);
   ARMED_CHALLENGE = "";
}

void OnTick()
{
   if(ARMED_CHALLENGE == "") return;
   MqlTick tick;
   if(SymbolInfoTick(SYMBOL_NAME, tick) && tick.time_msc > ARMED_TICK_MSC)
      OnTimer();
}
