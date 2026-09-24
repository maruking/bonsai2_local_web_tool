"""Temporary registry-only frontend fixture. No central source edits or feature API."""
import hashlib,json,sys
from pathlib import Path
P=Path(__file__).resolve().parents[1]
F=P/'features/architecture_frontend_test'
CENTRAL=['webui/static/index.html','frontend/shell/app.js','frontend/shell/navigation.js','webui/app.py','webui/backend/core/system_routes.py']
def hashes():return {p:hashlib.sha256((P/p).read_bytes()).hexdigest() for p in CENTRAL}
mode=sys.argv[1]
if mode=='add':
    assert not F.exists()
    (F/'frontend').mkdir(parents=True)
    m=dict(id='architecture_frontend_test',version='1.0.0',manifest_version=1,name='Architecture Frontend Test',section='system',order=100,page_route='/architecture-frontend-test',frontend=dict(entry='features/architecture_frontend_test/frontend/entry.js',template='features/architecture_frontend_test/frontend/view.html',style=['features/architecture_frontend_test/frontend/style.css'],mode='esm'),api_prefix='/api/architecture-frontend-test',backend_entry='features/architecture_frontend_test/backend.py',vram='none',operations={},provides=['architecture_frontend_test'],requires=[],optional=[],default_enabled=True)
    (F/'feature.json').write_text(json.dumps(m),encoding='utf-8')
    (F/'backend.py').write_text('def routes(context): return []\n',encoding='utf-8')
    (F/'frontend/entry.js').write_text("import {defineFeature} from '/frontend/shell/lifecycle.js';\nexport const {mount,unmount,canLeave,saveDraft}=defineFeature(context=>{context.scope.on(context.root.querySelector('button'),'click',()=>context.notifications.show('Fixture listener OK'));return {};});\n",encoding='utf-8')
    (F/'frontend/view.html').write_text('<h2>Architecture Frontend Test OK</h2><button>Test Listener</button>',encoding='utf-8')
    (F/'frontend/style.css').write_text('[data-feature="architecture_frontend_test"] h2{color:#bdd9a3}',encoding='utf-8')
    (P/'results/stage3-central-hashes.json').write_text(json.dumps(hashes(),indent=2),encoding='utf-8')
elif mode=='fail':
    (F/'frontend/entry.js').write_text("throw Error('Intentional Stage 3 import failure');",encoding='utf-8')
elif mode=='remove':
    before=json.loads((P/'results/stage3-central-hashes.json').read_text(encoding='utf-8'))
    assert before==hashes(),'Central files changed during fixture test'
    assert F.resolve().parent==(P/'features').resolve() and F.name=='architecture_frontend_test'
    for file in F.rglob('*'):
        if file.is_file():file.unlink()
    for folder in sorted((x for x in F.rglob('*') if x.is_dir()),key=lambda x:len(x.parts),reverse=True):folder.rmdir()
    F.rmdir()
    print('Central change test: all 5 hashes unchanged; fixture removed')
else:raise ValueError(mode)
