/* Synthetic DOM + audio API fixture: test application JS without playable audio or browser. */
const vm=require('node:vm'), fs=require('node:fs'), assert=require('node:assert/strict');
class Element {
 constructor(){this.disabled=false;this.textContent="";this.children=[];this.listeners={};}
 addEventListener(n,f){this.listeners[n]=f;}
 append(n){this.children.push(n);}
 replaceChildren(){this.children=[];}
}
const nodes=Object.fromEntries(['status','enable','stop','cues'].map(n=>[n,new Element()]));
let played=0,stopped=0,polls=0,tick=null,released=false;
const token='a'.repeat(64),lease='b'.repeat(64);
const sandbox={
 document:{getElementById:n=>nodes[n],createElement:()=>new Element()},
 location:{hash:'#'+token,pathname:'/'},history:{replaceState:(a,b,c)=>{assert.equal(c,'/');}},
 setInterval:f=>{tick=f;},queueMicrotask,encodeURIComponent,Promise,
 fetch:async(path,opts)=>{
  assert.equal(opts.headers['X-Cue-Token'],token);assert.ok(path.startsWith('/api/'));
  if(path==='/api/claim')return {ok:true,json:async()=>({lease,after:0,cues:[{name:'victory',seconds:1}]})};
  if(path.startsWith('/api/events')){
   assert.equal(opts.headers['X-Cue-Lease'],lease);polls++;
   return {ok:true,json:async()=>({after:1,missed:false,events:polls===1?[{name:'victory'}]:[]})};
  }
  if(path==='/api/audio/victory'){assert.equal(opts.headers['X-Cue-Lease'],lease);return {ok:true,arrayBuffer:async()=>new ArrayBuffer(0)};}
  if(path==='/api/release'){released=true;return {ok:true};}
  if(path==='/api/trigger')return {ok:true};
  throw new Error('unexpected request');
 },
 AudioContext:class {constructor(){this.destination={}}async resume(){}async decodeAudioData(_){return {duration:1}}createBufferSource(){return {connect(){},start(){played++;queueMicrotask(()=>this.onended());},stop(){stopped++;}};}}
};
vm.createContext(sandbox);vm.runInContext(fs.readFileSync(__dirname+'/web/app.js','utf8'),sandbox);
(async()=>{
 await nodes.enable.listeners.click();assert.equal(nodes.cues.children.length,1);assert.ok(nodes.stop.disabled===false);
 await tick();await new Promise(r=>setImmediate(r));assert.equal(played,1);
 await tick();await new Promise(r=>setImmediate(r));assert.equal(played,1);
 nodes.stop.listeners.click();await new Promise(r=>setImmediate(r));assert.ok(released);assert.equal(nodes.cues.children.length,0);
 assert.equal(nodes.enable.disabled,false);console.log("UI fixture PASS; one simulated one-shot, no actual audio");
})().catch(e=>{console.error(e);process.exitCode=1});
