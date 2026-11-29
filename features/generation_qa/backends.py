import json
from pathlib import Path
from backend.core.config import PROJECT
from backend.services.storage import storage
from backend.services.tool_process import tools
from backend.public.workbench import complete_image

class Backends:
 def __init__(self,runtime):self.runtime=runtime;self._face=None
 def config(self):return json.loads((PROJECT/'config/features/generation_qa.json').read_text(encoding='utf-8'))
 def availability(self):
  cfg=self.config()
  if self._face is None:
   self._face=dict(status='NOT_CONFIGURED',resource='CPU',reason='Existing OpenCV/cascade unavailable')
   if Path(cfg['face_python']).is_file():
    try:info=json.loads(tools.run([cfg['face_python'],str(PROJECT/'features/generation_qa/face_worker.py'),'--check'],timeout=15)['stdout']);self._face=dict(status='AVAILABLE',resource='CPU',**info)
    except Exception as exc:self._face['reason']=str(exc)[:300]
  wb=json.loads((PROJECT/'config/workbench.json').read_text(encoding='utf-8'));projector=(storage.root('model_runtime')/wb['projector']).is_file()
  return dict(technical=dict(status='AVAILABLE',resource='CPU / Pillow + NumPy'),face=self._face,identity=dict(status='NOT_CONFIGURED',reason='No configured embedding adapter/model; no download'),ocr=dict(status='NOT_CONFIGURED'),hands=dict(status='NOT_CONFIGURED'),clip=dict(status='NOT_CONFIGURED'),sam=dict(status='NOT_CONFIGURED'),vision=dict(status='AVAILABLE' if projector else 'NOT_CONFIGURED',runtime='ACTIVE' if self.runtime.active() else 'OFF / AUTO LOAD ON REQUEST',resource='GPU [VRAM]'))
 def faces(self,path):
  if self.availability()['face']['status']!='AVAILABLE':return dict(face_detection='NOT_CONFIGURED')
  cfg=self.config();return json.loads(tools.run([cfg['face_python'],str(PROJECT/'features/generation_qa/face_worker.py'),str(path)],timeout=cfg['face_timeout_seconds'])['stdout'])
 def vision(self,raw,prompt,system):return complete_image(self.runtime,prompt,system,raw,self.config()['vision_max_tokens'])
