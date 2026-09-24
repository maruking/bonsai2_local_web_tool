import {request} from './api.js';
export function createJobIndicator(anchor){
 const link=document.createElement('a');link.href='#/jobs';link.className='job-indicator';link.textContent='Jobs';anchor.after(link);
 let timer,stopped=false;
 async function refresh(){try{const counts=await request('/api/v1/jobs/summary');if(stopped)return;link.textContent=`${counts.running||0} Jobs Running · ${counts.queued||0} Queued${counts.cancel_requested?' · Cancelling '+counts.cancel_requested:''}`;}catch{if(!stopped)link.textContent='Jobs';}if(!stopped)timer=setTimeout(refresh,3000);}
 refresh();return {stop(){stopped=true;clearTimeout(timer);}};
}
