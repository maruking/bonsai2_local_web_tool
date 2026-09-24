"""Bounded subprocess adapter. Only retained Popen handles may be terminated.
PID is telemetry, never sufficient authority to stop a process.
"""
import hashlib,json,os,subprocess,time
from backend.services.job_context import current,checkpoint
FLAGS=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
class ToolAdapter:
    def run(self,command,*,timeout=600,cwd=None):
        checkpoint();context=current();started=time.time()
        process=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=cwd,creationflags=FLAGS)
        try:
            identity=dict(pid=process.pid,started_at=started,command_identity=hashlib.sha256(json.dumps([str(x) for x in command]).encode()).hexdigest(),owner_job_id=context.id if context else None)
            if os.name=='nt':
                import ctypes
                from ctypes import wintypes
                created,exited,kernel,user=(wintypes.FILETIME() for _ in range(4))
                if not ctypes.windll.kernel32.GetProcessTimes(ctypes.c_void_p(int(process._handle)),ctypes.byref(created),ctypes.byref(exited),ctypes.byref(kernel),ctypes.byref(user)):
                    process.terminate();process.wait();raise RuntimeError('Cannot establish owned process start time')
                identity['process_start_unix']=((created.dwHighDateTime<<32)+created.dwLowDateTime)/10_000_000-11644473600
            # Windows Popen retains a kernel handle to this exact process incarnation.
            if context:context.progress(None,json.dumps(identity),'worker_started')
            while True:
                checkpoint()
                try:
                    stdout,stderr=process.communicate(timeout=.2);break
                except subprocess.TimeoutExpired:
                    if time.time()-started>timeout:raise TimeoutError('Owned tool timed out')
            if process.returncode:raise RuntimeError('Worker failed ('+str(process.returncode)+'): '+stderr.decode('utf-8',errors='replace')[-1000:])
            return dict(stdout=stdout.decode('utf-8-sig'),stderr=stderr.decode('utf-8',errors='replace'),returncode=process.returncode,process=identity)
        finally:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.wait(timeout=5)
            if context:context.progress(None,'Owned worker exited','worker_exited')
tools=ToolAdapter()
