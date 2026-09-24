"""Persistent state transitions. No worker, network or filesystem work in transactions."""
import json,time,uuid,hashlib
TERMINAL={'succeeded','failed','cancelled','interrupted'}
ACTIVE={'queued','running','cancel_requested'}
JSON_FIELDS={'input':'input_json','result':'result_json','resource':'resource_json','runtime':'runtime_json','config':'config_json','telemetry':'telemetry_json'}
def decode(row):
    value=dict(row)
    for name,column in JSON_FIELDS.items():value[name]=json.loads(value.pop(column))
    value['cancel_requested']=bool(value['cancel_requested'])
    return value
class JobRepository:
    def __init__(self,database,event_limit=100):self.database=database;self.event_limit=event_limit
    def event(self,con,ident,event,message=''):
        if con.execute('SELECT COUNT(*) FROM job_events WHERE job_id=?',(ident,)).fetchone()[0]<self.event_limit-1 or event in TERMINAL:
            con.execute('INSERT INTO job_events(job_id,created_at,event,message) VALUES(?,?,?,?)',(ident,time.time(),event,str(message)[:1000]))
    def submit(self,feature,operation,payload,resource,runtime,config,key,limit):
        encoded=json.dumps(payload,ensure_ascii=False,sort_keys=True);digest=hashlib.sha256((feature+':'+operation+':'+encoded).encode()).hexdigest()
        if len(encoded)>2000000:raise ValueError('Job input too large; upload files first')
        with self.database.transaction() as con:
            if key:
                row=con.execute('SELECT * FROM jobs WHERE idempotency_key=?',(key,)).fetchone()
                if row:
                    if row['input_hash']!=digest:raise ValueError('Idempotency key belongs to different input')
                    return decode(row)
            if con.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running','cancel_requested')").fetchone()[0]>=limit:raise ValueError('Job queue full')
            ident=uuid.uuid4().hex
            con.execute('INSERT INTO jobs(id,feature_id,operation_id,status,created_at,input_json,resource_json,runtime_json,config_json,idempotency_key,input_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,feature,operation,'queued',time.time(),encoded,json.dumps(resource),json.dumps(runtime),json.dumps(config),key,digest))
            self.event(con,ident,'queued')
        return self.get(ident)
    def get(self,ident,details=False):
        with self.database.connect() as con:
            row=con.execute('SELECT * FROM jobs WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('Job not found')
            value=decode(row)
            if details:
                value['events']=[dict(r) for r in con.execute('SELECT * FROM job_events WHERE job_id=? ORDER BY id',(ident,))]
                value['outputs']=[dict(r) for r in con.execute('SELECT * FROM job_outputs WHERE job_id=?',(ident,))]
            return value
    def list(self,limit=100,offset=0,status=None,feature=None):
        with self.database.connect() as con:
            return [decode(r) for r in con.execute('SELECT * FROM jobs WHERE (? IS NULL OR status=?) AND (? IS NULL OR feature_id=?) ORDER BY created_at DESC LIMIT ? OFFSET ?',(status,status,feature,feature,min(200,max(1,int(limit))),max(0,int(offset))))]
    def summary(self):
        with self.database.connect() as con:return {r[0]:r[1] for r in con.execute('SELECT status,COUNT(*) FROM jobs GROUP BY status')}
    def queued(self):
        with self.database.connect() as con:return [decode(r) for r in con.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 200")]
    def claim(self,ident,owner):
        with self.database.transaction() as con:
            now=time.time();row=con.execute("SELECT created_at FROM jobs WHERE id=? AND status='queued'",(ident,)).fetchone()
            if not row:return False
            con.execute("UPDATE jobs SET status='running',started_at=?,heartbeat=?,owner_process=?,message='Started',telemetry_json=? WHERE id=?",(now,now,owner,json.dumps({'queue_wait_seconds':now-row[0]}),ident))
            self.event(con,ident,'started');return True
    def update(self,ident,progress=None,message=None,event=None):
        with self.database.transaction() as con:
            if progress is not None:con.execute('UPDATE jobs SET progress=? WHERE id=?',(min(100,max(0,progress)),ident))
            if message is not None:con.execute('UPDATE jobs SET message=? WHERE id=?',(str(message)[:1000],ident))
            if event:self.event(con,ident,event,message or '')
    def heartbeat(self,owner):
        with self.database.connect() as con:con.execute("UPDATE jobs SET heartbeat=? WHERE owner_process=? AND status IN ('running','cancel_requested')",(time.time(),owner))
    def cancel(self,ident):
        with self.database.transaction() as con:
            row=con.execute('SELECT status FROM jobs WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('Job not found')
            if row[0] in TERMINAL:return
            if row[0]=='queued':
                con.execute("UPDATE jobs SET status='cancelled',cancel_requested=1,finished_at=?,message='Cancelled before start' WHERE id=?",(time.time(),ident));self.event(con,ident,'cancelled')
            elif row[0]!='cancel_requested':
                con.execute("UPDATE jobs SET status='cancel_requested',cancel_requested=1,message='Waiting for worker acknowledgement' WHERE id=?",(ident,));self.event(con,ident,'cancel_requested')
    def link_output(self,ident,asset,role):
        with self.database.transaction() as con:
            row=con.execute('SELECT status FROM assets WHERE id=?',(asset,)).fetchone()
            if not row or row[0]!='ready':raise ValueError('Job output asset not ready')
            con.execute('INSERT OR IGNORE INTO job_outputs VALUES(?,?,?)',(ident,asset,role));self.event(con,ident,'asset_finalized',role)
    def finish(self,ident,status,result=None,error=None,telemetry=None):
        if status not in TERMINAL:raise ValueError('Invalid final state')
        with self.database.transaction() as con:
            row=con.execute('SELECT * FROM jobs WHERE id=?',(ident,)).fetchone()
            if row['status'] in TERMINAL:return
            if status=='succeeded' and row['cancel_requested']:status='cancelled'
            if status=='succeeded' and con.execute("SELECT 1 FROM job_outputs o JOIN assets a ON a.id=o.asset_id WHERE o.job_id=? AND a.status!='ready'",(ident,)).fetchone():raise ValueError('Unready job output')
            stats=json.loads(row['telemetry_json']);stats.update(telemetry or {});stats['duration_seconds']=time.time()-(row['started_at'] or time.time())
            con.execute('UPDATE jobs SET status=?,finished_at=?,heartbeat=?,progress=?,message=?,result_json=?,error=?,telemetry_json=? WHERE id=?',(status,time.time(),time.time(),100 if status=='succeeded' else row['progress'],status,json.dumps(result or {},ensure_ascii=False),str(error)[:2000] if error else None,json.dumps(stats),ident))
            self.event(con,ident,status,error or '')
    def recover(self,owner):
        # A previous process incarnation's lease/worker cannot be trusted. Never rerun automatically.
        with self.database.transaction() as con:
            rows=con.execute("SELECT id,owner_process,heartbeat FROM jobs WHERE status IN ('queued','running','cancel_requested')").fetchall()
            for row in rows:
                con.execute("UPDATE jobs SET status='interrupted',finished_at=?,message='Previous process ownership cannot be recovered',error=? WHERE id=?",(time.time(),'Previous owner='+str(row['owner_process'])+' heartbeat='+str(row['heartbeat']),row['id']))
                self.event(con,row['id'],'interrupted','Startup recovery; manual retry only')
            return len(rows)
