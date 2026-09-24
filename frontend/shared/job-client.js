// Scoped observation only: leaving a feature never cancels its persisted server Job.
export function jobClient(context, featureId, onState, onResult) {
 const key='maru:job:'+featureId;let active=null,timer=null;
 try{active=JSON.parse(localStorage.getItem(key)||'null');}catch{}
 async function poll(){
  if(!active||context.signal.aborted)return;
  try{
   const job=await context.api('/api/v1/jobs/'+active.id);
   onState(job);
   if(['queued','running','cancel_requested'].includes(job.status))timer=context.scope.timeout(poll,1000);
   else if(job.status==='succeeded'){await onResult(job.result,active.meta,job);active.delivered=true;localStorage.setItem(key,JSON.stringify(active));}
  }catch(error){if(error.name!=='AbortError')onState({status:'error',error:error.message});}
 }
 return {resume:()=>{if(active&&!(active.delivered&&context.saved))timer=context.scope.timeout(poll,0);},async submit(operation,input,meta={}){
  const job=await context.api('/api/v1/jobs',{feature_id:featureId,operation_id:operation,input,idempotency_key:Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('')});
  active={id:job.id,meta};localStorage.setItem(key,JSON.stringify(active));if(timer)context.scope.clearTimeout(timer);
  timer=context.scope.timeout(poll,0);return job;
 }};
}
