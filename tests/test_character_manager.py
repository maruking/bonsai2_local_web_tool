"""Phase A deterministic tests in an isolated copy of the shared SQLite layout."""
from data_fixture import migrate
import base64,json,sys,tempfile
from pathlib import Path
from PIL import Image
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P/'webui'))
import character_manager as cm,prompt_library as lib
with tempfile.TemporaryDirectory(prefix='maru-character-') as directory:
    root=Path(directory);lib.DATA=root;lib.DB=root/'maru_workbench.db';lib.ASSETS=root/'prompt_assets';cm.ASSETS=root/'characters'
    cm.DB=lib.DB;migrate(lib.DB)
    cm.init();lib.init()
    c=cm.save_character(dict(name='Princess A',description='QA sample',tags=['princess','fantasy'],notes='Test'))
    cid=c['id'];assert len(cid)==32 and c['main_reference_id'] is None
    pic=(P/'tests/vision-fixture.png').read_bytes();payload=base64.b64encode(pic).decode()
    def add(name,rtype,angle,frame,main=False):
        return cm.add_reference(dict(character_id=cid,data=payload,filename=name+'.png',type=rtype,view_angle=angle,framing=frame,main=main,dataset_include=True))
    c=add('front','ORIGINAL','FRONT','FACE',True);front=c['main_reference_id'];assert front
    c=add('full','ORIGINAL','FRONT','FULL_BODY');c=add('left','SYNTHETIC','LEFT_45','FACE')
    assert c['coverage']['slots'][0]['status']=='ORIGINAL'
    assert c['coverage']['slots'][1]['status']=='SYNTHETIC'
    assert c['coverage']['slots'][4]['status']=='MISSING'
    assert c['coverage']['slots'][7]['status']=='ORIGINAL'
    assert cm.prepare({'character_id':cid,'missing':'Face Right Profile'})['method'] is None
    c=cm.attribute(dict(character_id=cid,category='HAIR',name='Hair Color',value='blonde',lock_state='LOCK',source='USER_DEFINED'))
    c=cm.attribute(dict(character_id=cid,category='EYES',name='Eye Color',value='blue',lock_state='LOCK',source='USER_DEFINED'))
    c=cm.attribute(dict(character_id=cid,category='CLOTHING',name='Clothing',value='white royal dress',lock_state='VARIABLE',source='USER_DEFINED'))
    assert len(c['attributes'])==3
    c=cm.method(dict(character_id=cid,name='Qwen Image Edit',workflow='Qwen Character Reference v2',availability='READY',
                     required_models=['model.safetensors'],properties={'face_identity':'unknown','training_required':False}))
    prep=cm.prepare({'character_id':cid,'missing':'Face Right Profile'});assert prep['workflow']=='Qwen Character Reference v2' and len(prep['reference_ids'])==2
    body=dict(character_id=cid,target='krea2',scene='castle corridor',movement='running',clothing='black dress',expression='',method='Qwen Image Edit')
    result=cm.make_prompt(body);assert 'blonde' in result['prompt'] and 'blue' in result['prompt'] and 'black dress' in result['prompt'] and 'white royal dress' not in result['prompt']
    record=cm.save_prompt(body);assert record['metadata']['character_id']==cid and record['reference'] and record['model_type']=='Krea2'
    assert (lib.ASSETS/record['reference']).is_file()
    c=cm.save_character(dict(id=cid,name='Princess A Renamed',description='QA sample',tags=[],notes=''))
    assert c['references'][0]['asset'].startswith(cid+'/') and c['name']=='Princess A Renamed'
    with lib.DatabaseFactory(lib.DB).connect() as db:
        aid='b'*32
        candidates=[dict(category='HAIR',name='Hair Color',value='pink',confidence=.99,source='ORIGINAL')]
        db.execute('INSERT INTO character_analyses VALUES(?,?,?,?,?,?)',(aid,cid,front,json.dumps(candidates),'{}','now'))
    applied=cm.apply_analysis(dict(character_id=cid,analysis_id=aid,indices=[0]))
    assert applied['skipped_user_defined']==['Hair Color']
    assert next(a for a in applied['character']['attributes'] if a['name']=='Hair Color')['value']=='blonde'
    cm.init();assert cm.all_for(cid)['references'][2]['type']=='SYNTHETIC'
    assert cm.asset('/api/characters/asset/'+c['references'][0]['asset'])[0]==pic
    print('PHASE A DETERMINISTIC TESTS PASSED: shared DB, copied assets, coverage, provenance, prompt, relation, restart')
