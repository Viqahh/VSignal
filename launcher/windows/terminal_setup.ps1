param(
    [Parameter(Mandatory=$true)][ValidateSet('Reference','Host')][string]$Role,
    [Parameter(Mandatory=$true)][string]$Release,
    [Parameter(Mandatory=$true)][string]$Terminal,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9]{4,16}$')][string]$Login,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._#-]{1,64}$')][string]$Server,
    [string[]]$Market,
    [string]$Binding,
    [string]$Symbol,
    [int]$UtcOffsetSeconds = 0,
    [string]$CommissionPerLot = ''
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Native Windows is required.' }
$Release = [IO.Path]::GetFullPath($Release)
$Terminal = [IO.Path]::GetFullPath($Terminal)
$exe = Join-Path $Terminal 'terminal64.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Install the broker MT5 terminal at this path first.' }
if ((Get-CimInstance Win32_Process -Filter "name = 'terminal64.exe'" |
        Where-Object { $_.ExecutablePath -and [IO.Path]::GetFullPath($_.ExecutablePath) -eq $exe })) {
    throw 'This terminal is running. Close it before installing the EA.'
}
$files = Join-Path $Terminal 'MQL5\Files'
$experts = Join-Path $Terminal 'MQL5\Experts'
if (-not (Test-Path -LiteralPath $files -PathType Container) -or
    -not (Test-Path -LiteralPath $experts -PathType Container)) {
    throw 'Launch the new terminal once with /portable, close it, then retry.'
}
foreach ($path in @($Terminal,$files,$experts)) {
    $item = Get-Item -LiteralPath $path -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw "Reparse point refused: $path" }
}
if (Get-ChildItem -LiteralPath $files -Filter 'VSignal*' -ErrorAction Stop) {
    throw 'This terminal already has Victory AI state; use the idle/flat upgrade procedure.'
}
if (Get-ChildItem -LiteralPath $experts -Filter 'VSignal*' -ErrorAction Stop) {
    throw 'This terminal already has Victory AI EAs; use the idle/flat upgrade procedure.'
}
if (Get-ChildItem -LiteralPath $experts -Filter 'VSig*' -ErrorAction Stop) {
    throw 'This terminal contains a legacy EA; use a new dedicated terminal.'
}
if ((Test-Path -LiteralPath (Join-Path $files 'VSignalHostOnly.marker')) -or
    (Test-Path -LiteralPath (Join-Path $files 'VSignalReferenceOnly.marker'))) {
    throw 'This terminal is already bound to a role.'
}
$manifest = @{}
Get-Content -LiteralPath (Join-Path $Release 'mt5\ea-manifest.sha256') | ForEach-Object {
    if ($_ -match '^([0-9a-f]{64})  ([A-Za-z0-9.]+)$') { $manifest[$Matches[2]] = $Matches[1] }
}
$names = if ($Role -eq 'Reference') { @('VSignalReference.ex5') }
         else { @('VSignal.ex5','VSignalCandles.ex5','VSignalTrader.ex5','VSignalNotifier.ex5') }
foreach ($name in $names) {
    $source = Join-Path (Join-Path $Release 'mt5') $name
    if (-not $manifest.ContainsKey($name) -or
        (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest[$name]) {
        throw "Release manifest refused $name"
    }
}
if ($Role -eq 'Reference') {
    if (-not $Market -or $Market.Count -gt 32 -or
        @($Market | Where-Object { $_ -cnotmatch '^[A-Za-z0-9._#-]{1,32}\|[A-Za-z0-9._#-]{1,32}$' }).Count) {
        throw 'Specify one or more CANONICAL|BROKER_SYMBOL markets.'
    }
    $canonical = @($Market | ForEach-Object { ($_ -split '\|')[0] })
    if (@($canonical | Select-Object -Unique).Count -ne $canonical.Count) { throw 'Duplicate canonical market.' }
} else {
    if ($Binding -notmatch '^[0-9a-f]{32}$' -or $Symbol -cnotmatch '^[A-Za-z0-9._#-]{1,32}$' -or
        $UtcOffsetSeconds -lt -50400 -or $UtcOffsetSeconds -gt 50400 -or
        $CommissionPerLot -notmatch '^([0-9]+(\.[0-9]+)?)?$') {
        throw 'Exact host binding, symbol, UTC offset and reviewed commission are required.'
    }
}
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
& icacls.exe $Terminal /reset /T | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not reset terminal ACL.' }
& icacls.exe $Terminal /inheritance:r /grant:r ('*' + $sid + ':(OI)(CI)F') '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /T | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not protect terminal ACL.' }
& icacls.exe $Terminal /setowner ([Security.Principal.WindowsIdentity]::GetCurrent().Name) /T | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not bind terminal owner.' }
foreach ($name in $names) {
    Copy-Item -LiteralPath (Join-Path (Join-Path $Release 'mt5') $name) -Destination (Join-Path $experts $name)
}
if ($Role -eq 'Reference') {
    $body = @('schema=1',"login=$Login","server=$Server") + @($Market | ForEach-Object { "market=$_" })
    [IO.File]::WriteAllText((Join-Path $files 'VSignalReference.txt'), ($body -join "`r`n") + "`r`n", [Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $files 'VSignalReferenceOnly.marker'), "reference-only`r`n")
} else {
    $body = @('schema=1',"account_binding=$Binding","account_login=$Login","server=$Server",
              "symbol=$Symbol","utc_offset_seconds=$UtcOffsetSeconds","commission_per_lot=$CommissionPerLot")
    [IO.File]::WriteAllText((Join-Path $files 'VSignalConfig.txt'), ($body -join "`r`n") + "`r`n", [Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $files 'VSignalWorkers.txt'), "account_binding=$Binding`r`nm15=1`r`nh1=1`r`ntrader=0`r`nnotifier=0`r`n", [Text.UTF8Encoding]::new($false))
    foreach ($worker in @(@('m15','VSignalCandles',0,15),@('h1','VSignalCandles',1,1),
                          @('trader','VSignalTrader',0,1),@('notifier','VSignalNotifier',0,1))) {
        $name,$expert,$periodType,$periodSize = $worker
        $trade = if ($name -eq 'trader') { 1 } else { 0 }
        $body = "<chart>`r`nsymbol=$Symbol`r`nperiod_type=$periodType`r`nperiod_size=$periodSize`r`n<expert>`r`nname=$expert`r`npath=Experts\${expert}.ex5`r`nexpertmode=$trade`r`n<inputs>`r`n</inputs>`r`n</expert>`r`n<window>`r`nheight=100.000000`r`nobjects=0`r`n<indicator>`r`nname=Main`r`npath=`r`napply=1`r`nshow_data=1`r`nscale_inherit=0`r`n</indicator>`r`n</window>`r`n</chart>`r`n"
        [IO.File]::WriteAllText((Join-Path $files "VSignalWorker_$name.tpl"), $body, [Text.Encoding]::Unicode)
    }
    [IO.File]::WriteAllText((Join-Path $files 'VSignalHostOnly.marker'), "host-only`r`n")
}
Write-Output "$Role terminal prepared at $Terminal. Sign in interactively, verify the exact Demo account, then attach the named EA to one chart."
