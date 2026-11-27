// Owner-local, one-shot sender source. NEVER install/run without separate approval.
// Compile-time live gate prevents an accidental SendNotification from this branch.
// VSIGNAL_LIVE_SEND is intentionally undefined in this source.

void OnStart()
{
#ifndef VSIGNAL_LIVE_SEND
   Print("Victory AI Gold sender disabled: live authorization and handset pairing required");
   return;
#else
   if(AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo" ||
      AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO)
      return;
   int file = FileOpen("VSignalGoldAlert.txt", FILE_READ | FILE_TXT | FILE_ANSI);
   if(file == INVALID_HANDLE) return;
   string message = FileReadString(file);
   FileClose(file);
   if(StringLen(message) > 200 ||
      ((StringFind(message, "VSignal decision support BUY XAU/USD M15 TWELVE_DATA ") != 0 && StringFind(message, "Victory AI decision support BUY XAU/USD M15 TWELVE_DATA ") != 0) &&
       (StringFind(message, "VSignal decision support SELL XAU/USD M15 TWELVE_DATA ") != 0 && StringFind(message, "Victory AI decision support SELL XAU/USD M15 TWELVE_DATA ") != 0))) return;
   // At-most-once: consume before send; failed delivery requires a new owner review.
   if(!FileDelete("VSignalGoldAlert.txt")) return;
   bool accepted = SendNotification(message);
   Print(accepted ? "MT5 accepted send request; handset receipt unverified" :
                    "MT5 send request failed; handset receipt unverified");
#endif
}
