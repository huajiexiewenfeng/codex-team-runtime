[CmdletBinding()]
param([string]$RuntimeRoot=(Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference='Stop'
$runtime=(Get-Item -LiteralPath $RuntimeRoot).FullName
$fixture=Join-Path $runtime ('.launcher-test-'+[Guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($fixture) | Out-Null
$owned=@()
function Read-Session {
 $records=@(Get-ChildItem -LiteralPath (Join-Path $fixture 'session') -Filter '*.json')
 if($records.Count -ne 1){throw 'Expected exactly one private session.'}
 return (Get-Content -LiteralPath $records[0].FullName -Raw | ConvertFrom-Json)
}
try {
 $manifest=Join-Path $fixture 'manifest.json'
 @{schemaVersion=1;teams=@(@{teamId='isolated-launch-test';name='Isolated launcher fixture';statePath='not-created-state.json'})} | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifest -Encoding UTF8
 $arguments=@{RuntimeRoot=$runtime;ManifestPath=$manifest;SessionDirectory=(Join-Path $fixture 'session');NoBrowser=$true}
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @arguments
 $first=Read-Session
 $owned+=@{id=$first.processId;ticks=$first.startedTicks}
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @arguments
 $second=Read-Session
 if($first.processId -ne $second.processId){throw 'Second launch did not reuse the original PID.'}
 Write-Output ('PASS two launches reused PID '+$second.processId)
 # Simulate a stale PID record. Never kill/reuse that recorded process on mismatch.
 $recordPath=@(Get-ChildItem -LiteralPath (Join-Path $fixture 'session') -Filter '*.json')[0].FullName
 $stale=Read-Session
 $stale.startedTicks='0'
 [IO.File]::WriteAllText($recordPath,($stale | ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @arguments
 $third=Read-Session
 $owned+=@{id=$third.processId;ticks=$third.startedTicks}
 if($third.processId -eq $first.processId){throw 'Stale process identity was reused.'}
 if(-not (Get-Process -Id $first.processId -ErrorAction SilentlyContinue)){throw 'An old process was unexpectedly terminated.'}
 Write-Output 'PASS stale identity safely started a new private service'
 # A foreign local listener must never receive the saved credential.
 $trapPath=Join-Path $fixture 'trap.cjs'
 $trapPort=Join-Path $fixture 'trap-port.txt'
 $trapCredential=Join-Path $fixture 'trap-credential-seen.txt'
 $js='const fs=require("node:fs"),http=require("node:http");const s=http.createServer((q,r)=>{if(q.headers.authorization)fs.writeFileSync(process.argv[3],"credential-seen");r.writeHead(302,{location:"http://127.0.0.1:9/"});r.end();});s.listen(0,"127.0.0.1",()=>fs.writeFileSync(process.argv[2],String(s.address().port)));'
 [IO.File]::WriteAllText($trapPath,$js,[Text.UTF8Encoding]::new($false))
 $node=(Get-Command node.exe -CommandType Application | Select-Object -First 1).Source
 $trap=Start-Process -FilePath $node -ArgumentList ('"'+$trapPath+'" "'+$trapPort+'" "'+$trapCredential+'"') -WindowStyle Hidden -PassThru
 $trapTicks=(Get-Process -Id $trap.Id).StartTime.ToUniversalTime().Ticks.ToString()
 $owned+=@{id=$trap.Id;ticks=$trapTicks}
 for($i=0;$i -lt 40 -and -not (Test-Path -LiteralPath $trapPort);$i++){Start-Sleep -Milliseconds 100}
 $port=[int](Get-Content -LiteralPath $trapPort -Raw)
 $foreign=Read-Session
 $foreign.processId=$trap.Id
 $foreign.startedTicks=$trapTicks
 $foreign.url='http://127.0.0.1:'+$port+'/#token='+('a'*64)
 [IO.File]::WriteAllText($recordPath,($foreign | ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @arguments
 $fourth=Read-Session
 $owned+=@{id=$fourth.processId;ticks=$fourth.startedTicks}
 if($fourth.processId -eq $trap.Id -or (Test-Path -LiteralPath $trapCredential)){throw 'Foreign listener received a credential or was reused.'}
 Write-Output 'PASS foreign listener rejected without credential disclosure'

 # Fast identity probes must avoid a deliberately slow business endpoint.
 $stubRoot=Join-Path $fixture 'stub-runtime'
 [IO.Directory]::CreateDirectory((Join-Path $stubRoot 'src')) | Out-Null
 $stubSource=@'
import {createServer} from 'node:http';
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {randomBytes} from 'node:crypto';
const manifestPath=process.argv[3],dir=dirname(manifestPath),manifest=JSON.parse(readFileSync(manifestPath,'utf8')),token=randomBytes(32).toString('hex');
const server=createServer((q,r)=>{
 if(q.headers.authorization!=='Bearer '+token){r.writeHead(401);r.end();return;}
 if(q.url==='/api/workbench/identity'){
  if(existsSync(join(dir,'fail-identity.flag'))){r.writeHead(503);r.end();return;}
  r.setHeader('Content-Type','application/json');r.end(JSON.stringify({schemaVersion:1,kind:'team-workbench-identity',teamIds:manifest.teams.map(t=>t.teamId)}));return;
 }
 writeFileSync(join(dir,'business-read-seen.txt'),'unexpected-business-read');setTimeout(()=>{r.end(JSON.stringify({teams:manifest.teams.map(t=>({id:t.teamId}))}));},6500);
});
server.listen(0,'127.0.0.1',()=>{writeFileSync(join(dir,'last-stub-pid.txt'),String(process.pid));console.log(JSON.stringify('http://127.0.0.1:'+server.address().port+'/#token='+token));});

'@
 [IO.File]::WriteAllText((Join-Path $stubRoot 'src\cli.mjs'),$stubSource,[Text.UTF8Encoding]::new($false))
 $stubArgs=@{RuntimeRoot=$stubRoot;ManifestPath=$manifest;SessionDirectory=(Join-Path $fixture 'stub-session');NoBrowser=$true}
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @stubArgs
 $stubRecordPath=@(Get-ChildItem -LiteralPath $stubArgs.SessionDirectory -Filter '*.json')[0].FullName
 $stubFirst=Get-Content -LiteralPath $stubRecordPath -Raw | ConvertFrom-Json
 $owned+=@{id=$stubFirst.processId;ticks=$stubFirst.startedTicks}
 & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @stubArgs
 $stubSecond=Get-Content -LiteralPath $stubRecordPath -Raw | ConvertFrom-Json
 if($stubFirst.processId -ne $stubSecond.processId -or (Test-Path -LiteralPath (Join-Path $fixture 'business-read-seen.txt'))){throw 'Identity probing triggered business reads or did not reuse the process.'}
 Write-Output 'PASS lightweight identity reused a JSON-string CLI service without business reads'
 # Valid process + transient failed probe must not launch another process.
 $failFlag=Join-Path $fixture 'fail-identity.flag'
 [IO.File]::WriteAllText($failFlag,'fail')
 $beforeLogs=@(Get-ChildItem -LiteralPath $stubArgs.SessionDirectory -Filter '*.stdout.log').Count
 for($attempt=0;$attempt -lt 2;$attempt++){
  $rejected=$false
  try { & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @stubArgs } catch { $rejected=$true }
  if(-not $rejected){throw 'Unavailable probe unexpectedly succeeded.'}
 }
 $afterLogs=@(Get-ChildItem -LiteralPath $stubArgs.SessionDirectory -Filter '*.stdout.log').Count
 if($beforeLogs -ne $afterLogs -or -not (Get-Process -Id $stubFirst.processId -ErrorAction SilentlyContinue)){throw 'Transient probe failure spawned or killed a process.'}
 Write-Output 'PASS transient probe failure did not create duplicate background processes'
 # A failed first launch must clean up only that new, still-identical child.
 $failedArgs=@{RuntimeRoot=$stubRoot;ManifestPath=$manifest;SessionDirectory=(Join-Path $fixture 'failed-start-session');NoBrowser=$true}
 $newLaunchRejected=$false
 try { & (Join-Path $PSScriptRoot 'Open-TeamWorkbench.ps1') @failedArgs } catch { $newLaunchRejected=$true }
 if(-not $newLaunchRejected){throw 'Failed first-launch probe unexpectedly succeeded.'}
 $failedProcessId=[int](Get-Content -LiteralPath (Join-Path $fixture 'last-stub-pid.txt') -Raw)
 if(Get-Process -Id $failedProcessId -ErrorAction SilentlyContinue){throw 'Failed first launch left an orphan child.'}
 if(-not (Get-Process -Id $stubFirst.processId -ErrorAction SilentlyContinue)){throw 'Failed first launch terminated the previously existing process.'}
 Write-Output 'PASS failed first launch cleaned only its own verified child'

} finally {
 foreach($entry in $owned){
  $p=Get-Process -Id $entry.id -ErrorAction SilentlyContinue
  if($p -and $p.StartTime.ToUniversalTime().Ticks.ToString() -eq $entry.ticks){Stop-Process -Id $entry.id -Force}
 }
 $resolved=[IO.Path]::GetFullPath($fixture)
 if($resolved.StartsWith($runtime.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase) -and (Split-Path -Leaf $resolved) -match '^\.launcher-test-[a-f0-9]{32}$'){
  Remove-Item -LiteralPath $resolved -Recurse -Force
 }
}
