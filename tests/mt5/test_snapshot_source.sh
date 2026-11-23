#!/bin/sh
set -eu

source_file=mt5/VSigMonexSnapshot.mq5

require() {
  grep -Fq "$1" "$source_file" || { echo "Missing MT5 guard: $1" >&2; exit 1; }
}

# `set -e` is exempt for a command preceded by `!`, so a bare `! grep` would
# report a banned call and still pass. Every negative check goes through this.
forbid() {
  if grep -Eq "$1" "$source_file"; then
    echo "Banned MT5 construct in $source_file: $1" >&2
    exit 1
  fi
}

count() {
  [ "$(grep -Fc "$1" "$source_file")" -eq "$2" ] || {
    echo "Expected $2 occurrences of '$1' in $source_file" >&2
    exit 1
  }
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

count 'CopyRates(' 1
forbid 'FileOpen\(CHALLENGE_FILE, *FILE_(WRITE|BIN)|FileDelete\(CHALLENGE_FILE'
count 'FileOpen(CHALLENGE_FILE' 1
forbid 'pair\[1\]\.(open|high|low|close)'
forbid 'OrderSend|CTrade|WebRequest|Socket[A-Za-z]*|#import|FILE_COMMON|ACCOUNT_LOGIN|ACCOUNT_BALANCE|ACCOUNT_NAME|ACCOUNT_COMPANY|AccountInfoDouble|History[A-Za-z]*|Position[A-Za-z]*'

file_line=$(grep -nF 'FileOpen(filename' "$source_file" | cut -d: -f1)
for guard in 'ACCOUNT_TRADE_MODE_DEMO' 'SymbolInfoTick(SYMBOL_NAME, tick)' '!ReadBars(PERIOD_M15' '!ReadBars(PERIOD_H1' 'session_count == 0' '!ReadChallenge(challenge)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$file_line" ]
done

# --- MVP2-B: the automatic observer, reviewed source only ---------------------
# It is never compiled, never installed and never attached to a chart (G1, G2),
# so these checks are the only thing standing behind it.
source_file=mt5/VSigGoldAutoSnapshot.mq5

require 'ACCOUNT_TRADE_MODE_DEMO'
require 'AccountInfoString(ACCOUNT_SERVER) != EXPECTED_SERVER'
require 'input string EXPECTED_SERVER = "Monex-Demo";'
require '_Symbol != SYMBOL_NAME'
require '_Period != SNAPSHOT_PERIOD'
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
require '!ReadChallenge(challenge)'
require 'StringLen(value) != 32'
require 'quote_freshness=UNVERIFIED'
require 'UTC offset and DST UNVERIFIED'
# D2: one file per completed bar, no overwrite. 4B-1C: a 500 ms timer arms a
# new challenge well inside the approved 5 s quote-age bound.
require 'const int TIMER_MILLISECONDS = 500;'
require 'EventSetMillisecondTimer(TIMER_MILLISECONDS)'
forbid 'EventSetTimer\('
require 'EventKillTimer()'
require 'if(FileIsExist(filename))'
require 'MQLInfoInteger(MQL_TESTER)'
require 'FileOpen(CHALLENGE_FILE, FILE_READ|FILE_TXT|FILE_ANSI'
# One file per completed bar, across a restart: the claim is in the folder, is
# read before the write, refuses a bar that moves backwards, and is written
# before the snapshot so a crash costs a bar instead of duplicating one.
require 'string BAR_CLAIM_FILE'
require 'FileOpen(BAR_CLAIM_FILE, FILE_READ|FILE_TXT|FILE_ANSI'
require 'FileOpen(BAR_CLAIM_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI'
require 'if(claimed == (long)bar.time)'
require 'if(claimed > (long)bar.time)'
require '!ClaimBar(bar.time)'
# Published by rename, so a half-written snapshot is never visible.
require 'FileOpen(SNAPSHOT_PART_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI'
require 'FileMove(SNAPSHOT_PART_FILE, 0, filename, 0)'
# An automatic capture is never written without a challenge to echo.
require 'if(challenge == "")'
# Nothing in-memory may stand in for the durable claim.
forbid 'g_written_open'

# G3/G4: one deduplicated timeframe per instance, M15 or H1, chosen by the
# chart period and refused otherwise. Only the observed bar is claimed; the
# other section only keeps the accepted MT5-2A format parseable.
require 'SNAPSHOT_PERIOD != PERIOD_M15 && SNAPSHOT_PERIOD != PERIOD_H1'
require 'CHALLENGE_FILE = "VSignal_MT5_2A_H1_challenge.txt"'
require 'BAR_CLAIM_FILE = "VSignal_MT5_2A_H1_bar.claim"'
require 'SNAPSHOT_PART_FILE = "VSignal_MT5_2A_H1_snapshot.part"'
require 'observed_timeframe='
count 'CopyRates(' 2
# grep -Fc counts matching lines: the definition plus the one call line.
count 'ReadBars(' 2
require '!ReadBars(PERIOD_M15, m15, m15_running) || !ReadBars(PERIOD_H1, h1, h1_running)'
forbid 'ReadClaim\(h1|ClaimBar\(h1|ClaimBar\(m15|h1\.time *== *claimed|m15\.time *== *claimed'
# The observer reads the challenge and never writes, deletes or replaces it.
forbid 'FileOpen\(CHALLENGE_FILE, *FILE_(WRITE|BIN)|FileDelete\(CHALLENGE_FILE'
count 'FileOpen(CHALLENGE_FILE' 1
# One snapshot write path, into the part file, and the final name is only ever
# reached by the rename. The deletes are the two part-file rollbacks.
count 'FileOpen(SNAPSHOT_PART_FILE' 1
count 'FileMove(' 2
count 'FileDelete(' 4
require 'CopyRates(SYMBOL_NAME, SNAPSHOT_PERIOD, 1, 200, bars)'
require 'FileMove(HISTORY_PART_FILE, 0, HISTORY_FILE, FILE_REWRITE)'
require '!PublishClosedBars((int)digits)'
forbid 'FileOpen\(filename|FileDelete\(filename'
forbid 'pair\[1\]\.(open|high|low|close)'
# No trading, networking, account identity or tester entry point anywhere.
forbid 'OrderSend|CTrade|WebRequest|Socket[A-Za-z]*|#import|FILE_COMMON|ACCOUNT_LOGIN|ACCOUNT_BALANCE|ACCOUNT_NAME|ACCOUNT_COMPANY|AccountInfoDouble|History[A-Za-z]*|Position[A-Za-z]*'
# A fresh tick may wake the already guarded timer publication path.
require 'void OnTick()'
require 'if(ARMED_CHALLENGE == "") return;'
require 'tick.time_msc > ARMED_TICK_MSC'
forbid 'OnTrade[A-Za-z]*|OnTester[A-Za-z]*|OnBookEvent'

timer_line=$(grep -nF 'EventSetMillisecondTimer(TIMER_MILLISECONDS)' "$source_file" | cut -d: -f1)
file_line=$(grep -nF 'FileOpen(SNAPSHOT_PART_FILE' "$source_file" | cut -d: -f1)
for guard in 'MQLInfoInteger(MQL_TESTER)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$timer_line" ]
done
for guard in 'ACCOUNT_TRADE_MODE_DEMO' 'SymbolInfoTick(SYMBOL_NAME, tick)' 'session_count == 0' '!ReadChallenge(challenge)' 'if(challenge == "")' '!ReadClaim(claimed)' 'if(claimed == (long)bar.time)' 'if(claimed > (long)bar.time)' 'if(FileIsExist(filename))' '!ClaimBar(bar.time)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$file_line" ]
done

# --- Monex-Demo read-only account export, reviewed source only ----------------
# This script is the only MT5 source that reads the account's own financial
# state, so the whole security boundary for that read lives in these checks:
# demo-only, masked login, aggregate positions, no trading and no networking.
source_file=mt5/VSigMonexAccount.mq5

require 'ACCOUNT_TRADE_MODE_DEMO'
require 'AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"'
require '_Symbol != SYMBOL_NAME'
require 'TERMINAL_CONNECTED'
require 'quote_freshness=UNVERIFIED'
require 'UTC offset and DST UNVERIFIED'
require 'trading_capability=NONE; read-only observation'
require 'credentials=NONE'

# The raw login is read once, inside the masking helper, and only the masked
# string is ever written.
require 'string MaskedLogin()'
require 'if(length <= MASK_KEEP)'
require 'return masked + StringSubstr(digits, length - MASK_KEEP);'
require '"masked_login=" + masked_login'
require 'masked_login == ""'
count 'ACCOUNT_LOGIN' 1
forbid '"login=|account_login|IntegerToString\(AccountInfoInteger\(ACCOUNT_LOGIN\)\) *\+'

# Positions are aggregates. Volume and side are the only per-position reads, so
# no other account's or EA's individual orders are copied into the file.
require 'PositionGetSymbol(index) != SYMBOL_NAME'
require 'PositionGetDouble(POSITION_VOLUME)'
require 'PositionGetInteger(POSITION_TYPE)'
count 'PositionGetDouble(' 1
count 'PositionGetInteger(' 1
forbid 'POSITION_(TICKET|MAGIC|IDENTIFIER|PRICE_OPEN|PRICE_CURRENT|SL|TP|PROFIT|SWAP|COMMENT|TIME|REASON)'
forbid 'PositionSelect[A-Za-z]*|PositionModify|PositionClose|OrdersTotal|OrderGet[A-Za-z]*|OrderSelect'

# The adapter's sizing cap must be the broker's own maximum volume, never a
# default, so it is read and range-checked like the other specification fields.
require 'ReadDouble(SYMBOL_VOLUME_MAX, volume_max)'
require 'volume_max < volume_min'
require '"volume_max=" + StringFormat'

# Account state is read through the validating wrapper, never raw.
require 'bool ReadAccountDouble(ENUM_ACCOUNT_INFO_DOUBLE property, double &value)'
count 'AccountInfoDouble(' 1

# No trading, no networking, no shared folder, no tester or event entry point.
forbid 'OrderSend|CTrade|WebRequest|Socket[A-Za-z]*|#import|FILE_COMMON|History[A-Za-z]*'
forbid 'OnTick|OnTimer|EventSetTimer|OnTrade[A-Za-z]*|OnTester[A-Za-z]*|OnBookEvent|OnInit'
forbid 'CopyRates|CopyTicks|iCustom'

# One write path, refusing an existing file, and every refusal precedes it.
count 'FileOpen(' 1
count 'FileWriteString(' 1
require 'if(FileIsExist(filename))'
file_line=$(grep -nF 'FileOpen(filename' "$source_file" | cut -d: -f1)
for guard in 'ACCOUNT_TRADE_MODE_DEMO' 'masked_login == ""' '!ReadAccountDouble(ACCOUNT_BALANCE, balance)' 'SymbolInfoTick(SYMBOL_NAME, tick)' 'implausible position count' 'invalid open position' 'if(FileIsExist(filename))'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$file_line" ]
done

echo 'MT5 static checks passed'
