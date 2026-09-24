"""Stage 4 data foundation: temporary DBs, failure injection and extension fixture."""
from pathlib import Path
from contextlib import contextmanager
import hashlib,io,json,sqlite3,tempfile,unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from data_fixture import migrate,PROJECT
from backend.services.database import DatabaseFactory
from backend.services.migrations import MigrationRunner,discover
from backend.services.assets import AssetService
from backend.services.storage import Storage
from backend.services.feature_config import FeatureConfig
from backend.services.uploads import UploadPolicy,decode_image,filename
from backend.repositories.chat import ChatRepository
from backend.public import prompts,characters
import prompt_library as lib
import character_manager as cm

class DataTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='maru-stage4-');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.db=DatabaseFactory(self.root/'shared.db');migrate(self.db.path)
        for module,key,value in [(lib,'DB',self.db.path),(lib,'DATA',self.root),(lib,'ASSETS',self.root/'prompts'),(cm,'DB',self.db.path),(cm,'ASSETS',self.root/'characters')]:
            patcher=patch.object(module,key,value);patcher.start();self.addCleanup(patcher.stop)
        lib.init();cm.init()
        self.storage=Storage({'prompt_assets':lib.ASSETS,'characters':cm.ASSETS,'temp':self.root/'staging'})
        self.assets=AssetService(self.db,self.storage)
    def test_connection_policy_and_rollback(self):
        with self.db.connect() as con:
            self.assertEqual(con.execute('PRAGMA foreign_keys').fetchone()[0],1)
            self.assertEqual(con.execute('PRAGMA busy_timeout').fetchone()[0],20000)
        with self.assertRaises(RuntimeError):
            with self.db.transaction() as con:
                con.execute("CREATE TABLE transaction_fixture(id)")
                raise RuntimeError('intentional')
        with self.db.connect() as con:self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='transaction_fixture'").fetchone())
    def test_prompt_concurrent_version_and_pagination(self):
        record=prompts.save_prompt({'title':'original','prompt':'first'})
        def edit(text):
            try:return prompts.create_version(record['id'],1,{'prompt':text})
            except ValueError:return None
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(edit,['one','two']))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(len(lib.action({'action':'history','id':record['id']})),2)
        with lib.repository().session() as repo:self.assertEqual(len(repo.list_prompts(limit=1).fetchall()),1)
        self.assertEqual(prompts.get_prompt(record['id'])['version'],2)
    def test_character_public_provenance_and_locked_attributes(self):
        c=cm.save_character({'name':'Fixture'})
        cm.attribute(dict(character_id=c['id'],name='Eyes',category='EYES',value='pink',lock_state='LOCK',source='USER_DEFINED'))
        self.assertEqual(characters.get_locked_attributes(c['id'])[0]['value'],'pink')
        self.assertEqual(characters.resolve_character(c['id'])['character_id'],c['id'])
        self.assertEqual(len(cm.list_characters(limit=1,query='fixture')),1)
        self.assertEqual(cm.list_characters(offset=1),[])
    def test_chat_schema_available_in_shared_and_isolated_with_fk(self):
        db=DatabaseFactory(self.root/'chat.db');migrate(db.path,chat=True);repo=ChatRepository(db.connect)
        repo.create('chat','general');repo.save_message('chat','user','hello')
        self.assertEqual(repo.get_chat('chat')['messages'][0]['content'],'hello')
        with self.assertRaises(sqlite3.IntegrityError):repo.save_message('missing','user','bad')
        with self.db.connect() as con:self.assertIsNotNone(con.execute("SELECT name FROM sqlite_master WHERE name='chats'").fetchone())
    def test_asset_register_copy_immutable_and_pagination(self):
        original=self.assets.store_asset(b'original','prompt_assets','.txt')
        derived=self.assets.copy_asset(original['id'],'prompt_assets',role='preview',kind='derived')
        self.assertEqual(self.assets.read_bytes(original['id']),b'original')
        self.assertNotEqual(original['id'],derived['id'])
        self.assertEqual(len(self.assets.repository.list(limit=1)),1)
        self.assertEqual(self.assets.inspect_incomplete(),[])
        self.assertFalse(any(Path(str(v)).is_absolute() for v in self.assets.resolve_asset(original['id']).values()))
        with self.assertRaises(FileExistsError):self.assets._finalize(self._stage(),self.storage.resolve('prompt_assets',original['relative_path']))
        self.assertEqual(self.assets.read_bytes(original['id']),b'original')
    def _stage(self):
        path=self.root/'collision.part';path.write_bytes(b'replacement');return path
    def test_asset_copy_success_database_status_failure(self):
        with patch.object(self.assets.repository,'status',side_effect=sqlite3.OperationalError('fixture')):
            with self.assertRaises(sqlite3.OperationalError):self.assets.store_asset(b'saved','prompt_assets','.txt')
        states=self.assets.inspect_incomplete();self.assertEqual(len(states),1)
        self.assertTrue(states[0]['file_exists']);self.assertEqual(states[0]['status'],'pending')
    def test_asset_pending_record_finalize_failure(self):
        with patch.object(self.assets,'_finalize',side_effect=OSError('fixture')):
            with self.assertRaises(OSError):self.assets.store_asset(b'pending','prompt_assets','.txt')
        states=self.assets.inspect_incomplete();self.assertEqual(states[0]['status'],'failed');self.assertTrue(states[0]['staged'])
    def test_asset_staging_success_insert_failure(self):
        with patch.object(self.assets.repository,'add',side_effect=sqlite3.OperationalError('fixture')):
            with self.assertRaises(sqlite3.OperationalError):self.assets.store_asset(b'orphan','prompt_assets','.txt')
        self.assertEqual(self.assets.inspect_incomplete()[0]['status'],'orphan-intent')
    def fixture_migration(self, sql):
        folder=self.root/'features/fixture/migrations';folder.mkdir(parents=True,exist_ok=True)
        (folder/'001.sql').write_text(sql,encoding='utf-8')
        return discover(self.root)
    def test_migration_failure_rolls_back_schema_and_ledger_then_recovers(self):
        existing=self.db.migration_state()
        migrations=self.fixture_migration('CREATE TABLE fixture_owned(id TEXT PRIMARY KEY);\n')
        class FailingDatabase(DatabaseFactory):
            @contextmanager
            def transaction(self):
                with super().transaction() as con:
                    con.set_authorizer(lambda action,arg1,arg2,db,source: sqlite3.SQLITE_DENY if action==sqlite3.SQLITE_INSERT and arg1=='schema_migrations' else sqlite3.SQLITE_OK)
                    yield con
        runner=MigrationRunner(FailingDatabase(self.db.path),migrations)
        with self.assertRaises(sqlite3.DatabaseError):runner.apply(self.root/'failure-plan.json',self.root/'failure-backup.db')
        with self.db.connect() as con:
            self.assertIsNone(con.execute("SELECT name FROM sqlite_master WHERE name='fixture_owned'").fetchone())
            self.assertIsNone(con.execute("SELECT owner FROM schema_migrations WHERE owner='fixture'").fetchone())
        self.assertTrue((self.root/'failure-plan.json').is_file());self.assertTrue((self.root/'failure-backup.db').is_file())
        MigrationRunner(self.db,migrations).apply(self.root/'retry.json',self.root/'retry.db')
        current=self.db.migration_state()
        self.assertTrue(all(row in current for row in existing))
        self.assertTrue(any(x['owner']=='fixture' and x['revision']=='001' for x in current))
    def test_fk_violation_stops_without_repair(self):
        with self.db.connect() as con:
            con.execute('PRAGMA foreign_keys=OFF')
            con.execute("INSERT INTO character_dataset_items VALUES('bad','missing',NULL,'ORIGINAL','x','')")
        runner=MigrationRunner(self.db,self.fixture_migration('CREATE TABLE no_apply(id);\n'))
        with self.assertRaisesRegex(ValueError,'Foreign key violations'):runner.plan()
        with self.db.connect() as con:self.assertEqual(con.execute('SELECT COUNT(*) FROM character_dataset_items').fetchone()[0],1)
    def test_init_diagnoses_without_applying_schema(self):
        empty=self.root/'empty.db'
        with patch.object(lib,'DB',empty):
            with self.assertRaisesRegex(RuntimeError,'migration required'):lib.init()
        with DatabaseFactory(empty).connect() as con:self.assertEqual(con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[])
    def test_unknown_baseline_stops(self):
        other=DatabaseFactory(self.root/'unknown.db')
        with other.connect() as con:con.execute('CREATE TABLE prompts(id INTEGER PRIMARY KEY)')
        runner=MigrationRunner(other,discover(PROJECT,{'prompt_library'}))
        with self.assertRaisesRegex(ValueError,'Unknown baseline'):runner.plan()
    def test_baseline_idempotence_and_checksum(self):
        runner=MigrationRunner(self.db,discover(PROJECT,shared=True,database='shared'))
        self.assertEqual(runner.plan(),[])
        fixture=self.fixture_migration('CREATE TABLE extra(id);\n');runner=MigrationRunner(self.db,fixture)
        runner.apply(self.root/'plan.json',self.root/'before.db')
        fixture[0][2].write_text('CREATE TABLE changed(id);\n')
        with self.assertRaisesRegex(ValueError,'checksum'):runner.plan()
    def test_new_feature_table_asset_config_without_central_edits(self):
        paths=[PROJECT/'webui/app.py',*list((PROJECT/'webui/backend').rglob('*.py'))]
        before={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in paths}
        migrations=self.fixture_migration('CREATE TABLE fixture_owned(id TEXT PRIMARY KEY,asset_id TEXT);\n')
        MigrationRunner(self.db,migrations).apply(self.root/'extension.json',self.root/'extension.db')
        asset=self.assets.store_asset(b'fixture','prompt_assets','.txt',source='fixture')
        # Feature-local repository uses the existing DB factory; no app or DB-service change.
        repository=self.root/'features/fixture/repository.py'
        repository.write_text("class Repository:\n    def __init__(self,db):self.db=db\n    def save(self,asset_id):\n        with self.db.transaction() as con:con.execute('INSERT INTO fixture_owned VALUES(?,?)',('fixture',asset_id))\n")
        namespace={};exec(compile(repository.read_text(),str(repository),'exec'),namespace)
        namespace['Repository'](self.db).save(asset['id'])
        config=FeatureConfig('fixture',project=self.root);config.write({'enabled':True});self.assertTrue(config.read()['enabled'])
        self.assertEqual(before,{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in paths})
    def test_owner_boundaries_and_no_startup_sql(self):
        import ast
        for name in ('prompt_library','character_manager','video_prompt','prompt_assets'):
            tree=ast.parse((PROJECT/'webui'/f'{name}.py').read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):self.assertNotIn(node.func.attr,('execute','executescript'))
                if isinstance(node,ast.Import):self.assertFalse(any(x.name in ('prompt_library','character_manager','workbench') for x in node.names))
        for name in ('prompt_library','character_manager'):
            tree=ast.parse((PROJECT/'webui/backend/repositories'/f'{name}.py').read_text(encoding='utf-8'))
            other='character_' if name=='prompt_library' else 'prompts'
            for node in ast.walk(tree):
                if isinstance(node,ast.Constant) and isinstance(node.value,str) and any(x in node.value.upper() for x in ('SELECT ','INSERT ','UPDATE ')):self.assertNotIn(other,node.value)
    def test_upload_policy_and_path_guards(self):
        out=io.BytesIO();Image.new('RGB',(20,20)).save(out,format='PNG');raw=out.getvalue()
        self.assertEqual(decode_image(raw,UploadPolicy(4096,400))[1]['mime'],'image/png')
        with self.assertRaises(ValueError):decode_image(raw,UploadPolicy(4096,399))
        with self.assertRaises(ValueError):filename('../bad.png')
        with self.assertRaises(ValueError):self.storage.resolve('prompt_assets','../escape')
    def test_config_fallback_and_override_preserve_old_file(self):
        (self.root/'config').mkdir(exist_ok=True);old=self.root/'config/legacy.json';old.write_text('{"a":1,"b":2}')
        config=FeatureConfig('fixture',legacy='legacy.json',keys=('a',),project=self.root)
        self.assertEqual(config.read(),{'a':1});config.write({'a':3});self.assertEqual(config.read(),{'a':3})
        self.assertEqual(json.loads(old.read_text()),{'a':1,'b':2})
if __name__=='__main__':unittest.main()
