#property strict

// One-shot broker observation. Run manually on a separate XAUUSD.m chart.
const string SYMBOL_NAME = "XAUUSD.m";
// Optional single-use nonce written by the owner's local bridge. Echoing it
// proves this script ran after the nonce was issued. It proves nothing about
// the broker's UTC offset, the quote's age or the terminal's identity.
const string CHALLENGE_FILE = "VSignal_MT5_2A_challenge.txt";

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

string BarLine(const string label, const MqlRates &bar, const datetime running_open, const int digits)
{
   return label + ".closed_open_server=" + TimeToString(bar.time, TIME_DATE|TIME_SECONDS) + "\r\n"
          + label + ".open=" + DoubleToString(bar.open, digits) + "\r\n"
          + label + ".high=" + DoubleToString(bar.high, digits) + "\r\n"
          + label + ".low=" + DoubleToString(bar.low, digits) + "\r\n"
          + label + ".close=" + DoubleToString(bar.close, digits) + "\r\n"
          + label + ".running_open_server=" + TimeToString(running_open, TIME_DATE|TIME_SECONDS) + "\r\n";
}

void OnStart()
{
   ResetLastError();
   const long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(GetLastError() != 0 || mode != ACCOUNT_TRADE_MODE_DEMO
      || AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"
      || _Symbol != SYMBOL_NAME || !TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("VSignal snapshot refused: demo server, symbol, or connection check failed");
      return;
   }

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
      Print("VSignal snapshot refused: invalid or missing symbol specification");
      return;
   }
   for(int i = 0; i < 3; i++)
   {
      const ushort letter = StringGetCharacter(profit_currency, i);
      if(letter < 'A' || letter > 'Z')
      {
         Print("VSignal snapshot refused: invalid profit currency");
         return;
      }
   }

   string challenge;
   if(!ReadChallenge(challenge))
   {
      Print("VSignal snapshot refused: malformed or unreadable capture challenge");
      return;
   }

   MqlTick tick;
   if(!SymbolInfoTick(SYMBOL_NAME, tick) || tick.time <= 0 || tick.time_msc <= 0
      || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask)
      || tick.bid <= 0 || tick.ask < tick.bid)
   {
      Print("VSignal snapshot refused: invalid or missing Bid/Ask tick");
      return;
   }

   MqlRates m15, h1;
   datetime m15_running, h1_running;
   if(!ReadBars(PERIOD_M15, m15, m15_running) || !ReadBars(PERIOD_H1, h1, h1_running))
   {
      Print("VSignal snapshot refused: invalid or missing completed bars");
      return;
   }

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
         Print("VSignal snapshot refused: too many trading sessions");
         return;
      }
   }
   if(session_count == 0)
   {
      Print("VSignal snapshot refused: no trading sessions available");
      return;
   }

   string snapshot = "VSignal MT5-2A local broker snapshot\r\n"
      + "account_mode=DEMO\r\nserver=Monex-Demo\r\nsymbol=XAUUSD.m\r\n"
      + "timestamp_basis=broker/server chart time; UTC offset and DST UNVERIFIED\r\n"
      + "quote_freshness=UNVERIFIED\r\n"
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

   const string filename = "VSignal_MT5_2A_XAUUSD_m_" + StringFormat("%I64d", tick.time_msc) + ".txt";
   if(FileIsExist(filename))
   {
      Print("VSignal snapshot refused: output file already exists");
      return;
   }
   const int file = FileOpen(filename, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE)
   {
      Print("VSignal snapshot refused: local file could not be opened");
      return;
   }
   const uint written = FileWriteString(file, snapshot);
   FileClose(file);
   if(written != StringLen(snapshot))
   {
      FileDelete(filename);
      Print("VSignal snapshot refused: incomplete local file write");
      return;
   }
   Print("VSignal snapshot saved in terminal-local MQL5/Files: ", filename);
}
