"""Workflow-owned cached snapshot contract for QA; never reads/scans source JSON."""
def snapshot(public,ident):
 row=public.service.repository.detail(ident)
 return {k:row[k] for k in ('id','name','sha256','status','last_parsed')}
