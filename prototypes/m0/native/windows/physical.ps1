#requires -Version 5.1
[CmdletBinding()]
param([switch]$Smoke, [string]$Sha256)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Write-Event($Event, $Data) {
    [ordered]@{utc=[DateTime]::UtcNow.ToString('o'); event=$Event; data=$Data} |
        ConvertTo-Json -Depth 8 -Compress
}

function Get-Baseline {
    [ordered]@{
        adapters = @(Get-NetAdapter -IncludeHidden | Sort-Object ifIndex,Name |
            Select-Object ifIndex,Name,InterfaceGuid,Status)
        addresses = @(Get-NetIPAddress | Sort-Object InterfaceIndex,IPAddress |
            Select-Object InterfaceIndex,IPAddress,PrefixLength)
        interfaces = @(Get-NetIPInterface | Sort-Object InterfaceIndex,AddressFamily |
            Select-Object InterfaceIndex,AddressFamily,InterfaceMetric,Dhcp)
        routes = @(Get-NetRoute -PolicyStore ActiveStore | Sort-Object InterfaceIndex,DestinationPrefix,NextHop |
            Select-Object InterfaceIndex,DestinationPrefix,NextHop,RouteMetric)
        dns = @(Get-DnsClientServerAddress | Sort-Object InterfaceIndex,AddressFamily |
            Select-Object InterfaceIndex,AddressFamily,ServerAddresses)
    }
}

function Test-Overlap([string]$Prefix) {
    if ($Prefix.Contains(':') -or $Prefix -eq '0.0.0.0/0') { return $false }
    $ip,$bits = $Prefix.Split('/')
    $bytes = ([ipaddress]$ip).GetAddressBytes()
    $lab = ([ipaddress]'192.0.2.248').GetAddressBytes()
    for ($i=0; $i -lt [Math]::Min(30,[int]$bits); $i++) {
        $j = $i -shr 3
        if (($bytes[$j] -bxor $lab[$j]) -band (128 -shr ($i % 8))) { return $false }
    }
    return $true
}

function Assert-Free($State) {
    foreach ($r in $State.routes) {
        if ((Test-Overlap $r.DestinationPrefix) -or (Test-Overlap "$($r.NextHop)/32")) {
            throw "Route conflict: $($r.DestinationPrefix)"
        }
    }
    foreach ($a in $State.addresses) {
        if (Test-Overlap "$($a.IPAddress)/$($a.PrefixLength)") { throw 'Address conflict' }
    }
    foreach ($d in $State.dns) {
        foreach ($s in $d.ServerAddresses) {
            if (Test-Overlap "$s/32") { throw 'DNS conflict' }
        }
    }
    foreach ($c in Get-NetTCPConnection) {
        if (Test-Overlap "$($c.RemoteAddress)/32") { throw 'TCP peer conflict' }
    }
    if (@($State.adapters | Where-Object Name -like 'mxM0-*').Count) { throw 'Existing smoke adapter' }
}

function Assert-Active($Before, $Active, $Name) {
    $nic = @($Active.adapters | Where-Object Name -eq $Name)
    if ($nic.Count -ne 1 -or $nic[0].Status -ne 'Up') { throw 'Missing active TUN' }
    $index = [int]$nic[0].ifIndex
    if ($index -le 0) { throw 'Invalid TUN index' }
    foreach ($key in $Before.Keys) {
        $field = if ($key -eq 'adapters') { 'ifIndex' } else { 'InterfaceIndex' }
        $existing = @($Active[$key] | Where-Object { $_.$field -ne $index })
        if ((ConvertTo-Json -InputObject $existing -Depth 6 -Compress) -cne
            (ConvertTo-Json -InputObject $Before[$key] -Depth 6 -Compress)) { throw "Changed $key" }
    }
    $routes = @($Active.routes | Where-Object InterfaceIndex -eq $index)
    $allowedIPv4 = '192.0.2.248/30','192.0.2.249/32','192.0.2.251/32','224.0.0.0/4','255.255.255.255/32'
    if (!($routes | Where-Object { $_.DestinationPrefix -eq '192.0.2.248/30' -and $_.NextHop -eq '0.0.0.0' }) -or
        ($routes | Where-Object {
            !(($_.NextHop -eq '0.0.0.0' -and $_.DestinationPrefix -in $allowedIPv4) -or
            ($_.NextHop -eq '::' -and ($_.DestinationPrefix -eq 'ff00::/8' -or
                 $_.DestinationPrefix -match '^fe80:[0-9a-f:]+(/64|/128)$')))
        })) { throw 'Unexpected TUN routes' }
    $addresses = @($Active.addresses | Where-Object InterfaceIndex -eq $index)
    if (!($addresses | Where-Object { $_.IPAddress -eq '192.0.2.249' -and $_.PrefixLength -eq 30 }) -or
        ($addresses | Where-Object { $_.IPAddress -ne '192.0.2.249' -and
            !([ipaddress]$_.IPAddress).IsIPv6LinkLocal })) {
        throw 'Unexpected TUN address'
    }
    foreach ($row in $Active.dns) {
        if ($row.InterfaceIndex -ne $index -or !$row.ServerAddresses) { continue }
        # Windows lists these legacy defaults on an IPv6 interface without configured servers.
        if ($row.AddressFamily -ne 23 -or
            ($row.ServerAddresses -join ',') -ne 'fec0:0:0:ffff::1,fec0:0:0:ffff::2,fec0:0:0:ffff::3') {
            throw 'Unexpected DNS on TUN'
        }
    }
    return $index
}

function New-Config($Name, $DnsPort, $EchoPort) {
@"
{
  "log":{"level":"warn"},
  "dns":{"servers":[{"type":"udp","tag":"local-test","server":"127.0.0.1","server_port":$DnsPort}],
         "final":"local-test","disable_cache":true},
  "inbounds":[{"type":"tun","interface_name":"$Name","address":["192.0.2.249/30"],
               "auto_route":false,"strict_route":false,"stack":"gvisor"}],
  "outbounds":[{"type":"direct","tag":"echo"}],
  "route":{"rules":[
    {"ip_cidr":"192.0.2.250/32","port":53,"action":"hijack-dns"},
    {"ip_cidr":"192.0.2.250/32","network":"tcp","port":8080,"action":"route",
     "outbound":"echo","override_address":"127.0.0.1","override_port":$EchoPort},
    {"action":"reject"}
  ]}
}
"@
}

function Invoke-Physical {
    if ($env:OS -ne 'Windows_NT' -or ![Environment]::Is64BitProcess -or
        $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') { throw 'Windows x64 PowerShell required' }
    $os = Get-CimInstance Win32_OperatingSystem
    $arch = @(Get-CimInstance Win32_Processor | Select-Object -ExpandProperty Architecture)
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    $admin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Event host ([ordered]@{
        os=$os.Caption; build=$os.BuildNumber; architecture=$arch; administrator=$admin
        ssh=[bool]$env:SSH_CONNECTION; session=[Diagnostics.Process]::GetCurrentProcess().SessionId
        refreshHint=@(Get-CimInstance Win32_VideoController | Select-Object CurrentRefreshRate)
    })
    if ($os.ProductType -ne 1 -or $os.Caption -notmatch 'Windows 11' -or [int]$os.BuildNumber -lt 22000 -or
        !$arch.Count -or @($arch | Where-Object { $_ -ne 9 }).Count) { throw 'Requires Windows 11 AMD64' }
    $before = Get-Baseline
    Write-Event before $before
    Assert-Free $before
    if (!$admin) { throw 'Requires an elevated administrator token' }
    Write-Event preflight 'ok'
    if (!$Smoke) { return }

    $exe = Join-Path $PSScriptRoot 'sing-box.exe'
    if ($Sha256 -notmatch '^[a-fA-F0-9]{64}$' -or (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash -ne $Sha256) {
        throw 'Provide trusted SHA256 of sing-box.exe'
    }
    $version = & $exe version
    if ($LASTEXITCODE -ne 0 -or $version[0] -ne 'sing-box version 1.12.14' -or
        !($version -match 'windows/amd64') -or !($version -match 'with_gvisor')) { throw 'Unexpected sing-box build' }
    Write-Event core @{hash=$Sha256; version=$version}
    Add-Type -Path (Join-Path $PSScriptRoot 'Physical.cs')
    $token = [guid]::NewGuid().ToString('N')
    $name = 'mxM0-' + $token.Substring(0,8)
    $config = Join-Path $PSScriptRoot "$token.json"
    $target = [SmokeTarget]::new()
    $core = $null
    try {
        $json = New-Config $name $target.DnsPort $target.EchoPort
        [IO.File]::WriteAllText($config,$json,[Text.Encoding]::ASCII)
        Write-Event config ($json | ConvertFrom-Json)
        & $exe check -c $config
        if ($LASTEXITCODE -ne 0) { throw 'Config check failed' }
        Assert-Free (Get-Baseline)
        $core = [SmokeCore]::new($exe,$config)
        Write-Event started @{pid=$core.Pid; adapter=$name; token=$token}
        for ($i=0; $i -lt 50 -and $core.Running; $i++) {
            if (Get-NetIPAddress -IPAddress '192.0.2.249' -InterfaceAlias $name -AddressState Preferred -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Milliseconds 200
        }
        if (!$core.Running) { throw 'Core exited early' }
        if ($i -ge 50) { throw 'TUN readiness timeout' }
        $active = Get-Baseline
        Write-Event active $active
        $index = Assert-Active $before $active $name
        Write-Event dnsOnTun @($active.dns | Where-Object InterfaceIndex -eq $index)
        Write-Event udp53 ($target.Query($false,'192.0.2.249',$index,'192.0.2.250',53,"udp-$token"))
        Write-Event tcp53 ($target.Query($true,'192.0.2.249',$index,'192.0.2.250',53,"tcp-$token"))
        Write-Event tcp8080 ($target.Echo('192.0.2.249',$index,'192.0.2.250',8080,$token))
        if (!$core.Running) { throw 'Core exited during probes' }
    } finally {
        try {
            if ($null -ne $core) {
                $core.Dispose()
                Write-Event stopped @{pid=$core.Pid; forced=$core.Forced; ctrlBreak=$core.ControlBreakSent
                    runningAtStop=$core.RunningAtStop; exitCode=$core.ExitCode}
            }
        } finally {
            $target.Dispose()
            try { [IO.File]::Delete($config) } catch { Write-Warning "Temporary config remains: $config" }
            $expected = ConvertTo-Json $before -Depth 6 -Compress
            for ($i=0; $i -lt 10; $i++) {
                Start-Sleep -Seconds 1
                $after = Get-Baseline
                $equal = $expected -ceq (ConvertTo-Json $after -Depth 6 -Compress)
                if ($equal) { break }
            }
            Write-Event after $after
            Write-Event recovery @{equal=$equal}
            if (!$equal) { throw 'Baseline changed. Inspect locally before retrying.' }
        }
    }
    Write-Event complete $token
}

if ($MyInvocation.InvocationName -ne '.') { Invoke-Physical }
