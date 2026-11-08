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
require 'AccountInfoString(ACCOUNT_SERVER) != "Monex-Demo"'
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
# D2 as approved: a 5 second timer, one file per completed bar, no overwrite.
require 'const int TIMER_SECONDS = 5;'
require 'EventSetTimer(TIMER_SECONDS)'
require 'EventKillTimer()'
require 'if(FileIsExist(filename))'
require 'MQLInfoInteger(MQL_TESTER)'
require 'FileOpen(CHALLENGE_FILE, FILE_READ|FILE_TXT|FILE_ANSI'
# One file per completed bar, across a restart: the claim is in the folder, is
# read before the write, refuses a bar that moves backwards, and is written
# before the snapshot so a crash costs a bar instead of duplicating one.
require 'const string BAR_CLAIM_FILE'
require 'FileOpen(BAR_CLAIM_FILE, FILE_READ|FILE_TXT|FILE_ANSI'
require 'FileOpen(BAR_CLAIM_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI'
require 'if(claimed == (long)m15.time)'
require 'if(claimed > (long)m15.time)'
require '!ClaimBar(m15.time)'
# Published by rename, so a half-written snapshot is never visible.
require 'FileOpen(SNAPSHOT_PART_FILE, FILE_WRITE|FILE_TXT|FILE_ANSI'
require 'FileMove(SNAPSHOT_PART_FILE, 0, filename, 0)'
# An automatic capture is never written without a challenge to echo.
require 'if(challenge == "")'
# Nothing in-memory may stand in for the durable claim.
forbid 'g_written_open'

# One deduplicated timeframe: M15. The H1 section only keeps the accepted
# MT5-2A file format parseable, so no H1 state or H1 bar key may appear.
count 'CopyRates(' 1
# grep -Fc counts matching lines: the definition plus the one call line.
count 'ReadBars(' 2
require '!ReadBars(PERIOD_H1'
forbid 'ReadClaim\(h1|ClaimBar\(h1|h1\.time *== *claimed'
# The observer reads the challenge and never writes, deletes or replaces it.
forbid 'FileOpen\(CHALLENGE_FILE, *FILE_(WRITE|BIN)|FileDelete\(CHALLENGE_FILE'
count 'FileOpen(CHALLENGE_FILE' 1
# One snapshot write path, into the part file, and the final name is only ever
# reached by the rename. The deletes are the two part-file rollbacks.
count 'FileOpen(SNAPSHOT_PART_FILE' 1
count 'FileMove(' 1
count 'FileDelete(' 2
forbid 'FileOpen\(filename|FileDelete\(filename'
forbid 'pair\[1\]\.(open|high|low|close)'
# No trading, networking, account identity or tester entry point anywhere.
forbid 'OrderSend|CTrade|WebRequest|Socket[A-Za-z]*|#import|FILE_COMMON|ACCOUNT_LOGIN|ACCOUNT_BALANCE|ACCOUNT_NAME|ACCOUNT_COMPANY|AccountInfoDouble|History[A-Za-z]*|Position[A-Za-z]*'
forbid 'OnTick|OnTrade[A-Za-z]*|OnTester[A-Za-z]*|OnBookEvent'

timer_line=$(grep -nF 'EventSetTimer(TIMER_SECONDS)' "$source_file" | cut -d: -f1)
file_line=$(grep -nF 'FileOpen(SNAPSHOT_PART_FILE' "$source_file" | cut -d: -f1)
for guard in 'ACCOUNT_TRADE_MODE_DEMO' 'MQLInfoInteger(MQL_TESTER)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$timer_line" ]
done
for guard in 'SymbolInfoTick(SYMBOL_NAME, tick)' 'session_count == 0' '!ReadChallenge(challenge)' 'if(challenge == "")' '!ReadClaim(claimed)' 'if(claimed == (long)m15.time)' 'if(claimed > (long)m15.time)' 'if(FileIsExist(filename))' '!ClaimBar(m15.time)'; do
  guard_line=$(grep -nF "$guard" "$source_file" | head -1 | cut -d: -f1)
  [ "$guard_line" -lt "$file_line" ]
done

echo 'MT5 static checks passed'
