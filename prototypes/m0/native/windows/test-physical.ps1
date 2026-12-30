# Offline fixture tests. No TUN, adapter commands or administrator token.
param([string]$CorePath)
. "$PSScriptRoot/physical.ps1"
foreach ($prefix in '192.0.2.249/32','192.0.2.251/32','192.0.2.248/30','192.0.2.0/24','128.0.0.0/1') {
    if (!(Test-Overlap $prefix)) { throw "Missed conflict $prefix" }
}
foreach ($prefix in '0.0.0.0/0','::/0','192.0.2.247/32','192.0.2.252/30','10.0.0.0/8') {
    if (Test-Overlap $prefix) { throw "False conflict $prefix" }
}
$before = [ordered]@{adapters=@(); addresses=@(); routes=@([pscustomobject]@{InterfaceIndex=1;DestinationPrefix='0.0.0.0/0'})}
$active = @{
    dns=@()
    adapters=@([pscustomobject]@{ifIndex=2;Name='test';Status='Up'})
    addresses=@([pscustomobject]@{InterfaceIndex=2;IPAddress='192.0.2.249';PrefixLength=30})
    routes=$before.routes+@([pscustomobject]@{InterfaceIndex=2;DestinationPrefix='192.0.2.248/30';NextHop='0.0.0.0'})
}
if ((Assert-Active $before $active test) -ne 2) { throw 'Wrong index' }
foreach ($destination in '::/0','192.0.2.1/32','2001:db8::/64') {
    $routes = $active.routes
    $active.routes += [pscustomobject]@{InterfaceIndex=2;DestinationPrefix=$destination;NextHop='::'}
    try { Assert-Active $before $active test; throw 'Accepted extra route' }
    catch { if ($_.Exception.Message -ne 'Unexpected TUN routes') { throw } }
    $active.routes = $routes
}
$defaults = 'fec0:0:0:ffff::1','fec0:0:0:ffff::2','fec0:0:0:ffff::3'
$active.dns = @([pscustomobject]@{InterfaceIndex=2;AddressFamily=23;ServerAddresses=$defaults})
if ((Assert-Active $before $active test) -ne 2) { throw 'Rejected Windows IPv6 defaults' }
foreach ($row in @(
    [pscustomobject]@{InterfaceIndex=2;AddressFamily=2;ServerAddresses=@('192.0.2.250')},
    [pscustomobject]@{InterfaceIndex=2;AddressFamily=23;ServerAddresses=$defaults+@('2001:db8::53')}
)) {
    $active.dns = @($row)
    try { Assert-Active $before $active test; throw 'Accepted extra DNS' }
    catch { if ($_.Exception.Message -ne 'Unexpected DNS on TUN') { throw } }
}

Add-Type -Path "$PSScriptRoot/Physical.cs"
$t = [SmokeTarget]::new()
$process = $null
$file = [IO.Path]::GetTempFileName()
try {
    $local = '127.0.0.1'
    $t.Query($false,$local,0,$local,$t.DnsPort,'direct')
    $t.Echo($local,0,$local,$t.EchoPort,'direct')
    $json = New-Config 'mxM0-test' $t.DnsPort $t.EchoPort
    $cfg = $json | ConvertFrom-Json
    if ($cfg.inbounds[0].auto_route -or $cfg.inbounds[0].strict_route -or
        $cfg.inbounds[0].address[0] -ne '192.0.2.249/30') { throw 'Unexpected TUN config' }
    if ($CorePath) {
        [IO.File]::WriteAllText($file,$json)
        & $CorePath check -c $file
        if ($LASTEXITCODE) { throw 'Config rejected' }
        # Only in an isolated test container, replace TUN with direct listeners.
        $cfg.inbounds = @(
            @{type='direct';listen=$local;listen_port=40553;override_address='192.0.2.250';override_port=53},
            @{type='direct';listen=$local;listen_port=48080;override_address='192.0.2.250';override_port=8080}
        )
        [IO.File]::WriteAllText($file,($cfg | ConvertTo-Json -Depth 8))
        $process = Start-Process -FilePath $CorePath -ArgumentList "run -c `"$file`"" -PassThru -NoNewWindow
        Start-Sleep -Seconds 2
        if ($process.HasExited) { throw 'Core exited' }
        $t.Query($false,$local,0,$local,40553,'udp')
        $t.Query($true,$local,0,$local,40553,'tcp')
        $t.Echo($local,0,$local,48080,'through-core')
    }
} finally {
    if ($null -ne $process -and !$process.HasExited) { $process.Kill(); $process.WaitForExit() }
    $t.Dispose()
    [IO.File]::Delete($file)
}
