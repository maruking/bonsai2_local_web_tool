"""Per-worker cancellation/progress context, also usable by legacy adapters."""
from contextvars import ContextVar
CURRENT=ContextVar('workbench_job',default=None)
class JobCancelled(Exception):pass
class JobInterrupted(Exception):pass
def current():return CURRENT.get()
def checkpoint():
    context=current()
    if context:context.check()
def progress(value=None,message='',event=None):
    context=current()
    if context:context.progress(value,message,event)
