from __future__ import annotations
import argparse, hashlib, json, os, shutil, sqlite3, sys, time
from datetime import datetime, timezone
from pathlib import Path

ALLOWED = {"create", "append"}
def now(): return datetime.now(timezone.utc).isoformat()
def sha256(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()
def layout(root):
    for d in ('queue/pending','queue/processing','queue/completed','queue/failed','payloads','responses','state'):
        (root/d).mkdir(parents=True, exist_ok=True)
def connect(path):
    c=sqlite3.connect(path, timeout=30)
    c.execute('''CREATE TABLE IF NOT EXISTS jobs(job_id TEXT PRIMARY KEY,session_id TEXT,operation TEXT,status TEXT,created_at TEXT,updated_at TEXT,detail TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS sessions(session_id TEXT PRIMARY KEY,mock_conversation_id TEXT,created_at TEXT)''')
    c.commit(); return c
def validate(root, path):
    try: job=json.loads(path.read_text(encoding='utf-8'))
    except Exception as e: raise ValueError(f'invalid manifest JSON: {e}')
    required=('schema_version','job_id','operation','session_id','created_at','status','files')
    missing=[k for k in required if k not in job]
    if missing: raise ValueError('missing fields: '+', '.join(missing))
    if job['schema_version'] != 1: raise ValueError('unsupported schema_version')
    if job['operation'] not in ALLOWED: raise ValueError('unsupported operation')
    if job['status'] != 'pending': raise ValueError('manifest status is not pending')
    if not isinstance(job['files'],list) or not job['files']: raise ValueError('files must be a non-empty array')
    if not str(job['job_id']).startswith('job_') or not str(job['session_id']).startswith('session_'):
        raise ValueError('invalid job/session ID')
    for item in job['files']:
        for k in ('name','stored_name','relative_path','size_bytes','sha256'):
            if k not in item: raise ValueError(f'file entry missing {k}')
        rel=Path(item['relative_path'])
        if rel.is_absolute() or '..' in rel.parts: raise ValueError('unsafe payload path')
        payload=(root/rel).resolve()
        try: payload.relative_to(root.resolve())
        except ValueError: raise ValueError('payload path escapes HEHE root')
        if not payload.is_file(): raise ValueError(f'payload missing: {rel}')
        if payload.stat().st_size != int(item['size_bytes']): raise ValueError(f'size mismatch: {item["stored_name"]}')
        if sha256(payload).lower() != str(item['sha256']).lower(): raise ValueError(f'SHA-256 mismatch: {item["stored_name"]}')
    return job
class MockAdapter:
    def __init__(self, root): self.log=root/'responses'/'mock-submissions.jsonl'
    def submit(self, job, conversation):
        record={'timestamp':now(),'job_id':job['job_id'],'operation':job['operation'],'session_id':job['session_id'],'mock_conversation_id':conversation,'files':[{'name':f['name'],'stored_name':f['stored_name'],'relative_path':f['relative_path'],'sha256':f['sha256']} for f in job['files']],'result':'mock_accepted'}
        with self.log.open('a',encoding='utf-8') as f: f.write(json.dumps(record)+'\n')
        return record
def claim(root):
    candidates=list((root/'queue/pending').glob('*.ready'))
    def ordering(p):
        try:
            m=json.loads(p.read_text(encoding='utf-8'))
            return (m.get('created_at',''), 0 if m.get('operation')=='create' else 1, p.name)
        except Exception:
            return ('9999', 9, p.name)
    for p in sorted(candidates, key=ordering):
        dest=root/'queue/processing'/p.name
        try: os.replace(p,dest); return dest
        except (FileNotFoundError, PermissionError): continue
    return None
def process(root,path,db,adapter):
    jid=path.stem
    try:
        job=validate(root,path); jid=job['job_id']; sid=job['session_id']
        prior=db.execute('SELECT status FROM jobs WHERE job_id=?',(jid,)).fetchone()
        if prior and prior[0]=='completed':
            shutil.move(str(path),str(root/'queue/completed'/path.name)); print(f'[SKIP] {jid}: already completed'); return
        db.execute('''INSERT INTO jobs VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET status='validating',updated_at=excluded.updated_at''',(jid,sid,job['operation'],'validating',job['created_at'],now(),None)); db.commit()
        mapping=db.execute('SELECT mock_conversation_id FROM sessions WHERE session_id=?',(sid,)).fetchone()
        if job['operation']=='create':
            if mapping: raise ValueError('CREATE received for a session that already has a mapping')
            conversation='mock_'+sid.removeprefix('session_')
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(sid,conversation,now()))
        else:
            if not mapping: raise ValueError('APPEND received before CREATE/session mapping')
            conversation=mapping[0]
        db.execute("UPDATE jobs SET status='submitting',updated_at=? WHERE job_id=?",(now(),jid)); db.commit()
        result=adapter.submit(job,conversation)
        db.execute("UPDATE jobs SET status='completed',updated_at=?,detail=? WHERE job_id=?",(now(),json.dumps({'result':result['result']}),jid)); db.commit()
        shutil.move(str(path),str(root/'queue/completed'/path.name))
        print(f'[OK] {jid} -> {job["operation"].upper()} {sid} ({len(job["files"])} file(s))')
    except Exception as e:
        try:
            db.execute("INSERT INTO jobs VALUES(?,?,?,'failed',?,?,?) ON CONFLICT(job_id) DO UPDATE SET status='failed',updated_at=excluded.updated_at,detail=excluded.detail",(jid,'unknown','unknown',now(),now(),str(e))); db.commit()
        except sqlite3.Error: pass
        if path.exists(): shutil.move(str(path),str(root/'queue/failed'/path.name))
        print(f'[FAILED] {jid}: {e}',file=sys.stderr)
def main():
    ap=argparse.ArgumentParser(description='HEHE Windows queue consumer — M3A mock mode')
    ap.add_argument('--root',default=str(Path.home()/'Desktop'/'hehe'))
    ap.add_argument('--poll',type=float,default=1.0); ap.add_argument('--once',action='store_true')
    a=ap.parse_args()
    if a.poll<=0: ap.error('--poll must be greater than zero')
    root=Path(a.root).expanduser().resolve(); layout(root); db=connect(root/'state'/'hehe-agent.sqlite3'); adapter=MockAdapter(root)
    print('HEHE Windows Agent (M3A / mock mode)'); print(f'Root: {root}'); print('No browser or ChatGPT actions will occur.')
    try:
        while True:
            p=claim(root)
            if p: process(root,p,db,adapter); continue
            if a.once: break
            time.sleep(a.poll)
    except KeyboardInterrupt: print('\nStopping agent...')
    finally: db.close()
if __name__=='__main__': main()
