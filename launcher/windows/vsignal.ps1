param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Install','Configure','PrepareAuthorizedDemo','PrepareAuthorizedMobile','PairMobile','Start','Stop','Status','Recover','Backup','Rollback','MigrateHistory','RunEngine','RunAgent','RunCutoff')]
    [string]$Action,
    [Parameter(Mandatory=$true)][string]$Root,
    [string]$Repo = '',
    [string]$Settings = '',
    [string]$Backup = '',
    [string]$ReviewId = '',
    [string]$Python = 'py -3.12',
    [switch]$RotateSecrets,
    [switch]$ProviderSecrets,
    [string]$Database = ''
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Native Windows is required.' }
if (-not [IO.Path]::IsPathRooted($Root)) { throw 'Root must be absolute.' }
$Root = [IO.Path]::GetFullPath($Root)
$State = Join-Path $Root 'state'
$Releases = Join-Path $Root 'releases'
$Current = Join-Path $Root 'current.txt'
$Previous = Join-Path $Root 'previous.txt'
$EngineTask = 'VictoryAI-Engine'
$AgentTask = 'VictoryAI-Agent'
$CutoffTask = 'VictoryAI-Cutoff'

function Assert-NoReparse([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
    while ($item) {
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Reparse point refused: $($item.FullName)"
        }
        $item = $item.Parent
    }
}

function Set-PrivateAcl([string]$Path, [switch]$Recursive) {
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $suffix = if (Test-Path -LiteralPath $Path -PathType Container) { ':(OI)(CI)F' } else { ':F' }
    $resetArgs = @($Path,'/reset')
    if ($Recursive) { $resetArgs += '/T' }
    & icacls.exe @resetArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not reset ACL of $Path" }
    $args = @($Path,'/inheritance:r','/grant:r',('*' + $sid + $suffix),
              ('*S-1-5-18' + $suffix),('*S-1-5-32-544' + $suffix))
    if ($Recursive) { $args += '/T' }
    & icacls.exe @args | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not protect $Path" }
    $ownerArgs = @($Path,'/setowner',[Security.Principal.WindowsIdentity]::GetCurrent().Name)
    if ($Recursive) { $ownerArgs += '/T' }
    & icacls.exe @ownerArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not set owner of $Path" }
}

function Assert-Root {
    foreach ($path in @($Root,$State,$Releases)) {
        if (-not (Test-Path -LiteralPath $path -PathType Container)) { throw "Missing $path; run Install first." }
        Assert-NoReparse $path
    }
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $acl = Get-Acl -LiteralPath $State
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -ne $sid) {
        throw 'State owner differs from the task account.'
    }
    if (-not $acl.AreAccessRulesProtected) { throw 'State inherits an unreviewed ACL.' }
    foreach ($rule in $acl.Access) {
        $ruleSid = $rule.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value
        if ($rule.AccessControlType -eq 'Allow' -and
            $ruleSid -notin @($sid,'S-1-5-18','S-1-5-32-544')) {
            throw "Unexpected state ACL principal: $ruleSid"
        }
    }
}

function Get-Release {
    Assert-Root
    if (-not (Test-Path -LiteralPath $Current)) { throw 'No installed current release.' }
    $commit = (Get-Content -LiteralPath $Current -Raw).Trim()
    if ($commit -notmatch '^[0-9a-f]{40}$') { throw 'Invalid release pointer.' }
    $path = Join-Path $Releases $commit
    if (-not (Test-Path -LiteralPath $path -PathType Container)) { throw 'Current release is missing.' }
    Assert-NoReparse $path
    return $path
}

function Get-Python([string]$Release) {
    $exe = Join-Path $Release '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Installed Python is missing.' }
    return $exe
}

function Set-ReleasePath([string]$Release) {
    $env:PYTHONPATH = (Join-Path $Release 'services\engine') + ';' + $Release
    if ($Release -eq (Join-Path $State 'authorized-demo')) {
        $base = Get-Release
        $env:PYTHONPATH += ';' + (Join-Path $base 'services\engine') + ';' + $base
    }
}

function Assert-Gates([string]$Release, [switch]$DemoAuthorized, [switch]$MobileAuthorized) {
    Set-ReleasePath $Release
    $base = if ($Release -eq (Join-Path $State 'authorized-demo')) { Get-Release } else { $Release }
    $py = Get-Python $base
    $guard = Join-Path $base 'launcher\macos\VSignal.app\Contents\Resources\send_gates.py'
    $lines = @(& $py $guard $Release)
    if ($LASTEXITCODE -ne 0) { throw 'Static send gates could not be verified.' }
    if ($DemoAuthorized) {
        foreach ($name in @('DEMO_SEND_AUTHORIZED','HOST_DEMO_COMMAND_AUTHORIZED')) {
            if ($lines -notcontains "$name=True") { throw "$name is not in the reviewed Demo build." }
        }
    }
    if ($MobileAuthorized) {
        foreach ($name in @('MOBILE_SEND_AUTHORIZED','HOST_MOBILE_SEND_AUTHORIZED')) {
            if ($lines -notcontains "$name=True") { throw "$name is not in the reviewed notification build." }
        }
    }
    $off = @()
    if (-not $MobileAuthorized) { $off += @('MOBILE_SEND_AUTHORIZED','HOST_MOBILE_SEND_AUTHORIZED') }
    if (-not $DemoAuthorized) { $off += @('DEMO_SEND_AUTHORIZED','HOST_DEMO_COMMAND_AUTHORIZED') }
    foreach ($name in $off) {
        if ($lines -notcontains "$name=False") { throw "$name is not off." }
    }
    foreach ($name in @('DEMO_SMOKE_SEND_REVIEW_ID','DEMO_UAT_SEND_REVIEW_ID',
            'HOST_DEMO_SMOKE_REVIEW_ID','HOST_DEMO_UAT_REVIEW_ID')) {
        if ($lines -notcontains "$name=''" ) { throw "$name is not empty." }
    }
}

function Get-Runtime([string]$Release) {
    $record = Join-Path $State 'authorized-demo.json'
    if (-not (Test-Path -LiteralPath $record)) {
        Assert-Gates $Release
        return $Release
    }
    Assert-NoReparse $record
    Set-ReleasePath $Release
    $runtime = @(& (Get-Python $Release) (Join-Path $Release 'launcher\windows\authorized_build.py') verify $Release $State)
    if ($LASTEXITCODE -ne 0 -or $runtime.Count -ne 1 -or
        [IO.Path]::GetFullPath($runtime[0]) -ne (Join-Path $State 'authorized-demo')) {
        throw 'Reviewed Demo build or owner policy is invalid.'
    }
    $recordValue = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    $caps = if ($recordValue.capabilities) { @($recordValue.capabilities) } else { @('demo') }
    $demoGate = $caps -contains 'demo'
    $mobileGate = $caps -contains 'mobile'
    Assert-Gates $runtime[0] -DemoAuthorized:$demoGate -MobileAuthorized:$mobileGate
    return $runtime[0]
}

function Clear-AuthorizedDemo([string]$Release) {
    Set-ReleasePath $Release
    & (Get-Python $Release) (Join-Path $Release 'launcher\windows\authorized_build.py') clear $Release $State
    if ($LASTEXITCODE -ne 0) { throw 'Could not clear the reviewed Demo build.' }
}

function Get-Config([string]$Release) {
    $file = Join-Path $State 'settings.json'
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw 'Configuration is missing.' }
    Assert-NoReparse $file
    Set-ReleasePath $Release
    & (Get-Python $Release) (Join-Path $Release 'launcher\windows\validate_config.py') $file | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Configuration validation failed.' }
    $config = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
    Assert-SettingsPaths $config
    return $config
}

function Assert-SettingsPaths($Config) {
    $prefix = $State.TrimEnd('\') + '\'
    $paths = @($Config.environment.VSIGNAL_PLATFORM_DB,
               $Config.environment.VSIGNAL_PLATFORM_WORKSPACES,
               $Config.agent.state)
    if ($Config.environment.VSIGNAL_MT5_REFERENCE_CACHE) {
        $paths += $Config.environment.VSIGNAL_MT5_REFERENCE_CACHE
    }
    if ($Config.environment.VSIGNAL_WINDOWS_SESSIONS -eq 'true') {
        $paths += $Config.environment.VSIGNAL_WINDOWS_POLICY_TEMPLATE
        Assert-NoReparse $Config.environment.VSIGNAL_WINDOWS_POLICY_TEMPLATE
    }
    foreach ($path in $paths) {
        $full = [IO.Path]::GetFullPath([string]$path)
        if (-not $full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw "State path must stay under $State : $full"
        }
    }
    if ($Config.agent.enabled) { Assert-NoReparse $Config.agent.mt5_files }
    if ($Config.environment.VSIGNAL_CROSS_ASSET_SOURCE -eq 'MT5_REFERENCE') {
        Assert-NoReparse $Config.environment.VSIGNAL_MT5_REFERENCE_TERMINAL
        Assert-NoReparse $Config.environment.VSIGNAL_MT5_REFERENCE_FILES
    }
}

function Read-Secret([string]$Name) {
    $file = Join-Path $State ($Name + '.dpapi')
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { throw "$Name is missing." }
    Assert-NoReparse $file
    $secure = Get-Content -LiteralPath $file -Raw | ConvertTo-SecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

function Get-SecretNames([string]$Release) {
    Set-ReleasePath $Release
    $names = @(& (Get-Python $Release) (Join-Path $Release 'launcher\windows\validate_config.py') --secret-names)
    if ($LASTEXITCODE -ne 0 -or $names.Count -eq 0) { throw 'Cannot list provider secrets.' }
    return $names
}

function Set-ProviderSecrets([string]$Release) {
    # Hidden prompts; a value reaches the validator on stdin only, never argv or logs.
    foreach ($name in (Get-SecretNames $Release)) {
        $file = Join-Path $State ("provider-$name.dpapi")
        $secure = Read-Host "$name (Enter keeps current, '-' removes)" -AsSecureString
        if ($secure.Length -eq 0) { continue }
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
        if ($plain -eq '-') {
            Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue
            continue
        }
        $plain | & (Get-Python $Release) (Join-Path $Release 'launcher\windows\validate_config.py') --check-secret $name | Out-Null
        $plain = $null
        if ($LASTEXITCODE -ne 0) { throw "$name refused; nothing stored for it." }
        ConvertFrom-SecureString $secure | Set-Content -LiteralPath $file
        Set-PrivateAcl $file
    }
}

function Clear-ManagedSecrets([string]$Release) {
    # Fail closed: an inherited machine/user variable never stands in for a DPAPI secret.
    foreach ($name in (Get-SecretNames $Release)) {
        Remove-Item -Path ('Env:' + $name) -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath ('Env:' + $name)) { throw "Could not clear inherited $name." }
    }
}

function Set-EngineSecrets([string]$Release) {
    # Engine process only: RunAgent and RunCutoff clear these and never load them.
    Clear-ManagedSecrets $Release
    foreach ($name in (Get-SecretNames $Release)) {
        if (Test-Path -LiteralPath (Join-Path $State ("provider-$name.dpapi")) -PathType Leaf) {
            Set-Item -Path ('Env:' + $name) -Value (Read-Secret ("provider-$name"))
        }
    }
}

function Get-PresentSecrets([string]$Release) {
    return @((Get-SecretNames $Release) | Where-Object {
        Test-Path -LiteralPath (Join-Path $State ("provider-$_.dpapi")) -PathType Leaf
    }) -join ', '
}

function Set-Environment($Config) {
    foreach ($property in $Config.environment.PSObject.Properties) {
        $value = $property.Value
        if ($value -isnot [string]) { $value = ConvertTo-Json $value -Compress -Depth 30 }
        Set-Item -Path ('Env:' + $property.Name) -Value $value
    }
    $env:VSIGNAL_WINDOWS_AGENT_STATE = [string]$Config.agent.state
    $env:VSIGNAL_WINDOWS_HOST_FILES = [string]$Config.agent.mt5_files
    $env:VSIGNAL_WINDOWS_CUTOFF_HEARTBEAT = Join-Path $State 'cutoff.heartbeat'
}

function Revoke-WindowsSessions([string]$Release) {
    $file = Join-Path $State 'settings.json'
    if (-not (Test-Path -LiteralPath $file)) { return }
    Assert-NoReparse $file
    $config = Get-Content -LiteralPath $file -Raw | ConvertFrom-Json
    $prefix = $State.TrimEnd('\') + '\'
    foreach ($path in @($config.environment.VSIGNAL_PLATFORM_DB,
                         $config.environment.VSIGNAL_PLATFORM_WORKSPACES,
                         $config.agent.state)) {
        if (-not [IO.Path]::GetFullPath([string]$path).StartsWith($prefix,
                [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Session state path is outside the private state tree.'
        }
    }
    Set-ReleasePath $Release
    Set-Environment $config
    & (Get-Python $Release) (Join-Path $Release 'launcher\windows\cutoff_worker.py') revoke $State | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Windows session revocation failed; runtime stop refused.' }
}

function Save-Pointer([string]$Path, [string]$Commit) {
    $part = "$Path.part"
    [IO.File]::WriteAllText($part, "$Commit`n", [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $part -Destination $Path -Force
}

function Rotate-Log([string]$Path) {
    if ((Test-Path -LiteralPath $Path) -and (Get-Item -LiteralPath $Path).Length -gt 10485760) {
        Move-Item -LiteralPath $Path -Destination ($Path + '.old') -Force
    }
}

function Get-OwnedTask([string]$Name) {
    $task = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    if ($task) {
        $binding = '-Root "' + $Root + '"'
        if ($task.Actions.Count -ne 1 -or
            -not $task.Actions[0].Arguments.Contains($binding)) {
            throw "$Name belongs to another installation; refusing to touch it."
        }
    }
    return $task
}

function Assert-TasksStopped {
    foreach ($name in @($AgentTask,$EngineTask,$CutoffTask)) {
        $task = Get-OwnedTask $name
        if ($task -and $task.State -eq 'Running') { throw "$name is running; stop it first." }
    }
}

function Remove-Tasks {
    foreach ($name in @($AgentTask,$EngineTask,$CutoffTask)) {
        if (Get-OwnedTask $name) {
            Unregister-ScheduledTask -TaskName $name -Confirm:$false
        }
    }
}

function Register-Worker([string]$Name, [string]$RunAction, [string]$Release) {
    $script = Join-Path $Release 'launcher\windows\vsignal.ps1'
    $arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $script + '" -Action ' +
        $RunAction + ' -Root "' + $Root + '"'
    $taskAction = New-ScheduledTaskAction -Execute "$PSHOME\powershell.exe" -Argument $arguments
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User ([Security.Principal.WindowsIdentity]::GetCurrent().Name)
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $options = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
    Register-ScheduledTask -TaskName $Name -Action $taskAction -Trigger $trigger -Principal $principal -Settings $options -Force | Out-Null
}

function Stop-Workers([string]$Release) {
    try { Revoke-WindowsSessions $Release }
    catch {
        if (Get-OwnedTask $CutoffTask) {
            Disable-ScheduledTask -TaskName $CutoffTask -ErrorAction SilentlyContinue | Out-Null
            Stop-ScheduledTask -TaskName $CutoffTask -ErrorAction SilentlyContinue
        }
        Remove-Item -LiteralPath (Join-Path $State 'cutoff.heartbeat') -Force -ErrorAction SilentlyContinue
        throw 'Session revocation failed. Independent cutoff was stopped; inspect grants before restarting.'
    }
    $agent = Get-OwnedTask $AgentTask
    if ($agent -and $agent.State -eq 'Running') {
        $settingsFile = Join-Path $State 'settings.json'
        Assert-NoReparse $settingsFile
        $config = Get-Content -LiteralPath $settingsFile -Raw | ConvertFrom-Json
        $agentState = [IO.Path]::GetFullPath([string]$config.agent.state)
        if (-not $agentState.StartsWith(($State.TrimEnd('\') + '\'), [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Agent state is outside the private state directory.'
        }
        Set-ReleasePath $Release
        & (Get-Python $Release) -m mt5.local_gold_scheduler stop --state $agentState
        if ($LASTEXITCODE -ne 0) { throw 'Agent identity was ambiguous; stop refused.' }
        $deadline = (Get-Date).AddSeconds(90)
        while ((Get-OwnedTask $AgentTask).State -eq 'Running' -and (Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 2
        }
        if ((Get-OwnedTask $AgentTask).State -eq 'Running') {
            throw 'Agent did not stop cleanly; manual inspection is required.'
        }
    }
    $engine = Get-OwnedTask $EngineTask
    if ($engine -and $engine.State -eq 'Running') {
        Set-ReleasePath $Release
        & (Get-Python $Release) (Join-Path $Release 'launcher\windows\engine_runner.py') stop $State
        if ($LASTEXITCODE -ne 0) { throw 'Engine identity was ambiguous; stop refused.' }
    }
    $deadline = (Get-Date).AddSeconds(90)
    while ((Get-OwnedTask $EngineTask).State -eq 'Running' -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 1
    }
    $cutoff = Get-OwnedTask $CutoffTask
    if ($cutoff -and $cutoff.State -eq 'Running') {
        & (Get-Python $Release) (Join-Path $Release 'launcher\windows\cutoff_worker.py') stop $State
        if ($LASTEXITCODE -ne 0) { throw 'Cutoff identity was ambiguous; stop refused.' }
        $deadline = (Get-Date).AddSeconds(30)
        while ((Get-OwnedTask $CutoffTask).State -eq 'Running' -and (Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 1
        }
    }
    Assert-TasksStopped
    foreach ($name in @($AgentTask,$EngineTask,$CutoffTask)) {
        if (Get-OwnedTask $name) { Disable-ScheduledTask -TaskName $name | Out-Null }
    }
}

switch ($Action) {
    'Install' {
        if ((Test-Path -LiteralPath (Join-Path $State 'authorized-demo.json')) -or
            (Test-Path -LiteralPath (Join-Path $State 'authorized-demo'))) {
            throw 'Stop and clear the reviewed Demo build before installing an upgrade.'
        }
        if (-not $Repo) { $Repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..')) }
        $Repo = [IO.Path]::GetFullPath($Repo)
        if (-not (Test-Path -LiteralPath (Join-Path $Repo '.git'))) { throw 'Repo must be a Git checkout.' }
        $commit = (& git -C $Repo rev-parse HEAD).Trim()
        if ($LASTEXITCODE -ne 0 -or $commit -notmatch '^[0-9a-f]{40}$') { throw 'Cannot identify checkout.' }
        if (@(& git -C $Repo status --porcelain).Count -ne 0) { throw 'Checkout must be clean.' }
        foreach ($path in @($Root,$State,$Releases,(Join-Path $Root 'backups'),(Join-Path $State 'logs'))) {
            New-Item -ItemType Directory -Path $path -Force | Out-Null
            Assert-NoReparse $path
            Set-PrivateAcl $path
        }
        Assert-Root
        Assert-TasksStopped
        Remove-Tasks
        $release = Join-Path $Releases $commit
        if (Test-Path -LiteralPath $release) { throw 'Release already installed.' }
        $archive = Join-Path $Root ($commit + '.zip')
        & git -C $Repo archive --format=zip -o $archive HEAD
        if ($LASTEXITCODE -ne 0) { throw 'Git archive failed.' }
        Expand-Archive -LiteralPath $archive -DestinationPath $release
        Remove-Item -LiteralPath $archive
        $launcher = Join-Path $release 'launcher\windows\vsignal.ps1'
        if (-not (Test-Path -LiteralPath $launcher)) { throw 'Windows release is incomplete.' }
        $pyParts = $Python.Split(' ')
        if ($pyParts.Count -eq 2 -and $pyParts[0] -eq 'py') {
            & py $pyParts[1] -m venv (Join-Path $release '.venv')
        } else { & $Python -m venv (Join-Path $release '.venv') }
        if ($LASTEXITCODE -ne 0) { throw 'Python venv creation failed.' }
        $py = Get-Python $release
        & $py -m pip install --disable-pip-version-check -r (Join-Path $release 'launcher\windows\requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'Pinned dependency installation failed.' }
        & $py -m pip install --disable-pip-version-check --no-deps -e (Join-Path $release 'services\engine')
        if ($LASTEXITCODE -ne 0) { throw 'Engine installation failed.' }
        & $py -m pip check
        if ($LASTEXITCODE -ne 0) { throw 'Dependency integrity check failed.' }
        Assert-Gates $release
        if (Test-Path -LiteralPath $Current) { Save-Pointer $Previous ((Get-Content $Current -Raw).Trim()) }
        Save-Pointer $Current $commit
        Write-Output "Installed $commit. Configure and start explicitly."
    }
    'Configure' {
        $release = Get-Release
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        if (-not $Settings) { throw 'Provide -Settings with a reviewed JSON file.' }
        Set-ReleasePath $release
        & (Get-Python $release) (Join-Path $release 'launcher\windows\validate_config.py') $Settings
        if ($LASTEXITCODE -ne 0) { throw 'Settings refused.' }
        $reviewed = Get-Content -LiteralPath $Settings -Raw | ConvertFrom-Json
        Assert-SettingsPaths $reviewed
        if ($reviewed.environment.VSIGNAL_CROSS_ASSET_SOURCE -eq 'MT5_REFERENCE') {
            $markets = $reviewed.environment.VSIGNAL_MT5_REFERENCE_SYMBOLS.PSObject.Properties.Name
            foreach ($market in $markets) {
                & (Get-Python $release) (Join-Path $release 'launcher\windows\validate_config.py') $Settings --live-reference --market $market --timeframe M15
                if ($LASTEXITCODE -ne 0) { throw "Reference M15 validation failed for $market; source switch refused." }
            }
        }
        Copy-Item -LiteralPath $Settings -Destination (Join-Path $State 'settings.json') -Force
        Set-PrivateAcl (Join-Path $State 'settings.json')
        if ($RotateSecrets -or -not (Test-Path -LiteralPath (Join-Path $State 'service-token.dpapi'))) {
            $service = Read-Host 'Service API token (32+ characters)' -AsSecureString
            if ($service.Length -lt 32) { throw 'Service token is too short.' }
            ConvertFrom-SecureString $service | Set-Content -LiteralPath (Join-Path $State 'service-token.dpapi')
            Set-PrivateAcl (Join-Path $State 'service-token.dpapi')
        }
        $config = Get-Config $release
        if ($config.agent.enabled -and ($RotateSecrets -or -not (Test-Path -LiteralPath (Join-Path $State 'agent-token.dpapi')))) {
            $agent = Read-Host 'Account-bound agent token (32+ characters)' -AsSecureString
            if ($agent.Length -lt 32) { throw 'Agent token is too short.' }
            ConvertFrom-SecureString $agent | Set-Content -LiteralPath (Join-Path $State 'agent-token.dpapi')
            Set-PrivateAcl (Join-Path $State 'agent-token.dpapi')
        }
        if ($ProviderSecrets -or $RotateSecrets) { Set-ProviderSecrets $release }
        Assert-Gates $release
        Write-Output 'Configuration validated; secrets are protected for this Windows account.'
        Write-Output "Provider secrets present: $(Get-PresentSecrets $release)"
    }
    'PrepareAuthorizedDemo' {
        $release = Get-Release
        $config = Get-Config $release
        if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -ne 'true' -or
            $ReviewId -notmatch '^[A-Za-z0-9._-]{8,64}$') {
            throw 'Windows sessions and the exact owner review ID are required.'
        }
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Assert-Gates $release
        Set-Environment $config
        & (Get-Python $release) (Join-Path $release 'launcher\windows\authorized_build.py') prepare $release $State $ReviewId
        if ($LASTEXITCODE -ne 0) { throw 'Could not derive the reviewed Demo build.' }
        Get-Runtime $release | Out-Null
        Write-Output 'Demo-only build prepared from the owner policy. No worker was started.'
    }
    'PrepareAuthorizedMobile' {
        $release = Get-Release
        $config = Get-Config $release
        if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -ne 'true' -or
            -not $config.agent.enabled -or $ReviewId -notmatch '^[A-Za-z0-9._-]{8,64}$') {
            throw 'Bound Windows host and exact owner notification review ID are required.'
        }
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Assert-Gates $release
        Set-Environment $config
        & (Get-Python $release) (Join-Path $release 'launcher\windows\authorized_build.py') prepare-mobile $release $State $ReviewId
        if ($LASTEXITCODE -ne 0) { throw 'Could not derive the reviewed notification build.' }
        Get-Runtime $release | Out-Null
        Write-Output 'Notification capability prepared separately. No grant or worker was started.'
    }
    'PairMobile' {
        $release = Get-Release
        $config = Get-Config $release
        Set-Environment $config
        Get-Runtime $release | Out-Null
        $secure = Read-Host 'MetaQuotes ID for this account (hidden)' -AsSecureString
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try {
            $presented = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
            $presented | & (Get-Python $release) -m app.platform.windows_mobile enter-id
            if ($LASTEXITCODE -ne 0) { throw 'Mobile ID did not match this account or grant.' }
        } finally {
            Remove-Variable presented -ErrorAction SilentlyContinue
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
        Write-Output 'Account-bound ID handed to the host; no notification was requested.'
    }
    'Start' {
        $release = Get-Release
        $config = Get-Config $release
        Set-Environment $config
        Get-Runtime $release | Out-Null
        if (-not (Test-Path -LiteralPath (Join-Path $State 'service-token.dpapi'))) { throw 'Run Configure first.' }
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Remove-Item -LiteralPath (Join-Path $State 'cutoff.heartbeat') -Force -ErrorAction SilentlyContinue
        Register-Worker $EngineTask 'RunEngine' $release
        if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -eq 'true') {
            if (-not $config.agent.enabled) { throw 'Windows sessions require the bound host agent.' }
            Register-Worker $CutoffTask 'RunCutoff' $release
            Start-ScheduledTask -TaskName $CutoffTask
            $healthy = $false
            for ($attempt=0; $attempt -lt 20; $attempt++) {
                if ((Get-OwnedTask $CutoffTask).State -eq 'Running' -and
                    (Test-Path -LiteralPath (Join-Path $State 'cutoff.heartbeat'))) {
                    $healthy = $true
                    break
                }
                Start-Sleep -Seconds 1
            }
            if (-not $healthy) { throw 'Independent cutoff did not become healthy.' }
        } elseif (Get-OwnedTask $CutoffTask) {
            Unregister-ScheduledTask -TaskName $CutoffTask -Confirm:$false
        }
        if ($config.agent.enabled) {
            if (-not (Test-Path -LiteralPath (Join-Path $State 'agent-token.dpapi'))) { throw 'Agent token is missing.' }
            Register-Worker $AgentTask 'RunAgent' $release
        } elseif (Get-OwnedTask $AgentTask) {
            Unregister-ScheduledTask -TaskName $AgentTask -Confirm:$false
        }
        Start-ScheduledTask -TaskName $EngineTask
        $ready = $false
        for ($attempt=0; $attempt -lt 30; $attempt++) {
            if ((Get-OwnedTask $EngineTask).State -ne 'Running') {
                Start-Sleep -Seconds 1
                continue
            }
            try {
                $answer = Invoke-WebRequest -Uri 'http://127.0.0.1:8018/health' -UseBasicParsing -TimeoutSec 2
                if ($answer.StatusCode -eq 200) { $ready = $true; break }
            } catch { Start-Sleep -Seconds 1 }
        }
        if (-not $ready) { throw 'Engine health did not become ready.' }
        if ($config.agent.enabled) { Start-ScheduledTask -TaskName $AgentTask }
        Write-Output 'Engine is healthy; configured agent task started if enabled.'
    }
    'Stop' {
        $release = Get-Release
        Stop-Workers $release
        Clear-AuthorizedDemo $release
        Write-Output 'Workers stopped. MT5 terminal is managed separately in its interactive session.'
    }
    'Status' {
        $release = Get-Release
        $config = Get-Config $release
        Set-Environment $config
        $runtime = Get-Runtime $release
        foreach ($name in @($EngineTask,$AgentTask,$CutoffTask)) {
            $task = Get-OwnedTask $name
            Write-Output "$name : $(if ($task) { $task.State } else { 'NotInstalled' })"
        }
        Write-Output "Source: $($config.environment.VSIGNAL_CROSS_ASSET_SOURCE)"
        Write-Output "Runtime: $(if ($runtime -eq $release) { 'default' } else { 'reviewed Demo' })"
        Write-Output "Release: $(Split-Path $release -Leaf)"
        Write-Output "Provider secrets present: $(Get-PresentSecrets $release)"
    }
    'MigrateHistory' {
        # Applies this release's History migrations to the company database named by -Database.
        if ($Database -notmatch '^[a-z0-9.:\[\]-]+:[0-9]+/[A-Za-z0-9_.-]+$') {
            throw 'Provide -Database host:port/database for the intended company History database.'
        }
        $release = Get-Release
        Assert-TasksStopped
        Get-Config $release | Out-Null
        Clear-ManagedSecrets $release
        try {
            $env:DATABASE_URL = Read-Secret 'provider-DATABASE_URL'
            $result = & (Get-Python $release) (Join-Path $release 'launcher\windows\migrate_history.py') --database $Database
            $code = $LASTEXITCODE
            Write-Output $result
            if ($code -ne 0) { throw 'History migration did not complete; see the result above.' }
        }
        finally { Clear-ManagedSecrets $release; Remove-Item Env:PGOPTIONS -ErrorAction SilentlyContinue }
    }
    'Recover' {
        $release = Get-Release
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Clear-AuthorizedDemo $release
        $config = Get-Config $release
        Set-ReleasePath $release
        if ($config.agent.enabled -and (Test-Path -LiteralPath $config.agent.state)) {
            & (Get-Python $release) -m mt5.local_gold_scheduler recover --state $config.agent.state --confirm
            if ($LASTEXITCODE -ne 0) { throw 'Scheduler recovery refused.' }
        }
        if (-not (Test-Path -LiteralPath $config.environment.VSIGNAL_PLATFORM_DB -PathType Leaf)) {
            throw 'Platform database is absent; no database recovery is possible.'
        }
        & (Get-Python $release) -c 'import sqlite3,sys,pathlib; db=sqlite3.connect(pathlib.Path(sys.argv[1]).as_uri()+"?mode=ro",uri=True); result=db.execute("PRAGMA quick_check").fetchone()[0]; db.close(); assert result == "ok", result' $config.environment.VSIGNAL_PLATFORM_DB
        if ($LASTEXITCODE -ne 0) { throw 'Platform database integrity check failed.' }
        Write-Output 'Recovery checks passed. Start remains an explicit action.'
    }
    'Backup' {
        $release = Get-Release
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Clear-AuthorizedDemo $release
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $archive = Join-Path (Join-Path $Root 'backups') ("state-$stamp.zip")
        $manifest = Join-Path $State 'backup-release.txt'
        Save-Pointer $manifest (Split-Path $release -Leaf)
        Compress-Archive -Path $State -DestinationPath $archive -CompressionLevel Optimal
        (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash | Set-Content -LiteralPath ($archive + '.sha256')
        Set-PrivateAcl $archive
        Set-PrivateAcl ($archive + '.sha256')
        Write-Output "Backup: $archive"
    }
    'Rollback' {
        $release = Get-Release
        Assert-TasksStopped
        Revoke-WindowsSessions $release
        Clear-AuthorizedDemo $release
        if (-not $Backup -or -not (Test-Path -LiteralPath $Backup -PathType Leaf)) { throw 'Provide -Backup from this installer.' }
        $expected = (Get-Content -LiteralPath ($Backup + '.sha256') -Raw).Trim()
        if ((Get-FileHash -LiteralPath $Backup -Algorithm SHA256).Hash -ne $expected) { throw 'Backup checksum differs.' }
        $prior = (Get-Content -LiteralPath $Previous -Raw).Trim()
        if ($prior -notmatch '^[0-9a-f]{40}$') { throw 'Previous release pointer is invalid.' }
        $priorRelease = Join-Path $Releases $prior
        if (-not (Test-Path -LiteralPath $priorRelease -PathType Container)) { throw 'Previous release is missing.' }
        $stage = Join-Path $Root ('restore-' + [guid]::NewGuid().ToString('N'))
        Expand-Archive -LiteralPath $Backup -DestinationPath $stage
        $restored = Join-Path $stage 'state'
        if ((Get-Content -LiteralPath (Join-Path $restored 'backup-release.txt') -Raw).Trim() -ne $prior) {
            throw 'Backup belongs to a different release.'
        }
        Set-ReleasePath $priorRelease
        & (Get-Python $priorRelease) (Join-Path $priorRelease 'launcher\windows\validate_config.py') (Join-Path $restored 'settings.json')
        if ($LASTEXITCODE -ne 0) { throw 'Restored configuration refused.' }
        Assert-Gates $priorRelease
        $failed = Join-Path $Root ('failed-state-' + [guid]::NewGuid().ToString('N'))
        Move-Item -LiteralPath $State -Destination $failed
        Move-Item -LiteralPath $restored -Destination $State
        Set-PrivateAcl $State -Recursive
        Save-Pointer $Current $prior
        Write-Output "Rolled back to $prior. Stopped state kept at $failed. Start explicitly."
    }
    'RunEngine' {
        $release = Get-Release
        $config = Get-Config $release
        Set-Environment $config
        Get-Runtime $release | Out-Null
        $env:VSIGNAL_SERVICE_API_TOKEN = Read-Secret 'service-token'
        Set-EngineSecrets $release
        $log = Join-Path $State 'logs\engine.log'
        Rotate-Log $log
        Push-Location $release
        try { & (Get-Python $release) (Join-Path $release 'launcher\windows\engine_runner.py') run $State *> $log }
        finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    'RunAgent' {
        $release = Get-Release
        Clear-ManagedSecrets $release
        $config = Get-Config $release
        if (-not $config.agent.enabled) { throw 'Agent is disabled.' }
        Set-Environment $config
        Get-Runtime $release | Out-Null
        $env:VSIGNAL_AGENT_TOKEN = Read-Secret 'agent-token'
        $env:VSIGNAL_MT5_CANDLE_UAT = 'LOCAL_READ_ONLY'
        $env:VSIGNAL_MT5_ACCOUNT_UAT = 'LOCAL_READ_ONLY'
        $ready = $false
        for ($attempt=0; $attempt -lt 60; $attempt++) {
            try {
                $answer = Invoke-WebRequest -Uri 'http://127.0.0.1:8018/health' -UseBasicParsing -TimeoutSec 2
                if ($answer.StatusCode -eq 200) {
                    if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -ne 'true') { $ready = $true; break }
                    & (Get-Python $release) -c 'from app.platform.cutoff_lease import current; raise SystemExit(0 if current() else 1)'
                    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
                }
            } catch {}
            Start-Sleep -Seconds 1
        }
        if (-not $ready) { throw 'Engine or independent cutoff is unavailable.' }
        $args = @('-m','mt5.vsignal_agent','--backend',$config.agent.backend,'run',
                  '--state',$config.agent.state,'--mt5-files',$config.agent.mt5_files,
                  '--timeframe','M15','--timeframe','H1',
                  '--max-consecutive-mismatches',[string]$config.agent.bounds.max_consecutive_mismatches,
                  '--max-missed-bars',[string]$config.agent.bounds.max_missed_bars,
                  '--max-provider-calls-per-day',[string]$config.agent.bounds.max_provider_calls_per_day,
                  '--log',(Join-Path $State 'logs\agent'))
        if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -eq 'true') { $args += '--demo-bridge' }
        $log = Join-Path $State 'logs\agent-task.log'
        Rotate-Log $log
        Push-Location $release
        try { & (Get-Python $release) @args *> $log }
        finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    'RunCutoff' {
        $release = Get-Release
        Clear-ManagedSecrets $release
        $config = Get-Config $release
        if ($config.environment.VSIGNAL_WINDOWS_SESSIONS -ne 'true' -or -not $config.agent.enabled) {
            throw 'Windows session cutoff is not configured.'
        }
        Set-ReleasePath $release
        Set-Environment $config
        $log = Join-Path $State 'logs\cutoff.log'
        Rotate-Log $log
        Push-Location $release
        try { & (Get-Python $release) (Join-Path $release 'launcher\windows\cutoff_worker.py') run $State *> $log }
        finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}
