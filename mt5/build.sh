#!/bin/zsh
# Compile every EA variant with MetaEditor in a scratch wine prefix, no network.
#   mt5/build.sh SCRATCH_DIR METAEDITOR64.EXE
set -euo pipefail
here="${0:A:h}" scratch="${1:A}" editor="$2"
wine='/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine'
mkdir -p "$scratch/home" "$scratch/prefix"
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
build VSigDemoBridge VSigDemoBridge.mq5
build VSigDemoTrader VSigDemoBridge.mq5 VSIGNAL_DEMO_ORDER_SEND
build VSigNotifier VSigDemoBridge.mq5 VSIGNAL_DEMO_MOBILE_SEND VSIGNAL_NOTIFIER_ONLY
build VSigDiscover VSigDiscover.mq5
# The forbidden combination must not compile.
if build Forbidden VSigDemoBridge.mq5 VSIGNAL_DEMO_ORDER_SEND VSIGNAL_DEMO_MOBILE_SEND; then
  print -u2 -- 'order and notification code compiled into one build'; exit 1
fi
for name in VSigDemoBridge VSigDemoTrader VSigNotifier VSigDiscover; do cp "$name.ex5" "$here/$name.ex5"; done
cd "$here"
shasum -a 256 VSigDemoBridge.mq5 VSigDiscover.mq5 VSigDemoBridge.ex5 VSigDemoTrader.ex5 VSigNotifier.ex5 VSigDiscover.ex5 >ea-manifest.sha256
