import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {atomicWrite,initialize,transact} from '../src/store.mjs';
import {demoState} from '../src/demo.mjs';

const skip=!['darwin','linux'].includes(process.platform);
const mode=async p=>(await fs.lstat(p)).mode & 0o777;
for(const mask of [0o022,0o077]){
 test('state replacement under umask '+mask.toString(8),{skip},async t=>{
  const dir=await fs.mkdtemp(join(tmpdir(),'state-mode-'));
  const old=process.umask(mask);
  t.after(async()=>{process.umask(old);await fs.rm(dir,{recursive:true,force:true});});
  const state=demoState(), normal=0o666 & ~mask;
  const event={id:'private-report',type:'reports',actor:'manager',at:state.updatedAt,
   source:{kind:'fixture',ref:'mode'},enabled:false};
  for(const name of ['state.json','custom-team.json']){
   const p=join(dir,name);
   await initialize(p,state);
   assert.equal(await mode(p),normal);
   await fs.chmod(p,0o600);
   await transact(p,state.version,event);
   assert.equal(await mode(p),0o600,name+' widened');
   assert.equal(JSON.parse(await fs.readFile(p)).version,state.version+1);
  }
  const p=join(dir,'state.json'), bytes=JSON.stringify(state);
  for(const bits of [0o400,0o200,0o000,0o644,0o660]){
   await fs.chmod(p,bits);
   await atomicWrite(p,bytes);
   assert.equal(await mode(p),bits & 0o077 ? normal : bits);
  }
  const q=join(dir,'ledger.json');
  await fs.writeFile(q,'{}',{mode:0o600});
  await atomicWrite(q,'{}');
  assert.equal(await mode(q),normal);
  const link=join(dir,'link');
  await fs.symlink(q,link);
  await atomicWrite(link,bytes);
  assert.equal(await mode(link),normal);
  assert.equal(await fs.readFile(q,'utf8'),'{}');
  await fs.unlink(link);
  await fs.chmod(p,0o600);
  await assert.rejects(atomicWrite(p,'bad',true),{code:'EEXIST'});
  let done=false, reads=0;
  await Promise.all([(async()=>{
   try {for(let i=0;i<16;i++)await atomicWrite(p,i%2?bytes:JSON.stringify(state,null,2));}
   finally {done=true;}
  })(),(async()=>{
   do {
    const f=await fs.open(p,'r');
    try {
     assert.equal((await f.stat()).mode & 0o777,0o600);
     assert.deepEqual(JSON.parse(await f.readFile()),state);
     reads++;
    } finally {await f.close();}
   } while(!done);
  })()]);
  assert.ok(reads>0);
  assert.deepEqual((await fs.readdir(dir)).sort(),['custom-team.json','ledger.json','state.json']);
 });
}
