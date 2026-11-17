#property strict

// MT5 Monex-Demo account read-only observation. One-shot Script, run manually
// on a separate XAUUSD.m chart. It never sends, modifies or closes an order and
// never opens a socket: no trading call, no trade class, no HTTP request and
// no DLL import appears below, and the static gate refuses any of them.
//
// It writes the account's own financial state, which the MT5-2A market-data
// snapshot deliberately excludes. The raw login is never written: only a masked
// form keeping the last MASK_KEEP digits. No password, token or investor
// password is read by any MT5 API used here.
//
// Positions are reported as aggregates only - counts and summed volume. No
// ticket, magic number, open price, stop, target or per-order profit is read,
// so another EA's individual orders are not copied into this file.
const string SYMBOL_NAME = "XAUUSD.m";
const int MASK_KEEP = 3;

string MaskedLogin()
{
   const string digits = IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
   const int length = StringLen(digits);
   if(length <= MASK_KEEP)
      return "";
   string masked = "";
   for(int i = 0; i < length - MASK_KEEP; i++)
      masked += "*";
   return masked + StringSubstr(digits, length - MASK_KEEP);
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

bool ReadAccountDouble(ENUM_ACCOUNT_INFO_DOUBLE property, double &value)
{
   ResetLastError();
   value = AccountInfoDouble(property);
   return GetLastError() == 0 && MathIsValidNumber(value);
}

void OnStart()
{
   // Startup scripts can run before the terminal completes broker authorization.
   for(int attempt = 0; attempt < 60 && !TerminalInfoInteger(TERMINAL_CONNECTED); attempt++)
      Sleep(1000);
   ResetLastError();
   const long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(GetLastError() != 0 || mode != ACCOUNT_TRADE_MODE_DEMO
      || AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"
      || _Symbol != SYMBOL_NAME || !TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("VSignal account snapshot refused: demo server, symbol, or connection check failed");
      return;
   }

   const string masked_login = MaskedLogin();
   const string account_currency = AccountInfoString(ACCOUNT_CURRENCY);
   const long leverage = AccountInfoInteger(ACCOUNT_LEVERAGE);
   if(masked_login == "" || StringLen(account_currency) != 3 || leverage <= 0)
   {
      Print("VSignal account snapshot refused: invalid account identity");
      return;
   }
   for(int i = 0; i < 3; i++)
   {
      const ushort letter = StringGetCharacter(account_currency, i);
      if(letter < 'A' || letter > 'Z')
      {
         Print("VSignal account snapshot refused: invalid account currency");
         return;
      }
   }

   double balance, equity, free_margin, used_margin, margin_level, floating;
   if(!ReadAccountDouble(ACCOUNT_BALANCE, balance) || !ReadAccountDouble(ACCOUNT_EQUITY, equity)
      || !ReadAccountDouble(ACCOUNT_MARGIN_FREE, free_margin)
      || !ReadAccountDouble(ACCOUNT_MARGIN, used_margin)
      || !ReadAccountDouble(ACCOUNT_MARGIN_LEVEL, margin_level)
      || !ReadAccountDouble(ACCOUNT_PROFIT, floating)
      || balance < 0 || equity < 0 || used_margin < 0 || margin_level < 0)
   {
      Print("VSignal account snapshot refused: invalid or missing account state");
      return;
   }

   long digits, spread_float, spread_points, stops, freeze, chart_mode;
   double point, tick_size, tick_value, contract_size, volume_min, volume_step, volume_max;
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
      || !ReadDouble(SYMBOL_VOLUME_MAX, volume_max)
      || !SymbolInfoString(SYMBOL_NAME, SYMBOL_CURRENCY_PROFIT, profit_currency)
      || digits < 0 || digits > 12 || point <= 0 || tick_size <= 0
      || tick_value <= 0 || contract_size <= 0 || volume_min <= 0
      || volume_step <= 0 || volume_max < volume_min
      || spread_points < 0 || stops < 0 || freeze < 0
      || StringLen(profit_currency) != 3
      || (chart_mode != SYMBOL_CHART_MODE_BID && chart_mode != SYMBOL_CHART_MODE_LAST))
   {
      Print("VSignal account snapshot refused: invalid or missing symbol specification");
      return;
   }

   MqlTick tick;
   if(!SymbolInfoTick(SYMBOL_NAME, tick) || tick.time <= 0 || tick.time_msc <= 0
      || !MathIsValidNumber(tick.bid) || !MathIsValidNumber(tick.ask)
      || tick.bid <= 0 || tick.ask < tick.bid)
   {
      Print("VSignal account snapshot refused: invalid or missing Bid/Ask tick");
      return;
   }

   // Aggregates only: a position's volume and its side are the sole
   // per-position reads, so no individual order is copied into the file.
   const int total = PositionsTotal();
   if(total < 0 || total > 1000)
   {
      Print("VSignal account snapshot refused: implausible position count");
      return;
   }
   int symbol_count = 0;
   double long_volume = 0.0, short_volume = 0.0;
   for(int index = 0; index < total; index++)
   {
      if(PositionGetSymbol(index) != SYMBOL_NAME)
         continue;
      const double volume = PositionGetDouble(POSITION_VOLUME);
      const long type = PositionGetInteger(POSITION_TYPE);
      if(!MathIsValidNumber(volume) || volume <= 0
         || (type != POSITION_TYPE_BUY && type != POSITION_TYPE_SELL))
      {
         Print("VSignal account snapshot refused: invalid open position");
         return;
      }
      symbol_count++;
      if(type == POSITION_TYPE_BUY)
         long_volume += volume;
      else
         short_volume += volume;
   }

   string snapshot = "VSignal MT5 account read-only snapshot\r\n"
      + "account_mode=DEMO\r\nserver=Monex-Demo\r\nsymbol=XAUUSD.m\r\n"
      + "credentials=NONE\r\n"
      + "trading_capability=NONE; read-only observation\r\n"
      + "timestamp_basis=broker/server chart time; UTC offset and DST UNVERIFIED\r\n"
      + "quote_freshness=UNVERIFIED\r\n"
      + "masked_login=" + masked_login + "\r\n"
      + "account_currency=" + account_currency + "\r\n"
      + "leverage=" + IntegerToString(leverage) + "\r\n"
      + "balance=" + DoubleToString(balance, 2) + "\r\n"
      + "equity=" + DoubleToString(equity, 2) + "\r\n"
      + "free_margin=" + DoubleToString(free_margin, 2) + "\r\n"
      + "used_margin=" + DoubleToString(used_margin, 2) + "\r\n"
      + "margin_level_percent=" + DoubleToString(margin_level, 2) + "\r\n"
      + "floating_profit=" + DoubleToString(floating, 2) + "\r\n"
      + "positions_total=" + IntegerToString(total) + "\r\n"
      + "positions_symbol_count=" + IntegerToString(symbol_count) + "\r\n"
      + "positions_symbol_long_volume=" + DoubleToString(long_volume, 2) + "\r\n"
      + "positions_symbol_short_volume=" + DoubleToString(short_volume, 2) + "\r\n"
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
      + "volume_max=" + StringFormat("%.16g", volume_max) + "\r\n"
      + "spread_mode=" + (spread_float != 0 ? "FLOATING" : "FIXED") + "\r\n"
      + "spread_points=" + IntegerToString(spread_points) + "\r\n"
      + "stops_level_points=" + IntegerToString(stops) + "\r\n"
      + "freeze_level_points=" + IntegerToString(freeze) + "\r\n"
      + "chart_price_basis=" + (chart_mode == SYMBOL_CHART_MODE_BID ? "BID" : "LAST") + "\r\n"
      + "profit_currency=" + profit_currency + "\r\n";

   const string filename = "VSignal_MT5_ACCT_" + StringFormat("%I64d", tick.time_msc) + ".txt";
   if(FileIsExist(filename))
   {
      Print("VSignal account snapshot refused: output file already exists");
      return;
   }
   const int file = FileOpen(filename, FILE_WRITE|FILE_TXT|FILE_ANSI, 0, CP_UTF8);
   if(file == INVALID_HANDLE)
   {
      Print("VSignal account snapshot refused: local file could not be opened");
      return;
   }
   const uint written = FileWriteString(file, snapshot);
   FileClose(file);
   if(written != StringLen(snapshot))
   {
      FileDelete(filename);
      Print("VSignal account snapshot refused: incomplete local file write");
      return;
   }
   Print("VSignal account snapshot saved in terminal-local MQL5/Files: ", filename);
}
