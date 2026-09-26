// Read-only handoff. Opening the page neither registers an image nor submits a job.
export async function loadCropPlan(context,service){
 if(!context.recordId?.startsWith('crop-'))return null;
 const plan=await service.cropPlan(context.recordId.slice(5));
 return {plan,input:{id:plan.source_asset_id,name:plan.filename,width:plan.source_size[0],height:plan.source_size[1],input_format:'Asset',alpha:false,preview:plan.preview},crop:['x','y','width','height'].map(k=>plan.normalized_bounds[k])};
}
