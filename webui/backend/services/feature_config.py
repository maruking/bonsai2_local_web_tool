"""Feature-owned config with an explicit legacy read adapter."""
import json
from pathlib import Path
from backend.services.storage import PROJECT
class FeatureConfig:
    def __init__(self, owner, *, legacy=None, keys=None, project=PROJECT):
        self.path=Path(project)/'config/features'/(owner+'.json')
        self.legacy=Path(project)/'config'/legacy if legacy else None;self.keys=keys
    def read(self):
        value=json.loads(self.legacy.read_text(encoding='utf-8')) if self.legacy and self.legacy.exists() else {}
        if self.keys is not None:value={k:v for k,v in value.items() if k in self.keys}
        if self.path.exists():value.update(json.loads(self.path.read_text(encoding='utf-8')))
        return value
    def write(self, value):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=self.path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(self.path)
