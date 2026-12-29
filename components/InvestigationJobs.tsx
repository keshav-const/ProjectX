"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { parseInvestigationReport, type InvestigationReport } from "@/lib/investigationReport";

const endpoint="/api/investigation-jobs";
type Job={
  id:string; fixture:"payment-python"|"payment-typescript";status:"queued"|"running"|"completed"|"failed"|"cancelled";
  verdict:InvestigationReport["verdict"]|null;attempt:number;cancel_requested:boolean;artifact_sha256:string|null;
  error_code:string|null;created_at:number;updated_at:number;
};
type Transition={sequence:number;status:Job["status"];kind:string;attempt:number;occurred_at:number};
type InboxItem={delivery:string;repository:string;kind:"issues"|"pull_request";number:number;title:string;base_sha:string|null;head_sha:string|null};
type ContextResult={repository:string;commit:string;index_sha256:string;indexed_files:number;skipped_supported_files:number;files_with_parse_errors:number;truncated_files:number;limitations:string[];matches:{path:string;symbol:string;line:number;end_line:number;source:string;git_sha:string;is_test:boolean;imports:{import:string;target:string}[];calls:{caller:string;callee:string;line:number}[]}[]};
const terminal=(status:Job["status"])=>["completed","failed","cancelled"].includes(status);
const button="rounded-md border border-border px-3 py-2 text-sm text-fg hover:bg-bg disabled:cursor-not-allowed disabled:opacity-50";
const control="rounded-md border border-border bg-bg px-3 py-2 text-sm text-fg";
const display=(value:string)=>value.replaceAll("_"," ");

async function response<T>(url:string,init?:RequestInit):Promise<T> {
  const result=await fetch(url,{...init,cache:"no-store"});
  if (!result.ok) {
    const body=await result.json().catch(()=>({}));
    throw new Error(typeof body.detail==="string"?body.detail:"Request failed.");
  }
  return result.json() as Promise<T>;
}

export default function InvestigationJobs({onReport}:{onReport:(report:InvestigationReport)=>void}) {
  const [jobs,setJobs]=useState<Job[]>([]);
  const [ready,setReady]=useState(false);
  const [error,setError]=useState("");
  const [fixture,setFixture]=useState<Job["fixture"]>("payment-python");
  const [selected,setSelected]=useState<string|null>(null);
  const [events,setEvents]=useState<Transition[]>([]);
  const [busy,setBusy]=useState(false);
  const [refreshKey,setRefreshKey]=useState(0);
  const key=useRef<{fixture:Job["fixture"];id:string}|null>(null);
  const current=jobs.find(job=>job.id===selected);
  const upsert=useCallback((item:Job)=>setJobs(old=>{
    const existing=old.find(j=>j.id===item.id);
    if(existing&&existing.updated_at>item.updated_at)return old;
    return [item,...old.filter(j=>j.id!==item.id)].sort((a,b)=>b.created_at-a.created_at);
  }),[]);
  const refresh=useCallback(async()=>{
    try {setJobs(await response<Job[]>(endpoint));setReady(true);setError("");}
    catch(e){setReady(false);setError(e instanceof Error?e.message:"Service unavailable.");}
  },[]);
  useEffect(()=>{
    let active=true;
    void response<Job[]>(endpoint).then(items=>{if(active){setJobs(items);setReady(true);setError("");}})
      .catch(e=>{if(active){setReady(false);setError(e instanceof Error?e.message:"Service unavailable.");}});
    return()=>{active=false;};
  },[]);

  useEffect(()=>{
    if(!selected)return;
    let active=true;let stream:EventSource|undefined;
    async function connect() {
      try {
        const history=await response<Transition[]>(endpoint+"/"+selected+"/events");
        if(!active)return;
        setEvents(history);
        stream=new EventSource(endpoint+"/"+selected+"/stream?after="+(history.at(-1)?.sequence??0));
        stream.addEventListener("transition",(event:MessageEvent)=>{
          if(!active)return;
          try {
            const item=JSON.parse(event.data) as Transition;
            setEvents(old=>old.some(e=>e.sequence===item.sequence)?old:[...old,item]);
            void response<Job>(endpoint+"/"+selected).then(job=>{if(active)upsert(job);}).catch(()=>{});
          } catch {setError("Invalid progress event.");}
        });
        stream.addEventListener("terminal",(event:MessageEvent)=>{
          if(!active)return;
          try{upsert(JSON.parse(event.data) as Job);}catch{setError("Invalid completion event.");}
          stream?.close();
        });
      }catch(e){if(active)setError(e instanceof Error?e.message:"Progress unavailable.");}
    }
    void connect();
    return()=>{active=false;stream?.close();};
  },[selected,refreshKey,upsert]);

  async function submit() {
    setBusy(true);setError("");
    if(key.current?.fixture!==fixture)key.current={fixture,id:crypto.randomUUID()};
    try {
      const job=await response<Job>(endpoint,{method:"POST",headers:{"Content-Type":"application/json","Idempotency-Key":key.current.id},
        body:JSON.stringify({fixture})});
      key.current=null;upsert(job);setEvents([]);setSelected(job.id);setRefreshKey(v=>v+1);
    }catch(e){setError(e instanceof Error?e.message:"Submission failed.");}
    finally{setBusy(false);}
  }
  async function mutate(action:"cancel"|"retry"){
    if(!current)return;
    setBusy(true);setError("");
    try{upsert(await response<Job>(endpoint+"/"+current.id+"/"+action,{method:"POST"}));setRefreshKey(v=>v+1);}
    catch(e){setError(e instanceof Error?e.message:"Operation failed.");}
    finally{setBusy(false);}
  }
  async function openEvidence(){
    if(!current?.artifact_sha256)return;
    setBusy(true);setError("");
    try {
      const r=await fetch(endpoint+"/"+current.id+"/artifact",{cache:"no-store"});
      if(!r.ok)throw new Error("Evidence unavailable.");
      const bytes=await r.arrayBuffer();
      if(bytes.byteLength>2*1024*1024)throw new Error("Evidence exceeds report limit.");
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))).map(x=>x.toString(16).padStart(2,"0")).join("");
      if(digest!==current.artifact_sha256||r.headers.get("x-artifact-sha256")!==digest)throw new Error("Evidence digest mismatch.");
      onReport(parseInvestigationReport(JSON.parse(new TextDecoder().decode(bytes))));
    }catch(e){setError(e instanceof Error?e.message:"Evidence could not be opened.");}
    finally{setBusy(false);}
  }

  return <section className="rounded-lg border border-border bg-surface p-5 flex flex-col gap-4">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div><h2 className="text-lg font-semibold">Investigation jobs</h2>
        <p className="mt-1 text-xs text-fg-muted">Run approved synthetic fixtures through the development worker. No arbitrary repository execution.</p></div>
      <button className={button} type="button" onClick={()=>void refresh()}>Refresh</button>
    </div>
    {error&&<p role="alert" className="text-xs text-severity-med">{error}</p>}
    {ready&&<>
      <form className="flex flex-wrap items-end gap-3" onSubmit={e=>{e.preventDefault();void submit();}}>
        <label className="flex flex-col gap-1 text-xs text-fg-muted">Fixture
          <select aria-label="Fixture" className={control} value={fixture} onChange={e=>setFixture(e.target.value as Job["fixture"])}>
            <option value="payment-python">Duplicate payment · Python</option>
            <option value="payment-typescript">Duplicate payment · TypeScript</option>
          </select>
        </label>
        <button className={button} disabled={busy} type="submit">Start investigation</button>
      </form>
      <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="flex flex-col gap-2">
          {jobs.length===0&&<p className="text-sm text-fg-muted">No investigations yet.</p>}
          {jobs.map(job=><button type="button" key={job.id}
             className={`text-left rounded-md border p-3 text-sm ${selected===job.id?"border-fg-muted bg-bg":"border-border"}`}
             onClick={()=>{setEvents([]);setSelected(job.id);setRefreshKey(v=>v+1);}}>
            <div className="flex items-center justify-between gap-2"><span>{display(job.fixture)}</span><span className="text-xs font-mono">{job.status}</span></div>
            <div className="mt-1 text-xs text-fg-muted">{new Date(job.created_at*1000).toLocaleString()} · attempt {job.attempt}</div>
          </button>)}
        </div>
        {current&&<div className="rounded-md border border-border p-4 flex flex-col gap-3">
          <div className="flex flex-wrap gap-2 items-center justify-between">
            <h3 className="font-semibold text-sm">{display(current.fixture)}</h3>
            <span className="font-mono text-xs">{current.cancel_requested&&!terminal(current.status)?"cancelling":current.status}</span>
          </div>
          <p className="text-xs text-fg-muted break-all">Job {current.id}</p>
          {current.verdict&&<p className="text-sm">Evidence verdict: <strong>{display(current.verdict)}</strong></p>}
          {current.error_code&&<p className="text-xs text-severity-med">{display(current.error_code)}</p>}
          <ol className="border-l border-border pl-3 flex flex-col gap-2" aria-live="polite">
            {events.map(event=><li key={event.sequence} className="text-xs"><span className="font-mono">{display(event.kind)}</span><span className="ml-2 text-fg-muted">attempt {event.attempt} · {new Date(event.occurred_at*1000).toLocaleTimeString()}</span></li>)}
          </ol>
          <div className="flex flex-wrap gap-2">
            {!terminal(current.status)&&<button type="button" className={button} disabled={busy||current.cancel_requested} onClick={()=>void mutate("cancel")}>Cancel</button>}
            {current.status==="failed"&&current.attempt<3&&<button type="button" className={button} disabled={busy} onClick={()=>void mutate("retry")}>Retry</button>}
            {current.status==="completed"&&<button type="button" className={button} disabled={busy} onClick={()=>void openEvidence()}>Inspect evidence</button>}
          </div>
        </div>}
      </div>
      <RepositoryContext/>
    </>}
  </section>;
}

function RepositoryContext(){
  const [inbox,setInbox]=useState<InboxItem[]>([]);
  const [delivery,setDelivery]=useState("");
  const [role,setRole]=useState("head");
  const [query,setQuery]=useState("");
  const [result,setResult]=useState<ContextResult|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const generation=useRef(0);
  function clearSearch(){
    generation.current++;
    setResult(null);setError("");setBusy(false);
  }
  async function load(){
    // Never leave a previously fetched private excerpt visible after refreshing
    // authorization. Invalidate in-flight search responses as well.
    clearSearch();
    const id=++generation.current;
    setInbox([]);setDelivery("");
    try{
      const items=await response<InboxItem[]>(endpoint+"/github");
      if(id===generation.current)setInbox(items);
    }catch(e){
      if(id===generation.current)setError(e instanceof Error?e.message:"Unable to load inbox.");
    }
  }
  async function search(){
    const id=++generation.current;
    setBusy(true);setResult(null);setError("");
    try{
      const value=await response<ContextResult>(endpoint+"/github/"+delivery+"/context?"+new URLSearchParams({role,q:query}));
      if(id===generation.current)setResult(value);
    }catch(e){
      if(id===generation.current)setError(e instanceof Error?e.message:"Index not available. Ask the operator to index this revision.");
    }finally{
      if(id===generation.current)setBusy(false);
    }
  }
  return <div className="border-t border-border pt-4 flex flex-col gap-3">
    <div className="flex flex-wrap justify-between gap-2"><div><h3 className="font-semibold text-sm">GitHub repository context</h3><p className="text-xs text-fg-muted mt-1">Search operator-indexed PR revisions. Syntax-based results, never execution.</p></div><button type="button" className={button} onClick={()=>void load()}>Load inbox</button></div>
    {inbox.length>0&&<>
      <ul className="flex flex-col gap-1 text-xs">{inbox.filter(i=>i.kind==="issues").map(i=><li key={i.delivery}>{i.repository} issue #{i.number}: {i.title}</li>)}</ul>
      <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();void search();}}>
        <select aria-label="Pull request" className={control} value={delivery} onChange={e=>{setDelivery(e.target.value);clearSearch();}}>
          <option value="">Select a pull request</option>{inbox.filter(i=>i.kind==="pull_request").map(i=><option key={i.delivery} value={i.delivery}>{i.repository} #{i.number}: {i.title}</option>)}
        </select>
        <select aria-label="Revision" className={control} value={role} onChange={e=>{setRole(e.target.value);clearSearch();}}><option value="base">Base</option><option value="head">Head</option></select>
        <input aria-label="Symbol search" className={control} placeholder="Search functions or tests" maxLength={120} value={query} onChange={e=>{setQuery(e.target.value);clearSearch();}}/>
        <button type="submit" className={button} disabled={!delivery||!query.trim()||busy}>Search</button>
      </form>
    </>}
    {error&&<p role="alert" className="text-xs text-severity-med">{error}</p>}
    {result&&<div className="flex flex-col gap-2 text-xs">
      <p className="text-fg-muted break-all">{result.repository} · {result.commit} · {result.indexed_files} indexed, {result.skipped_supported_files} skipped, {result.files_with_parse_errors} with parse errors, {result.truncated_files} truncated</p>
      <p className="text-fg-muted">{result.limitations.join(" ")}</p>
      {result.matches.length===0&&<p>No matching symbols.</p>}
      {result.matches.map((m,i)=><details key={m.git_sha+":"+m.line+":"+i} className="rounded-md border border-border p-3">
        <summary className="cursor-pointer break-all">{m.path}:{m.line}–{m.end_line} · {m.symbol}{m.is_test?" · test":""}</summary>
        <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words rounded bg-bg p-2">{m.source}</pre>
        <p className="text-fg-muted break-all">Blob {m.git_sha}</p>
        {m.imports.map(edge=><p key={edge.import}>{edge.import} → {edge.target}</p>)}
        {m.calls.map((call,j)=><p key={j}>Call: {call.callee} (line {call.line})</p>)}
      </details>)}
    </div>}
  </div>;
}
