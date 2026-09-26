"""Stage 3 source contract and static serving boundaries; no new dependency."""
import json,re,sys,unittest
from pathlib import Path
from types import SimpleNamespace
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
from backend.core.registry import Registry
from backend.services.static import read_frontend
class FrontendArchitectureTests(unittest.TestCase):
 def test_every_feature_owns_module_template_and_scoped_style(self):
  registry=Registry(P).discover();self.assertFalse(registry.errors)
  self.assertEqual(len(registry.features),21)
  for f in registry.features:
   front=f.manifest['frontend'];self.assertEqual(front['mode'],'esm')
   for path in [front['entry'],front['template'],*front['style']]:self.assertTrue(path.startswith(f'features/{f.id}/frontend/'))
   source=(P/front['entry']).read_text(encoding='utf-8');self.assertIn('defineFeature',source);self.assertTrue((P/front['entry']).with_name('service.js').is_file());self.assertNotIn("api('/api/",source)
   for forbidden in ['window.','document.getElementById','document.querySelector','setInterval','innerHTML']:
    self.assertNotIn(forbidden,source)
   css=''.join((P/p).read_text(encoding='utf-8') for p in front['style']);self.assertIn(f'[data-feature="{f.id}"]',css)
 def test_index_is_shell_only_and_navigation_has_no_feature_names(self):
  index=(P/'webui/static/index.html').read_text(encoding='utf-8');self.assertEqual(index.count('<script'),1);self.assertIn('type="module"',index)
  for item in ['chat-list','video-panel','character-detail','library-form','studio-save-dialog']:self.assertNotIn(item,index)
  source=(P/'frontend/shell/navigation.js').read_text(encoding='utf-8')
  for name in ['Character Manager','Prompt Library','Video Prompt','Image Tools']:self.assertNotIn(name,source)
 def test_static_allowlist_blocks_config_python_traversal_and_disabled(self):
  registry=Registry(P).discover()
  self.assertEqual(read_frontend('/frontend/shell/app.js',registry).status,200)
  self.assertEqual(read_frontend('/features/video_prompt/frontend/entry.js',registry).status,200)
  for path in ['/features/video_prompt/backend.py','/features/video_prompt/feature.json','/frontend/../config/settings.json','/frontend/../../README.md']:
   self.assertEqual(read_frontend(path,registry).status,404)
  disabled=Registry(P,overrides={'video_prompt':False}).discover()
  self.assertEqual(read_frontend('/features/video_prompt/frontend/entry.js',disabled).status,404)
 def test_feature_business_and_runtime_stay_out_of_shell(self):
  shell=''.join(p.read_text(encoding='utf-8') for p in (P/'frontend/shell').glob('*.js'))
  for path in ['/api/library','/api/chat','/api/characters','/api/video-prompt','/api/images']:self.assertNotIn(path,shell)
if __name__=='__main__':unittest.main(verbosity=2)
