"""Storage identities; legacy paths are mounted, never relocated."""
from pathlib import Path
import json
PROJECT=Path(__file__).resolve().parents[3]
class Storage:
    def __init__(self, overrides=None, project=PROJECT):
        self.project=project;self.overrides=set(overrides or {})
        locations_file = project / 'config/storage/locations.json'
        locations = json.loads(locations_file.read_text(encoding='utf-8')) if locations_file.is_file() else {}
        root = Path(locations.get('shared_root', project))
        model_runtime = Path(locations.get('model_runtime_root', project))
        if not root.is_absolute() or not model_runtime.is_absolute():
            raise ValueError('Shared and model/runtime roots must be absolute')
        self.roots={'shared_data':root/'data','project_data':project/'data',
          'model_runtime':model_runtime,'logs':root/'logs',
          'characters':root/'data/characters','prompt_assets':root/'data/prompt_assets',
          'jobs':project/'data/jobs','image_tools':project/'data/image_tools',
          'media_previews':project/'data/media_previews','temp':project/'data/staging','backup':root/'backups'}
        path=project/'config/storage/roots.json'
        if path.exists():
            for key,value in json.loads(path.read_text(encoding='utf-8')).items():
                base=Path(value['path']); self.roots[key]=base if base.is_absolute() else (root if value.get('base')=='shared' else project)/base
        if overrides:self.roots.update({k:Path(v) for k,v in overrides.items()})
    def root(self, ident):
        if ident=='downloads' and ident not in self.overrides:
            # The configurable download destination belongs to Downloader; this
            # adapter resolves it as a storage identity without duplicating values.
            for config in (self.project/'config/features/media_downloader.json',self.project/'config/utilities.json'):
                if config.exists():
                    value=json.loads(config.read_text(encoding='utf-8')).get('instagram_download_directory')
                    if value:return Path(value).resolve()
        return self.roots[ident].resolve()
    def resolve(self, ident, relative):
        part=Path(relative)
        if part.is_absolute() or '..' in part.parts or ':' in str(relative):raise ValueError('Invalid relative asset path')
        path=(self.root(ident)/part).resolve()
        if not path.is_relative_to(self.root(ident)):raise ValueError('Asset escapes storage root')
        return path
storage=Storage()
