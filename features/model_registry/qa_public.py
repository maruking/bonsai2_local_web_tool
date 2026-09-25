"""Model-owned cached relation snapshot; no filesystem/hash work."""
def snapshot(service,ident):
 row=service.repository.detail(ident)
 return {k:row[k] for k in ('id','model_id','filename','sha256','model_type','family','storage_code','status','availability')}
