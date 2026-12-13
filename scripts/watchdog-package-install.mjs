// Independent version package/install/rollback. Never reads/writes team ledgers.
import {readFile,writeFile,readdir,mkdir,lstat,rename,stat} from 'node:fs/promises';import {join,resolve,dirname,relative,isAbsolute} from 'node:path';import {createHash} from 'node:crypto';import {fileURLToPath,pathToFileURL} from 'node:url';import {execFile} from 'node:child_process';import {promisify} from 'node:util';
const exec=promisify(execFile),sha=x=>createHash('sha256').update(x).digest('hex'),need=(v,s)=>{if(!v)throw new Error(s);};
const safe=p=>typeof p==='string'&&!isAbsolute(p)&&!p.includes('\\')&&p.split('/').every(x=>x&&x!=='.'&&x!=='..'&&!x.includes(':'));
async function exists(p){try{return await lstat(p);}catch(e){if(e.code==='ENOENT')return null;throw e;}}
async function list(root,sub=''){const out=[];for(const e of await readdir(join(root,sub),{withFileTypes:true})){need(!e.isSymbolicLink(),'Symlink rejected');const p=join(sub,e.name);if(e.isDirectory())out.push(...await list(root,p));else{need(e.isFile(),'Special file rejected');out.push(p.replaceAll('\\','/'));}}return out.sort();}
async function rows(root,files){return Promise.all(files.map(async path=>{const b=await readFile(join(root,path));return {path,sha256:sha(b),bytes:b.length};}));}
async function newFile(p,bytes){await mkdir(dirname(p),{recursive:true});await writeFile(p,bytes,{flag:'wx'});}
async function checkRows(root,files,exact=false){for(const f of files){need(safe(f.path),'Unsafe package path');need(sha(await readFile(join(root,f.path)))===f.sha256,'File drift '+f.path);}if(exact)need(JSON.stringify(await list(root))===JSON.stringify(files.map(f=>f.path).sort()),'Unexpected extra files');}
// Include local module dependencies without treating helper modules as test entry points.
async function testDependencies(root,entries){
 const found=new Set(entries),pending=[...entries];
 while(pending.length){const path=pending.pop(),text=await readFile(join(root,path),'utf8');
  for(const match of text.matchAll(/(?:\bfrom\s*|\bimport\s*(?:\(\s*)?)(['"])(\.{1,2}\/[^'"]+)\1/g)){
   const dependency=relative(root,resolve(dirname(join(root,path)),match[2])).replaceAll('\\','/');
   need(safe(dependency),'Unsafe test dependency '+match[2]);
   if(!found.has(dependency)){found.add(dependency);pending.push(dependency);}
  }
 }
 return [...found];
}
async function packageLayout(sourceRoot,homeRoot){
 const testFiles=(await list(join(sourceRoot,'test'))).filter(p=>/^watchdog.*\.test\.mjs$/.test(p)).map(p=>'test/'+p);
 const files=[...new Set([...(await list(join(sourceRoot,'src'))).map(p=>'src/'+p),'package.json','scripts/watchdog-package-install.mjs',...(await list(join(sourceRoot,'scripts'))).filter(p=>/^watchdog-login-/.test(p)).map(p=>'scripts/'+p),...(await list(join(sourceRoot,'test'))).filter(p=>/^watchdog-login-.*\.ps1$/.test(p)).map(p=>'test/'+p),...testFiles,...await testDependencies(sourceRoot,testFiles.filter(p=>p!=='test/watchdog-install.test.mjs')),...(await list(join(sourceRoot,'docs'))).filter(p=>/^watchdog.*\.md$/.test(p)&&!p.includes('host-validation')).map(p=>'docs/'+p)])].sort();
 const runtimeFiles=await rows(sourceRoot,files),contentSha256=sha(JSON.stringify(runtimeFiles)),runtimeRoot=join(homeRoot,'runtimes/watchdog','watchdog-prod-20261116-'+contentSha256.slice(0,12)),controlRoot=join(homeRoot,'runtimes/watchdog/control-production');
 return {runtimeFiles,contentSha256,runtimeRoot,controlRoot,testFiles};
}
export async function prepareWatchdogPackage({sourceRoot,packageRoot,homeRoot,agentSkillRoot}){
 sourceRoot=resolve(sourceRoot);packageRoot=resolve(packageRoot);homeRoot=resolve(homeRoot);agentSkillRoot=resolve(agentSkillRoot);
 const {runtimeFiles,contentSha256,runtimeRoot,controlRoot,testFiles}=await packageLayout(sourceRoot,homeRoot);
 await mkdir(packageRoot);
 need(!await exists(runtimeRoot),'Version already exists; do not overwrite');const receiptPath=join(packageRoot,'install-receipt.json'),targets=[join(homeRoot,'skills/watchdog'),join(agentSkillRoot,'watchdog')],before=[];
 for(const target of targets){const s=await exists(target);need(!s||s.isDirectory()&&!s.isSymbolicLink(),'Unsafe prior Skill root');before.push({target,exists:!!s,files:s?await rows(target,await list(target)):[],backupPath:join(packageRoot,'before',String(before.length))});}
 for(const f of runtimeFiles)await newFile(join(packageRoot,'payload/runtime',f.path),await readFile(join(sourceRoot,f.path)));
 const skillFiles=[];for(const path of await list(join(sourceRoot,'skills/watchdog'))){let b=await readFile(join(sourceRoot,'skills/watchdog',path));if(path==='SKILL.md')b=Buffer.from(b.toString().replaceAll('../../docs/',runtimeRoot.replaceAll('\\','/')+'/docs/'));await newFile(join(packageRoot,'payload/skill',path),b);skillFiles.push({path,sha256:sha(b),bytes:b.length});}
 const info=Buffer.from(JSON.stringify({schemaVersion:1,runtimeRoot,manifestPath:join(runtimeRoot,'INSTALL-MANIFEST.json'),receiptPath,nodeExecutable:process.execPath,controlRoot,deploymentSelected:false,serviceStarted:false},null,2)+'\n');await newFile(join(packageRoot,'payload/skill/runtime-root.json'),info);skillFiles.push({path:'runtime-root.json',sha256:sha(info),bytes:info.length});
 const installer=await readFile(fileURLToPath(import.meta.url));await newFile(join(packageRoot,'install.mjs'),installer);
 const manifest={schemaVersion:'watchdog-independent-production-package/v1',createdAt:new Date().toISOString(),sourceRoot,homeRoot,agentSkillRoot,contentSha256,runtimeRoot,controlRoot,runtimeFiles,skillFiles,before,installerSha256:sha(installer),tests:testFiles.filter(p=>p!=='test/watchdog-install.test.mjs'),businessStateIncluded:false,autostartIncluded:false,mcpConfigurationIncluded:false};
 const bytes=Buffer.from(JSON.stringify(manifest,null,2)+'\n');await newFile(join(packageRoot,'manifest.json'),bytes);const manifestSha256=sha(bytes);await newFile(join(packageRoot,'SHA256SUMS'),`${manifestSha256}  manifest.json\n${manifest.installerSha256}  install.mjs\n`+runtimeFiles.map(f=>`${f.sha256}  payload/runtime/${f.path}`).join('\n')+'\n'+skillFiles.map(f=>`${f.sha256}  payload/skill/${f.path}`).join('\n')+'\n');return {packageRoot,manifestSha256,runtimeRoot,controlRoot,skillTargets:targets,files:runtimeFiles.length,preparedOnly:true};
}
async function context(packageRoot,expected){packageRoot=resolve(packageRoot);const bytes=await readFile(join(packageRoot,'manifest.json'));need(sha(bytes)===expected,'Pinned manifest hash mismatch');const m=JSON.parse(bytes);need(m.schemaVersion==='watchdog-independent-production-package/v1','Wrong package');need(sha(await readFile(join(packageRoot,'install.mjs')))===m.installerSha256,'Installer hash drift');need(resolve(m.runtimeRoot)===resolve(join(m.homeRoot,'runtimes/watchdog','watchdog-prod-20261116-'+m.contentSha256.slice(0,12))),'Wrong version target');need(JSON.stringify(m.before.map(x=>resolve(x.target)))===JSON.stringify([resolve(join(m.homeRoot,'skills/watchdog')),resolve(join(m.agentSkillRoot,'watchdog'))]),'Wrong Skill targets');await checkRows(join(packageRoot,'payload/runtime'),m.runtimeFiles,true);await checkRows(join(packageRoot,'payload/skill'),m.skillFiles,true);return {packageRoot,m,expected,receiptPath:join(packageRoot,'install-receipt.json')};}
export async function installWatchdogPackage(packageRoot,expected){const c=await context(packageRoot,expected),{m}=c;need(!await exists(m.runtimeRoot),'New bundle target already exists; preserve it');
 for(const b of m.before){need(!!await exists(b.target)===b.exists,'Skill existence drift');if(b.exists)await checkRows(b.target,b.files,true);}
 for(const f of m.runtimeFiles)need(sha(await readFile(join(m.sourceRoot,f.path)))===f.sha256,'Source changed after package preparation');
 const configPath=join(m.homeRoot,'config.toml'),config=await exists(configPath)?sha(await readFile(configPath)):null;
 const receipt={status:'preparing',manifestSha256:expected,runtimeRoot:m.runtimeRoot,controlRoot:m.controlRoot,skillTargets:m.before.map(b=>b.target),serviceStarted:false,teamRegistered:false,globalMcpChanged:false};const journal=()=>writeFile(c.receiptPath,JSON.stringify(receipt,null,2)+'\n');await journal();
 await mkdir(dirname(m.runtimeRoot),{recursive:true});await mkdir(m.runtimeRoot);for(const f of m.runtimeFiles)await newFile(join(m.runtimeRoot,f.path),await readFile(join(c.packageRoot,'payload/runtime',f.path)));await newFile(join(m.runtimeRoot,'INSTALL-MANIFEST.json'),await readFile(join(c.packageRoot,'manifest.json')));await checkRows(m.runtimeRoot,m.runtimeFiles);
 const testEnv={...process.env};delete testEnv.NODE_TEST_CONTEXT;
 const runTests=()=>exec(process.execPath,['--experimental-test-isolation=none','--test','--test-reporter=tap',...m.tests],{cwd:m.runtimeRoot,env:testEnv,encoding:'utf8',windowsHide:true,shell:false,timeout:60000,maxBuffer:2097152});
 let test;try{test=await runTests();}catch(error){await writeFile(join(c.packageRoot,'installed-tests.log'),(error.stdout??'')+'\n'+(error.stderr??''));throw error;}
 await writeFile(join(c.packageRoot,'installed-tests.log'),test.stdout+'\n'+test.stderr);need(/# fail 0\b/.test(test.stdout),'Installed tests failed');
 receipt.status='activating-skills';await journal();for(const b of m.before){if(b.exists){await checkRows(b.target,b.files,true);await mkdir(dirname(b.backupPath),{recursive:true});await rename(b.target,b.backupPath);}await mkdir(b.target);for(const f of m.skillFiles)await newFile(join(b.target,f.path),await readFile(join(c.packageRoot,'payload/skill',f.path)));await checkRows(b.target,m.skillFiles,true);}
 for(const b of m.before)await checkRows(b.target,m.skillFiles,true);await checkRows(m.runtimeRoot,m.runtimeFiles);need(config===(await exists(configPath)?sha(await readFile(configPath)):null),'Global config drift');receipt.status='installed-offline-verified';receipt.tests={passed:Number(/# pass (\d+)/.exec(test.stdout)?.[1]),failed:0,files:m.tests,log:join(c.packageRoot,'installed-tests.log')};receipt.finishedAt=new Date().toISOString();await journal();return receipt;
}
export async function ensureWatchdogPackage({sourceRoot,packageRoot,homeRoot,agentSkillRoot}){
 const {runtimeRoot,runtimeFiles,contentSha256}=await packageLayout(sourceRoot,homeRoot);
 if(!await exists(runtimeRoot)){
  const prepared=await prepareWatchdogPackage({sourceRoot,packageRoot,homeRoot,agentSkillRoot});
  return installWatchdogPackage(prepared.packageRoot,prepared.manifestSha256);
 }
 const manifestBytes=await readFile(join(runtimeRoot,'INSTALL-MANIFEST.json'));
 const manifest=JSON.parse(manifestBytes);
 const targets=[join(homeRoot,'skills/watchdog'),join(agentSkillRoot,'watchdog')];
 need(manifest.runtimeRoot===runtimeRoot&&manifest.contentSha256===contentSha256&&JSON.stringify(manifest.runtimeFiles)===JSON.stringify(runtimeFiles),'Installed Watchdog manifest drift');
 await checkRows(runtimeRoot,runtimeFiles);
 for(const target of targets){
  await checkRows(target,manifest.skillFiles,true);
  const info=JSON.parse(await readFile(join(target,'runtime-root.json'),'utf8'));
  need(info.runtimeRoot===runtimeRoot,'Watchdog skill points to a different version');
  const receipt=JSON.parse(await readFile(info.receiptPath,'utf8'));
  need(receipt.status==='installed-offline-verified'&&receipt.runtimeRoot===runtimeRoot&&receipt.manifestSha256===sha(manifestBytes),'Watchdog installation receipt mismatch');
 }
 return {status:'already-installed-verified',runtimeRoot};
}
export async function rollbackWatchdogPackage(packageRoot,expected){const c=await context(packageRoot,expected),{m}=c;need(!await exists(join(m.controlRoot,'service.lock')),'Stop this background service normally before code rollback; do not delete its lease');await checkRows(m.runtimeRoot,m.runtimeFiles);for(const b of m.before){await checkRows(b.target,m.skillFiles,true);if(b.exists)await checkRows(b.backupPath,b.files,true);}
 for(const [i,b] of m.before.entries()){const archive=join(c.packageRoot,'rolled-back-skill-'+i);need(!await exists(archive),'Rollback archive exists');await rename(b.target,archive);if(b.exists)await rename(b.backupPath,b.target);}return {status:'skill-entry-code-rollback',runtimeRetained:m.runtimeRoot,previousBundleRetained:true,monitoringRestored:false,newSidecarsRetained:true,businessStateRestored:false,note:'Prior bundle was installed but not running; do not load new sidecar schema with old runtime'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href){const [action,packageRoot,expected,flag]=process.argv.slice(2);try{need(['install','rollback'].includes(action)&&flag==='--apply-authorized','Usage install.mjs install|rollback <package-root> <pinned-sha256> --apply-authorized');console.log(JSON.stringify(await(action==='install'?installWatchdogPackage:rollbackWatchdogPackage)(packageRoot,expected),null,2));}catch(e){console.error(JSON.stringify({status:'error',message:e.message,effects:'inspect installation receipt; business data never restored'}));process.exitCode=1;}}
