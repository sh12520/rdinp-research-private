$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$data = Join-Path $here 'data'
[void](New-Item -ItemType Directory -Path $data -Force)

function Find-Command([string]$name) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    return [ordered]@{ found = [bool]$command; source = if ($command) { $command.Source } else { $null } }
}

function Get-WslDistros {
    $wsl = Get-Command wsl.exe -ErrorAction SilentlyContinue
    if (-not $wsl) { return @() }
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $wsl.Source
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = [Text.Encoding]::Unicode
    $start.StandardErrorEncoding = [Text.Encoding]::Unicode
    [void]$start.ArgumentList.Add('--list')
    [void]$start.ArgumentList.Add('--quiet')
    $process = [Diagnostics.Process]::Start($start)
    $stdout = $process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    return @($stdout -split "`r?`n" | Where-Object { $_.Trim() } | ForEach-Object { $_.Trim([char]0).Trim() } | Where-Object { $_ })
}

function Invoke-WslProbe([string]$script) {
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = 'wsl.exe'
    $start.UseShellExecute = $false
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $start.StandardOutputEncoding = [Text.Encoding]::UTF8
    $start.StandardErrorEncoding = [Text.Encoding]::UTF8
    foreach ($argument in @('-u','root','--','sh','-lc',$script)) { [void]$start.ArgumentList.Add($argument) }
    $process = [Diagnostics.Process]::Start($start)
    $stdout = $process.StandardOutput.ReadToEnd().Trim()
    $process.WaitForExit()
    return [ordered]@{ exitCode=$process.ExitCode; stdout=$stdout }
}

$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$distros = @(Get-WslDistros)
$commands = [ordered]@{}
foreach ($name in @('wsl.exe','docker','podman','ip','tc','iptables','conntrack','tcpdump','tshark','dumpcap')) {
    $commands[$name] = Find-Command $name
}
$linux = [ordered]@{ probed=$false; root=$false; ipNetns=$false; tcNetem=$false; iptablesConnbytes=$false; conntrackAccounting=$false; tcpdump=$false }
if ($distros.Count -gt 0) {
    $linux.probed = $true
    $linux.root = (Invoke-WslProbe 'test "$(id -u)" = 0').exitCode -eq 0
    $linux.ipNetns = (Invoke-WslProbe 'command -v ip >/dev/null && ip netns list >/dev/null').exitCode -eq 0
    $linux.tcNetem = (Invoke-WslProbe 'command -v tc >/dev/null').exitCode -eq 0
    $linux.iptablesConnbytes = (Invoke-WslProbe 'command -v iptables >/dev/null && iptables -m connbytes -h >/dev/null 2>&1').exitCode -eq 0
    $linux.conntrackAccounting = (Invoke-WslProbe 'command -v conntrack >/dev/null && test -e /proc/sys/net/netfilter/nf_conntrack_acct').exitCode -eq 0
    $linux.tcpdump = (Invoke-WslProbe 'command -v tcpdump >/dev/null').exitCode -eq 0
}

$featureQuery = 'UNKNOWN_REQUIRES_ELEVATION'
try {
    $states = @(Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Windows-Subsystem-Linux,VirtualMachinePlatform -ErrorAction Stop | ForEach-Object { "$($_.FeatureName)=$($_.State)" })
    $featureQuery = $states -join ';'
}
catch { }

$capabilities = [ordered]@{
    wslExecutable = $commands['wsl.exe'].found
    linuxDistribution = $distros.Count -gt 0
    firmwareVirtualization = [bool]$cpu.VirtualizationFirmwareEnabled
    elevatedSession = $isAdmin
    linuxRoot = $linux.root
    docker = $commands.docker.found
    podman = $commands.podman.found
    ipNetns = $linux.ipNetns
    tcNetem = $linux.tcNetem
    iptablesConnbytes = $linux.iptablesConnbytes
    conntrackAccounting = $linux.conntrackAccounting
    tcpdump = $linux.tcpdump
}
$ready = $capabilities.linuxDistribution -and $capabilities.linuxRoot -and $capabilities.ipNetns -and $capabilities.tcNetem -and $capabilities.iptablesConnbytes -and $capabilities.conntrackAccounting -and $capabilities.tcpdump
$result = [ordered]@{
    probedAt = (Get-Date).ToString('o')
    operatingSystem = [ordered]@{ caption=$os.Caption; version=$os.Version; build=$os.BuildNumber; architecture=$os.OSArchitecture }
    processor = [ordered]@{ name=$cpu.Name; virtualizationFirmwareEnabled=[bool]$cpu.VirtualizationFirmwareEnabled; slat=[bool]$cpu.SecondLevelAddressTranslationExtensions }
    optionalFeatureQuery = $featureQuery
    wslDistributions = $distros
    commands = $commands
    linuxProbe = $linux
    capabilities = $capabilities
    environmentReady = [bool]$ready
    gate = if ($ready) { 'READY_FOR_KERNEL_BASELINE' } else { 'BLOCKED_NO_LINUX_DISTRO_VIRTUALIZATION_OR_NET_ADMIN' }
    mutationPerformed = $false
}
$result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $data 'environment-capability.json') -Encoding utf8
$result | ConvertTo-Json -Depth 8
