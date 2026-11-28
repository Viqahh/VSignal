// What the owner sees on the charts. Draws only: no order, notification, file write or decision.
// It runs in the hub, after the book is published, so neither capture nor order can wait for it.
// Signals (arrows) come from VSignalSignals.txt, which the host writes only for a recorded
// BROKER_VERIFIED BUY or SELL. Trades (gold) come only from the broker's own deals and positions.

const string MARK = "VSG_";
string MARKS_KEY = "";

bool MarkChart(const long chart)
{
   return chart == ChartID() || (ChartGetString(chart, CHART_EXPERT_NAME) == "VSignalCandles"
                                 && ChartSymbol(chart) == SYMBOL_NAME);
}

void ClearMarks()
{
   for(long chart = ChartFirst(); chart >= 0; chart = ChartNext(chart))
      if(MarkChart(chart)) ObjectsDeleteAll(chart, MARK);
   MARKS_KEY = "";
}

void Style(const long chart, const string name, const color paint, const string tip)
{
   ObjectSetInteger(chart, name, OBJPROP_COLOR, paint);
   ObjectSetInteger(chart, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(chart, name, OBJPROP_HIDDEN, true);
   ObjectSetString(chart, name, OBJPROP_TOOLTIP, tip);
}

void Arrow(const long chart, const string id, const datetime at, const double price, const int code,
           const color paint, const bool below, const string label, const string tip)
{
   string name = MARK+id, text = name+"_t";
   if(!ObjectCreate(chart, name, OBJ_ARROW, 0, at, price)) return;
   ObjectSetInteger(chart, name, OBJPROP_ARROWCODE, code);
   ObjectSetInteger(chart, name, OBJPROP_ANCHOR, below ? ANCHOR_TOP : ANCHOR_BOTTOM);
   Style(chart, name, paint, tip);
   if(!ObjectCreate(chart, text, OBJ_TEXT, 0, at, price)) return;
   ObjectSetString(chart, text, OBJPROP_TEXT, "   "+label);
   ObjectSetInteger(chart, text, OBJPROP_FONTSIZE, 7);
   ObjectSetInteger(chart, text, OBJPROP_ANCHOR, below ? ANCHOR_LEFT_UPPER : ANCHOR_LEFT_LOWER);
   Style(chart, text, paint, tip);
}

void Level(const long chart, const string id, const double price, const color paint, const string tip)
{
   string name = MARK+id;
   if(price <= 0 || !ObjectCreate(chart, name, OBJ_HLINE, 0, 0, price)) return;
   ObjectSetInteger(chart, name, OBJPROP_STYLE, STYLE_DASH);
   ObjectSetString(chart, name, OBJPROP_TEXT, tip);
   Style(chart, name, paint, tip);
}

void DrawSignals(const long chart, const string &rows[])
{
   for(int i=1; i<ArraySize(rows); i++)
   {
      string part[];
      if(StringSplit(rows[i], '|', part) != 4) continue;
      StringTrimRight(part[3]);
      long opened = StringToInteger(part[0]);
      double price = StringToDouble(part[3]);
      bool buy = part[2] == "BUY";
      if(opened <= 0 || price <= 0 || (!buy && part[2] != "SELL")
         || (part[1] != "M15" && part[1] != "H1")) continue;
      Arrow(chart, "S"+part[1]+part[0], (datetime)(opened+BrokerUtcOffsetSeconds), price,
            buy ? 233 : 234, buy ? clrLime : clrRed, buy, part[1],
            "Victory AI · SIGNAL "+part[1]+" "+part[2]+" (not an order)");
   }
}

void DrawTrades(const long chart, const int digits)
{
   for(int i=0; i<HistoryDealsTotal(); i++)
   {
      ulong deal = HistoryDealGetTicket(i);
      if(deal == 0 || HistoryDealGetString(deal, DEAL_SYMBOL) != SYMBOL_NAME) continue;
      long position = HistoryDealGetInteger(deal, DEAL_POSITION_ID);
      if(EntryComment((ulong)position) == "") continue;   // not this application's trade
      long kind = HistoryDealGetInteger(deal, DEAL_ENTRY);
      bool entry = kind == DEAL_ENTRY_IN;
      if(!entry && kind != DEAL_ENTRY_OUT) continue;
      bool buy = HistoryDealGetInteger(deal, DEAL_TYPE) == DEAL_TYPE_BUY;
      long reason = HistoryDealGetInteger(deal, DEAL_REASON);
      double price = HistoryDealGetDouble(deal, DEAL_PRICE);
      string what = entry ? (buy ? "ENTRY BUY " : "ENTRY SELL ")
                            +DoubleToString(HistoryDealGetDouble(deal, DEAL_VOLUME), 2)
         : "EXIT "+(reason == DEAL_REASON_TP ? "TP" : reason == DEAL_REASON_SL ? "SL" : "");
      Arrow(chart, "T"+IntegerToString((long)deal), (datetime)HistoryDealGetInteger(deal, DEAL_TIME), price,
            entry ? 108 : 251, clrGold, buy, what,
            "Victory AI · ORDER TERKONFIRMASI BROKER: "+what+" @ "+DoubleToString(price, digits)+" #"+IntegerToString(position));
   }
   for(int i=0; i<PositionsTotal(); i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || PositionGetString(POSITION_SYMBOL) != SYMBOL_NAME
         || PositionGetInteger(POSITION_MAGIC) != VSIGNAL_MAGIC) continue;
      string id = IntegerToString((long)ticket);
      Level(chart, "E"+id, PositionGetDouble(POSITION_PRICE_OPEN), clrGold, "Victory AI ENTRY #"+id);
      Level(chart, "P"+id, PositionGetDouble(POSITION_TP), clrLime, "Victory AI TP #"+id);
      Level(chart, "L"+id, PositionGetDouble(POSITION_SL), clrRed, "Victory AI SL #"+id);
   }
}

void DrawMarks()
{
   string signals = ReadText("VSignalSignals.txt");
   if(Field(signals, "account_binding") != AccountBinding) signals = "";
   if(!HistorySelect(TimeCurrent()-7*86400, TimeCurrent()+60) || HistoryDealsTotal() > 500) return;
   long charts[];
   string key = signals+"|"+IntegerToString(HistoryDealsTotal());
   for(long chart = ChartFirst(); chart >= 0; chart = ChartNext(chart))
      if(MarkChart(chart))
      {
         int n = ArraySize(charts);
         ArrayResize(charts, n+1);
         charts[n] = chart;
         key += "|"+IntegerToString(chart);
      }
   for(int i=0; i<PositionsTotal(); i++)
      if(PositionGetTicket(i) > 0)
         key += "|"+IntegerToString(PositionGetInteger(POSITION_TICKET))
                +":"+DoubleToString(PositionGetDouble(POSITION_SL), 5)
                +":"+DoubleToString(PositionGetDouble(POSITION_TP), 5);
   if(key == MARKS_KEY) return;   // nothing new: nothing is touched
   MARKS_KEY = key;
   string rows[];
   StringSplit(signals, '\n', rows);
   int digits = (int)SymbolInfoInteger(SYMBOL_NAME, SYMBOL_DIGITS);
   for(int i=0; i<ArraySize(charts); i++)
   {
      ObjectsDeleteAll(charts[i], MARK);
      DrawSignals(charts[i], rows);
      DrawTrades(charts[i], digits);
      ChartRedraw(charts[i]);
   }
}
