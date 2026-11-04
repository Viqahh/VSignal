#!/bin/sh
set -eu

source_file=mt5/VSigMonexSnapshot.mq5

require() {
  grep -Fq "$1" "$source_file" || { echo "Missing MT5 guard: $1" >&2; exit 1; }
}

require 'ACCOUNT_TRADE_MODE_DEMO'
require 'AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"'
require '_Symbol != SYMBOL_NAME'
require 'TERMINAL_CONNECTED'
require 'CopyRates(SYMBOL_NAME, period, 0, 2, pair) != 2'
require 'closed = pair[0]'
require 'running_open = pair[1].time'
require 'ValidBar(closed) && running_open > closed.time'
require 'closed.time + PeriodSeconds(period) <= running_open'
require 'MathIsValidNumber(bar.close)'
require 'tick.time_msc <= 0'
require 'tick.ask < tick.bid'
require 'session_count == 0'
require '!ReadBars(PERIOD_M15'
require '!ReadBars(PERIOD_H1'
require 'FileOpen(filename, FILE_WRITE|FILE_TXT|FILE_ANSI'
require 'FileOpen(CHALLENGE_FILE, FILE_READ|FILE_TXT|FILE_ANSI'
require '!ReadChallenge(challenge)'
require 'StringLen(value) != 32'
require 'quote_freshness=UNVERIFIED'
require 'UTC offset and DST UNVERIFIED'

[ "$(grep -Fc 'CopyRates(' "$source_file")" -eq 1 ]
! grep -Eq 'FileOpen\(CHALLENGE_FILE, *FILE_(WRITE|BIN)|FileDelete\(CHALLENGE_FILE' "$source_file"
[ "$(grep -Fc 'FileOpen(CHALLENGE_FILE' "$source_file")" -eq 1 ]
! grep -Eq 'pair\[1\]\.(open|high|low|close)' "$source_file"
! grep -Eq 'OrderSend|CTrade|WebRequest|Socket[A-Za-z]*|#import|FILE_COMMON|ACCOUNT_LOGIN|ACCOUNT_BALANCE|ACCOUNT_NAME|ACCOUNT_COMPANY|AccountInfoDouble|History[A-Za-z]*|Position[A-Za-z]*' "$source_file"

file_line=$(grep -nF 'FileOpen(filename' "$source_file" | cut -d: -f1)
for guard in 'ACCOUNT_TRADE_MODE_DEMO' 'SymbolInfoTick(SYMBOL_NAME, tick)' '!ReadBars(PERIOD_M15' '!ReadBars(PERIOD_H1' 'session_count == 0' '!ReadChallenge(challenge)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$file_line" ]
done

echo 'MT5 static checks passed'
