[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$RuntimeRoot,
 [Parameter(Mandatory=$true)][string]$ManifestPath,
 [string]$SessionDirectory = (Join-Path $env:LOCALAPPDATA 'TeamWorkbench\sessions'),
 [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($env:OS -ne 'Windows_NT') { throw 'Windows is required.' }
Add-Type -AssemblyName System.Net.Http
if (-not ('WorkbenchLaunchNative' -as [type])) {
 Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class WorkbenchLaunchNative {
 [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
 [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
 [DllImport("ntdll.dll")] static extern int NtQueryInformationProcess(IntPtr h, int kind, IntPtr b, int size, out int needed);
 [DllImport("shell32.dll", CharSet=CharSet.Unicode)] static extern IntPtr CommandLineToArgvW(string cmd, out int count);
 [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr p);
 [DllImport("iphlpapi.dll")] static extern uint GetExtendedTcpTable(IntPtr table, ref int size, bool order, int af, int cls, uint reserved);
 public static string[] Arguments(int pid) {
  IntPtr h=OpenProcess(0x1000,false,pid); if(h==IntPtr.Zero)throw new Exception("Process identity unavailable");
  IntPtr b=IntPtr.Zero, argv=IntPtr.Zero;
  try {
   int n; NtQueryInformationProcess(h,60,IntPtr.Zero,0,out n);if(n<=0||n>1048576)throw new Exception("Command line unavailable");
   b=Marshal.AllocHGlobal(n);if(NtQueryInformationProcess(h,60,b,n,out n)!=0)throw new Exception("Command line unavailable");
   int len=(ushort)Marshal.ReadInt16(b);IntPtr text=Marshal.ReadIntPtr(b,IntPtr.Size==8?8:4);
   string cmd=Marshal.PtrToStringUni(text,len/2);int count;argv=CommandLineToArgvW(cmd,out count);if(argv==IntPtr.Zero)throw new Exception("Command line unavailable");
   var result=new string[count];for(int i=0;i<count;i++)result[i]=Marshal.PtrToStringUni(Marshal.ReadIntPtr(argv,i*IntPtr.Size));return result;
  }finally{if(argv!=IntPtr.Zero)LocalFree(argv);if(b!=IntPtr.Zero)Marshal.FreeHGlobal(b);CloseHandle(h);}
 }
 public static bool OwnsLoopbackPort(int pid, int port) {
  int size=0;GetExtendedTcpTable(IntPtr.Zero,ref size,false,2,5,0);if(size<4||size>16777216)return false;
  IntPtr b=Marshal.AllocHGlobal(size);try {
   if(GetExtendedTcpTable(b,ref size,false,2,5,0)!=0)return false;
   int count=Marshal.ReadInt32(b);if(count<0||4L+24L*count>size)return false;
   for(int i=0;i<count;i++){int offset=4+24*i;int state=Marshal.ReadInt32(b,offset),address=Marshal.ReadInt32(b,offset+4),owner=Marshal.ReadInt32(b,offset+20);int p=Marshal.ReadByte(b,offset+8)*256+Marshal.ReadByte(b,offset+9);
    if(state==2&&address==16777343&&owner==pid&&p==port)return true;
   }return false;
  }finally{Marshal.FreeHGlobal(b);}
 }
}
'@
}
function Full-ExistingPath([string]$Value) { return (Get-Item -LiteralPath $Value -Force).FullName }
function Hash-Text([string]$Value) {
 $h=[Security.Cryptography.SHA256]::Create()
 try { return ([BitConverter]::ToString($h.ComputeHash([Text.Encoding]::UTF8.GetBytes($Value)))).Replace('-','').ToLowerInvariant() } finally { $h.Dispose() }
}
function Reject-Redirect([string]$Value) {
 $p=Get-Item -LiteralPath $Value -Force
 while ($null -ne $p) {
  if (($p.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Redirected paths are not accepted.' }
  $p=$p.Parent
 }
}
$runtime=Full-ExistingPath $RuntimeRoot
$manifest=Full-ExistingPath $ManifestPath
$cli=Full-ExistingPath (Join-Path $runtime 'src\cli.mjs')
Reject-Redirect $runtime
Reject-Redirect (Split-Path -Parent $manifest)
if (((Get-Item -LiteralPath $manifest).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Redirected manifest rejected.' }
$manifestHash=(Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash
$cliHash=(Get-FileHash -LiteralPath $cli -Algorithm SHA256).Hash
$manifestData=Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json
$teamIds=@($manifestData.teams | ForEach-Object { $_.teamId } | Sort-Object)
if ($manifestData.schemaVersion -ne 1 -or $teamIds.Count -lt 1) { throw 'Invalid workbench manifest.' }
$node=(Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
$session=[IO.Path]::GetFullPath($SessionDirectory)
$profileRoot=[IO.Path]::GetFullPath([Environment]::GetFolderPath('UserProfile')).TrimEnd('\')+'\'
if (-not $session.StartsWith($profileRoot,[StringComparison]::OrdinalIgnoreCase)) { throw 'SessionDirectory must be inside the current user profile.' }
[IO.Directory]::CreateDirectory($session) | Out-Null
Reject-Redirect $session
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$acl=New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true,$false)
$acl.SetOwner($identity.User)
$inherit=[Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($identity.User,'FullControl',$inherit,'None','Allow')))
$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier('S-1-5-18')),'FullControl',$inherit,'None','Allow')))
$directoryInfo=[IO.DirectoryInfo]::new($session)
if ('System.IO.FileSystemAclExtensions' -as [type]) { [IO.FileSystemAclExtensions]::SetAccessControl($directoryInfo,$acl) } else { $directoryInfo.SetAccessControl($acl) }
$key=Hash-Text ($identity.User.Value+'|'+$runtime.ToLowerInvariant()+'|'+$manifest.ToLowerInvariant())
$recordPath=Join-Path $session ($key+'.json')
$mutex=New-Object Threading.Mutex($false,('Local\TeamWorkbench-'+$key))
$held=$false
function Get-Identity([int]$ProcessId) {
 $p=Get-Process -Id $ProcessId -ErrorAction Stop
 return @{processId=$ProcessId; startedTicks=$p.StartTime.ToUniversalTime().Ticks.ToString(); executable=$p.MainModule.FileName}
}
function Verify-Identity($Record) {
 try {
  if ($Record.schemaVersion -ne 1 -or $Record.runtimeRoot -ne $runtime -or $Record.manifestPath -ne $manifest -or $Record.manifestSha256 -ne $manifestHash -or $Record.cliSha256 -ne $cliHash) { return $false }
  $current=Get-Identity ([int]$Record.processId)
  if ($current.startedTicks -ne $Record.startedTicks -or $current.executable -ne $node -or $Record.executable -ne $node) { return $false }
  $arguments=[WorkbenchLaunchNative]::Arguments([int]$Record.processId)
  if ($arguments.Count -ne 6 -or $arguments[0] -ne $node -or $arguments[1] -ne $cli -or $arguments[2] -ne 'workbench-serve' -or $arguments[3] -ne $manifest -or $arguments[4] -ne '--port' -or $arguments[5] -ne '0') { return $false }
  return $true
 } catch { return $false }
}
function Parse-LocalUrl([string]$Value) {
 if ($Value -notmatch '^http://127\.0\.0\.1:([1-9][0-9]{0,4})/#token=([a-f0-9]{64})$') { return $null }
 $portNumber=[int]$Matches[1]
 if ($portNumber -gt 65535) { return $null }
 return @{origin=('http://127.0.0.1:'+$portNumber);port=$portNumber;token=$Matches[2]}
}
function Verify-Service($Record) {
 if (-not (Verify-Identity $Record)) { return $false }
 $local=Parse-LocalUrl $Record.url
 if ($null -eq $local -or -not [WorkbenchLaunchNative]::OwnsLoopbackPort([int]$Record.processId,$local.port)) { return $false }
 $handler=New-Object Net.Http.HttpClientHandler
 $handler.AllowAutoRedirect=$false
 $handler.UseProxy=$false
 $client=New-Object Net.Http.HttpClient($handler)
 $client.Timeout=[TimeSpan]::FromSeconds(5)
 try {
  # Reject unauthenticated endpoints before sending any credential.
  $probe=$client.GetAsync($local.origin+'/api/workbench/identity').GetAwaiter().GetResult()
  try { if ([int]$probe.StatusCode -ne 401) { return $false } } finally { $probe.Dispose() }
  if (-not (Verify-Identity $Record) -or -not [WorkbenchLaunchNative]::OwnsLoopbackPort([int]$Record.processId,$local.port)) { return $false }
  $request=New-Object Net.Http.HttpRequestMessage([Net.Http.HttpMethod]::Get,($local.origin+'/api/workbench/identity'))
  $request.Headers.Authorization=New-Object Net.Http.Headers.AuthenticationHeaderValue('Bearer',$local.token)
  try {
   $response=$client.SendAsync($request).GetAwaiter().GetResult()
   try {
    if ([int]$response.StatusCode -ne 200) { return $false }
    $body=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if ($body.Length -gt 65536) { return $false }
    $view=$body | ConvertFrom-Json
    if ($view.schemaVersion -ne 1 -or $null -eq $view.teamIds) { return $false }
    $actual=@($view.teamIds | Sort-Object)
    return ($actual.Count -eq $teamIds.Count -and (($actual -join ',') -eq ($teamIds -join ',')))
   } finally { $response.Dispose() }
  } finally { $request.Dispose() }
 } catch { return $false } finally { $client.Dispose();$handler.Dispose() }
}
$spawnedRecord=$null
$launchCommitted=$false
try {
 try { $held=$mutex.WaitOne(30000) } catch [Threading.AbandonedMutexException] { $held=$true }
 if (-not $held) { throw 'Another workbench launch is in progress.' }
 $record=$null
 if (Test-Path -LiteralPath $recordPath) {
  Reject-Redirect (Split-Path -Parent $recordPath)
  if (((Get-Item -LiteralPath $recordPath).Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Redirected session record rejected.' }
  $saved=$null
  try { if ((Get-Item -LiteralPath $recordPath).Length -le 65536) { $saved=Get-Content -LiteralPath $recordPath -Raw | ConvertFrom-Json } } catch { }
  if ($null -ne $saved -and (Verify-Identity $saved)) {
   if (-not (Verify-Service $saved)) { throw 'Existing workbench process identity is valid but its authenticated probe is unavailable. No new process was started; retry later.' }
   $record=$saved
  }
 }
 if ($null -eq $record) {
  $launchId=[Guid]::NewGuid().ToString('N')
  $stdout=Join-Path $session ($key+'-'+$launchId+'.stdout.log')
  $stderr=Join-Path $session ($key+'-'+$launchId+'.stderr.log')
  $argText='"'+$cli+'" workbench-serve "'+$manifest+'" --port 0'
  $child=Start-Process -FilePath $node -ArgumentList $argText -WorkingDirectory $runtime -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
  $childIdentity=Get-Identity $child.Id
  $spawnedRecord=[ordered]@{schemaVersion=1;runtimeRoot=$runtime;manifestPath=$manifest;manifestSha256=$manifestHash;cliSha256=$cliHash;processId=$child.Id;startedTicks=$childIdentity.startedTicks;executable=$node;url=$null}
  $startupDeadline=[DateTime]::UtcNow.AddSeconds(20)
  $startupProbes=0
  for ($attempt=0;$attempt -lt 80 -and [DateTime]::UtcNow -lt $startupDeadline;$attempt++) {
   if ($child.HasExited) { throw 'Workbench process exited during startup; inspect the private session diagnostics.' }
   $text=''
   try { if ((Get-Item -LiteralPath $stdout).Length -le 65536) { $text=Get-Content -LiteralPath $stdout -Raw } } catch { }
   foreach ($line in @($text -split '\r?\n')) {
    $value=$line.Trim()
    # CLI implementations may print a raw URL or a JSON string.
    if ($value.StartsWith('"')) { try { $decoded=$value | ConvertFrom-Json;if ($decoded -is [string]) { $value=$decoded } } catch { continue } }
    if ($null -eq (Parse-LocalUrl $value)) { continue }
    $candidate=[ordered]@{schemaVersion=1;runtimeRoot=$runtime;manifestPath=$manifest;manifestSha256=$manifestHash;cliSha256=$cliHash;processId=$child.Id;startedTicks=$childIdentity.startedTicks;executable=$node;url=$value}
    if (Verify-Service $candidate) { $record=$candidate;break }
    $startupProbes++
    if ($startupProbes -ge 3) { throw 'New workbench authenticated identity probe failed.' }
   }
   if ($null -ne $record) { break }
   Start-Sleep -Milliseconds 250
  }
  if ($null -eq $record) { throw 'Workbench startup identity/authentication could not be verified.' }
  $tempRecord=Join-Path $session ($key+'-'+$launchId+'.tmp')
  [IO.File]::WriteAllText($tempRecord,($record | ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
  Move-Item -LiteralPath $tempRecord -Destination $recordPath -Force
  $launchCommitted=$true
 }
 if (-not $NoBrowser) { Start-Process -FilePath $record.url | Out-Null }
 Write-Output ('Workbench ready (local only), PID '+$record.processId+'.')
 } catch {
 # Only a process created in this invocation, still matching its exact identity,
 # may be cleaned up. Existing/stale/foreign processes are never terminated.
 if ($null -ne $spawnedRecord -and -not $launchCommitted -and (Verify-Identity $spawnedRecord)) {
  Stop-Process -Id ([int]$spawnedRecord.processId) -Force -ErrorAction SilentlyContinue
 }
 throw
} finally {
 if ($held) { $mutex.ReleaseMutex() }
 $mutex.Dispose()
}
