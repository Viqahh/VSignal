#!/bin/zsh
# Compile every EA variant with MetaEditor in a scratch wine prefix, no network.
#   mt5/build.sh SCRATCH_DIR METAEDITOR64.EXE
set -euo pipefail
here="${0:A:h}" scratch="${1:A}" editor="$2"
wine='/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine'
mkdir -p "$scratch/home" "$scratch/prefix"
rm -f "$scratch/vsignal-compiler-only.marker"
cp "$editor" "$scratch/MetaEditor64.exe"
print -r -- '(version 1)(allow default)(deny network-outbound (remote ip))(deny network-bind (local ip))' >"$scratch/deny.sb"
cd "$scratch"
build() {  # name source define...
  local name="$1" source="$2"; shift 2
  { for d in "$@"; do print -r -- "#define $d"; done; cat "$here/$source" } >"$name.mq5"
  rm -f "$name.ex5" "$name.log"
  env -i HOME="$scratch/home" WINEPREFIX="$scratch/prefix" WINEARCH=win64 WINEDEBUG=-all LANG=C PATH=/usr/bin:/bin \
    perl -e 'alarm 250; exec @ARGV' sandbox-exec -f deny.sb "$wine" MetaEditor64.exe /portable "/compile:$name.mq5" "/log:$name.log" >/dev/null 2>&1 || true
  iconv -f UTF-16 -t UTF-8 "$name.log" | grep -E 'error|warning' | sed "s/^/$name: /"
  [[ -f "$name.ex5" ]] && iconv -f UTF-16 -t UTF-8 "$name.log" | grep -q 'Result: 0 errors, 0 warnings'
}
cp "$here/VSignalHub.mqh" "$here/VSignalMarks.mqh" .
build VSignal VSigDemoBridge.mq5 VSIGNAL_HUB
build VSignalTrader VSigDemoBridge.mq5 VSIGNAL_DEMO_ORDER_SEND
build VSignalNotifier VSigDemoBridge.mq5 VSIGNAL_DEMO_MOBILE_SEND
build VSignalCandles VSigGoldAutoSnapshot.mq5 VSIGNAL_MANAGED
build VSignalReference VSigReference.mq5
# The forbidden combinations must not compile.
for bad in 'VSIGNAL_DEMO_ORDER_SEND VSIGNAL_DEMO_MOBILE_SEND' 'VSIGNAL_HUB VSIGNAL_DEMO_ORDER_SEND' \
           'VSIGNAL_HUB VSIGNAL_DEMO_MOBILE_SEND'; do
  if build Forbidden VSigDemoBridge.mq5 ${=bad} >/dev/null; then print -u2 -- "compiled: $bad"; exit 1; fi
done
names=(VSignal VSignalTrader VSignalNotifier VSignalCandles VSignalReference)
for name in $names; do cp "$name.ex5" "$here/$name.ex5"; done
cd "$here"
shasum -a 256 VSigDemoBridge.mq5 VSignalHub.mqh VSignalMarks.mqh VSigGoldAutoSnapshot.mq5 VSigReference.mq5 ${names/%/.ex5} >ea-manifest.sha256
print -r -- 'MetaEditor-only Wine prefix; no terminal or broker account was opened.' >"$scratch/vsignal-compiler-only.marker"
