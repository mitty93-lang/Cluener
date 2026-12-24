"use strict";
const status = document.getElementById("status");
const enable = document.getElementById("enable");
const stop = document.getElementById("stop");
const area = document.getElementById("cues");
const token = location.hash.slice(1);
history.replaceState(null,"",location.pathname);
let lease = null, cursor = 0, audio = null, playing = null, generation = 0, pending = [], polling = false, draining = false;
const validToken = /^[0-9a-f]{64}$/.test(token);
if (!validToken) enable.disabled = true;
function headers(extra={}) { return {"X-Cue-Token":token,...extra}; }
async function req(path, body, current=null) {
  const h=headers(current ? {"X-Cue-Lease":current} : {});
  const opts={headers:h,cache:"no-store",credentials:"omit",redirect:"error"};
  if (body!==undefined) {opts.method="POST";h["Content-Type"]="application/json";opts.body=JSON.stringify(body);}
  const r=await fetch(path,opts);
  if(!r.ok)throw new Error("Local request held");
  return r;
}
function buttons(cues) {
  area.replaceChildren();
  for(const c of cues) {
    const button=document.createElement("button");
    button.type="button";button.textContent=c.name;
    const detail=document.createElement("span");detail.className="small";detail.textContent=c.seconds+" s";button.append(detail);
    button.addEventListener("click",async()=>{try{if(lease)await req("/api/trigger",{name:c.name});}catch{status.textContent="Cue was not queued.";}});
    area.append(button);
  }
}
function disconnect(why) {
  generation++;const old=lease;lease=null;pending=[];
  if(playing){try{playing.stop();}catch{}playing=null;}
  buttons([]);enable.disabled=!validToken;stop.disabled=true;
  status.textContent=why;
  if(old)req("/api/release",{},old).catch(()=>{});
}
async function drain() {
  if(draining)return;draining=true;
  const g=generation;
  try{
    while(lease && g===generation && pending.length){
      const n=pending.shift(), current=lease;
      const r=await req("/api/audio/"+encodeURIComponent(n),undefined,current);
      const raw=await r.arrayBuffer();
      if(g!==generation||!lease)break;
      const sound=await audio.decodeAudioData(raw);
      if(g!==generation||!lease)break;
      if(sound.duration>20.1)throw new Error("Cue duration outside bound");
      const source=audio.createBufferSource();source.buffer=sound;source.connect(audio.destination);playing=source;
      status.textContent="Playing local cue: "+n;
      await new Promise((resolve,reject)=>{source.onended=resolve;try{source.start();}catch(e){reject(e);}});
      if(playing===source)playing=null;
      if(g===generation&&lease)status.textContent="Ready for local cues.";
    }
  }catch{if(g===generation&&lease)status.textContent="A cue could not be played; check the local audio format and browser.";
  }finally{draining=false;if(lease&&pending.length)queueMicrotask(drain);}
}
async function poll(){
  if(polling||!lease)return;polling=true;
  const current=lease,g=generation;
  try {
    const r=await req("/api/events?after="+cursor,undefined,current);const data=await r.json();
    if(g!==generation||current!==lease)return;
    cursor=data.after;
    if(data.missed||pending.length+data.events.length>32){pending=[];status.textContent="Cue backlog skipped; ready for new one-shot cues.";}
    else {pending.push(...data.events.map(x=>x.name));drain();}
  } catch {if(g===generation&&current===lease)disconnect("Session ended or replaced. Enable again.");}
  finally{polling=false;}
}
enable.addEventListener("click",async()=>{
  enable.disabled=true;
  try{
    audio=audio||new AudioContext();await audio.resume();
    const r=await req("/api/claim",{});const b=await r.json();
    generation++;lease=b.lease;cursor=b.after;pending=[];stop.disabled=false;buttons(b.cues);status.textContent="Ready for local cues.";
  }catch{disconnect("Unable to enable sound. Check the board and browser.");}
});
stop.addEventListener("click",()=>disconnect("Sound stopped. Enable again when ready."));
setInterval(poll,300);
