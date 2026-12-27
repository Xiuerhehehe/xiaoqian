"""Local-only, transactional storage for XiaoQian. No browser persistence or text logs."""
from contextlib import contextmanager
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
import uuid
import zlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
import xq_memory as mem
import xq_archive as arc
from xq_memory import LibraryError, field, project_name

DATA = Path.home()/'AppData'/'LocalLow'/'XiaoQian-Community'/'data'
DB_NAME = 'xiaoqian.db'
INVALID = '本地记录暂时无法读取。请使用原 Windows 账户，保留数据文件并重新打开小千。'
STALE = '此会话已在另一个页面更新或删除，请从左侧重新打开。未覆盖已有内容。'

class Blob(C.Structure):
    _fields_ = [('count', W.DWORD), ('address', C.c_void_p)]

def windows_key(value, opening=False):
    """Use Windows user-scoped DPAPI, never machine scope or a plaintext fallback."""
    buffer=C.create_string_buffer(value)
    src=Blob(len(value),C.addressof(buffer))
    dst=Blob()
    func=C.windll.crypt32.CryptUnprotectData if opening else C.windll.crypt32.CryptProtectData
    if not func(C.byref(src),None,None,None,None,1,C.byref(dst)):
        raise LibraryError(INVALID)
    try:return C.string_at(dst.address,dst.count)
    finally:C.windll.kernel32.LocalFree(C.c_void_p(dst.address))

def now():
    return int(time.time())

def uid():
    return uuid.uuid4().hex

def check_id(value):
    if not isinstance(value,str) or len(value)!=32 or any(c not in '0123456789abcdef' for c in value):
        raise LibraryError('此记录的编号无效，请重新打开。')
    return value

def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()

SCHEMA = """
PRAGMA foreign_keys=ON;
PRAGMA secure_delete=ON;
PRAGMA temp_store=MEMORY;
PRAGMA synchronous=FULL;
CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY, v BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY, updated INTEGER NOT NULL,
   rev INTEGER NOT NULL, meta BLOB NOT NULL, state BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS ordering ON chats(updated DESC);
CREATE TABLE IF NOT EXISTS lines(chat TEXT REFERENCES chats(id) ON DELETE CASCADE,
   pos INTEGER NOT NULL, body BLOB NOT NULL, PRIMARY KEY(chat,pos));
CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS versions06(note TEXT REFERENCES memories(id) ON DELETE CASCADE,
 rev INTEGER NOT NULL, data BLOB NOT NULL, PRIMARY KEY(note,rev));
""" + arc.SCHEMA

class Vault:
    def __init__(self, folder=DATA):
        folder=Path(folder)
        folder.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock()
        self.tokens={}
        self.db=sqlite3.connect(folder/DB_NAME,timeout=5,check_same_thread=False,isolation_level=None)
        try:
            self.db.executescript(SCHEMA)
            with self.tx():
                key=self.db.execute("SELECT v FROM config WHERE k='key1'").fetchone()
                if not key:
                    if any(self.db.execute('SELECT 1 FROM '+tbl+' LIMIT 1').fetchone() for tbl in ('config','chats','memories')):
                        raise LibraryError(INVALID)
                    raw=AESGCM.generate_key(bit_length=256)
                    self.db.execute("INSERT INTO config VALUES('key1',?)",(windows_key(raw),))
                else:raw=windows_key(key[0],True)
                self.aead=AESGCM(raw)
                if not key:self.set_config('prefs',mem.DEFAULTS)
                self.prefs()
        except Exception:
            self.db.close()
            raise

    @contextmanager
    def tx(self):
        with self.lock:
            try:
                self.db.execute('BEGIN IMMEDIATE')
                yield self
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def seal(self,where,value):
        iv=secrets.token_bytes(12)
        body=zlib.compress(encoded(value),level=2)
        return iv+self.aead.encrypt(iv,body,where.encode())

    def open(self,where,blob):
        try:
            return json.loads(zlib.decompress(self.aead.decrypt(blob[:12],blob[12:],where.encode())))
        except Exception as exc:
            raise LibraryError(INVALID) from exc

    def set_config(self,k,v):
        self.db.execute('INSERT OR REPLACE INTO config VALUES(?,?)',(k,self.seal('cfg:'+k,v)))

    def config(self,k,default=None):
        r=self.db.execute('SELECT v FROM config WHERE k=?',(k,)).fetchone()
        return self.open('cfg:'+k,r[0]) if r else default

    def prefs(self):
        return {**mem.DEFAULTS,**self.config('prefs',{})}

    def list_chats(self):
        return [dict(id=i,updated=u,rev=r,**self.open('meta:'+i,b))
                for i,u,r,b in self.db.execute('SELECT id,updated,rev,meta FROM chats ORDER BY updated DESC,rowid DESC')]

    def info(self,sid,revision=None):
        r=self.db.execute('SELECT rev,updated,meta,state FROM chats WHERE id=?',(check_id(sid),)).fetchone()
        if not r or (revision is not None and r[0]!=revision):raise LibraryError(STALE)
        return dict(id=sid,rev=r[0],updated=r[1],**self.open('meta:'+sid,r[2])),self.open('state:'+sid,r[3])

    def lines(self,sid,reverse=False):
        sql='SELECT pos,body FROM lines WHERE chat=? ORDER BY pos'+(' DESC' if reverse else '')
        for pos,raw in self.db.execute(sql,(sid,)):
            yield pos,self.open(f'line:{sid}:{pos}',raw)

    def line(self,sid,pos):
        r=self.db.execute('SELECT body FROM lines WHERE chat=? AND pos=?',(sid,pos)).fetchone()
        if not r:raise LibraryError(STALE)
        return self.open(f'line:{sid}:{pos}',r[0])

    def get_chat(self,sid,activate=False):
        meta,state=self.info(sid)
        rows=[row for _,row in self.lines(sid)]
        if len(rows)!=meta['size']:raise LibraryError(INVALID)
        if activate:self.set_config('last',sid)
        return dict(**meta,**state,rows=rows)

    def save(self,meta,state,rows,activate=True):
        """Atomic optimistic revision check. Only changed display rows are rewritten."""
        sid=check_id(meta['id'])
        rev=meta['rev']
        when=time.time_ns()//1000000
        raw={k:v for k,v in meta.items() if k not in ('id','rev','updated')}
        args=(when,rev+1,self.seal('meta:'+sid,raw),self.seal('state:'+sid,state),sid)
        if rev:
            if self.db.execute('UPDATE chats SET updated=?,rev=?,meta=?,state=? WHERE id=? AND rev=?',args+(rev,)).rowcount!=1:
                raise LibraryError(STALE)
        else:
            if self.db.execute('INSERT OR IGNORE INTO chats(updated,rev,meta,state,id) VALUES(?,?,?,?,?)',args).rowcount!=1:
                raise LibraryError(STALE)
        for pos,row in rows.items():
            self.db.execute('INSERT OR REPLACE INTO lines VALUES(?,?,?)',
                            (sid,pos,self.seal(f'line:{sid}:{pos}',row)))
        if activate:self.set_config('last',sid)
        return dict(id=sid,rev=rev+1,updated=when,**raw)

    def find(self,text):
        text=field(text,100,'搜索词',True).casefold()
        found=[]
        for meta in self.list_chats():
            sid=meta['id']
            hit=None
            if not text or text in (meta['title']+'\n'+meta['project']).casefold():
                hit=dict(snippet='',pos=None)
            else:
                for pos,row in self.lines(sid):
                    body=row.get('text','')+' '+' '.join(f['name'] for f in row.get('files',[]))
                    offset=body.casefold().find(text)
                    if offset>=0:
                        hit=dict(snippet=('…' if offset>28 else '')+body[max(0,offset-28):offset+68],pos=pos)
                        break
            if hit:found.append(dict(**meta,**hit))
            if len(found)>=100:break
        return found

    def note(self,i):
        r=self.db.execute('SELECT data FROM memories WHERE id=?',(check_id(i),)).fetchone()
        return self.open('note:'+i,r[0]) if r else None

    def notes(self):
        return [self.open('note:'+i,b) for i,b in self.db.execute('SELECT id,data FROM memories')]

    def save_note(self,m):
        i=m['id']
        old=self.note(i)
        if old and old['rev']!=m['rev'] and any(old.get(k)!=m.get(k) for k in ('text','project','kind','core','pinned')):
            rev=old['rev']
            self.db.execute('INSERT OR IGNORE INTO versions06 VALUES(?,?,?)',(i,rev,self.seal(f'ver:{i}:{rev}',old)))
            self.db.execute('DELETE FROM versions06 WHERE note=? AND rev NOT IN (SELECT rev FROM versions06 WHERE note=? ORDER BY rev DESC LIMIT 5)',(i,i))
        self.db.execute('INSERT INTO memories VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(i,self.seal('note:'+i,m)))

    def versions(self,i):
        check_id(i)
        return [self.open(f'ver:{i}:{v}',b) for v,b in self.db.execute('SELECT rev,data FROM versions06 WHERE note=? ORDER BY rev DESC',(i,))]

    def new_note(self,n,origin,source=None,pos=None):
        t=now()
        item=dict(**n,id=uid(),created=t,updated=t,used=t,rev=1,origin=origin,source=source,pos=pos)
        self.save_note(item)
        return item

    def forget(self,notes,prefs):
        if not prefs['forget']:return notes
        keep=[]
        for m in notes:
            if mem.expire(m):self.db.execute('DELETE FROM memories WHERE id=?',(m['id'],))
            else:keep.append(m)
        return keep

    def snapshot(self):
        p=self.prefs()
        ns=self.forget(self.notes(),p)
        ns.sort(key=lambda m:(m.get('core',False),m['pinned'],m['updated']),reverse=True)
        return dict(sessions=self.list_chats(),prefs=p,notes=ns,last=self.config('last'))

    def ticket(self,action,m,previous):
        # Review and undo payloads stay in this web process, never in browser storage.
        token=secrets.token_urlsafe(20)
        self.tokens={k:v for k,v in list(self.tokens.items())[-127:] if v[0]>now()}
        self.tokens[token]=(now()+600,action,m,previous)
        return token

    def propose(self,pending,sid,pos):
        if not pending:return None
        if 'refuse' in pending:return dict(status='refused',text=pending['refuse'])
        origin='explicit' if pending['explicit'] else 'auto'
        n=pending['note']
        items=self.notes()
        how,old=mem.conflict(n,items)
        near=False
        if how=='new' and pending.get('near'):
            old=next((x for x in items if x['id']==pending['near'] and x['project']==n['project']),None)
            if old:how='conflict';near=True
        if how=='same':return dict(status='same',text=old['text'],id=old['id'])
        if how=='conflict':
            replacement={**old,**n,'origin':'explicit','source':sid,'pos':pos,'pinned':old['pinned'],
                         'rev':old['rev']+1,'updated':now(),'used':now()}
            return dict(status='review',text=n['text'],previous=old['text'],id=old['id'],similar=near,project=n['project'],kind=n['kind'],
                        token=self.ticket('replace',replacement,old))
        if len(items)>=mem.MAX_NOTES:return dict(status='refused',text='记忆已满，请先在记忆管理中整理。')
        m=self.new_note(n,origin,sid,pos)
        return dict(status='saved',text=m['text'],id=m['id'],token=self.ticket('undo',m,None))

    def redeem(self,d):
        value=self.tokens.get(d.get('token'))
        err=LibraryError('此操作已过期或记忆已更改，请在记忆管理中查看。')
        if not value or value[0]<=now() or value[1]!=d['op']:raise err
        _,action,m,prior=value
        current=self.note(m['id'])
        expected=m if action=='undo' else prior
        if not current or current['rev']!=expected['rev']:raise err
        if action=='undo':
            if prior:self.save_note(dict(prior,rev=current['rev']+1))
            else:self.db.execute('DELETE FROM memories WHERE id=?',(m['id'],))
            result=None
        else:
            self.save_note(m)
            result=dict(status='updated',text=m['text'],id=m['id'],token=self.ticket('undo',m,prior))
        self.tokens.pop(d['token'],None)
        return result

    def manual(self,d):
        op=d['op']
        old=None
        if op!='add':
            old=self.note(d.get('id'))
            if not old or d.get('rev')!=old['rev']:raise LibraryError('记忆已更改，请重新打开记忆管理。')
            if op=='remove':
                self.db.execute('DELETE FROM memories WHERE id=?',(old['id'],))
                return
            if op=='pin':
                self.save_note(dict(old,pinned=not old['pinned'],core=False,rev=old['rev']+1,updated=now()))
                return
        item=mem.make_note(d.get('text'),d.get('kind'),d.get('project',''),d.get('pinned',False))
        core=d.get('core',old and old.get('core',False) or False)
        if type(core) is not bool:raise LibraryError('核心标记无效。')
        if core:item['pinned']=True
        item['core']=core
        notes=self.notes()
        how,_=mem.conflict(item,notes,old and old['id'])
        if how!='new':raise LibraryError('已存在同一项记忆，请找到旧记录后直接编辑。')
        if old:
            self.save_note({**old,**item,'rev':old['rev']+1,'origin':'manual','updated':now()})
        else:
            if len(notes)>=mem.MAX_NOTES:raise LibraryError('记忆已满，请先整理。')
            source=d.get('source')
            pos=d.get('pos')
            if source is not None:
                check_id(source)
                if type(pos) is not int or pos<0 or self.line(source,pos).get('role')!='user':
                    raise LibraryError('找不到这条用户消息，请从会话中重新选择。')
            else:pos=None
            if d.get('insight'):
                v=next((v for v in arc.candidates(self,item['project']) if v['id']==d['insight']),None)
                if not v or not any(x['id']==source and x['pos']==pos for x in v['sources']):
                    raise LibraryError('候选已变化或范围不匹配，请刷新后重新确认。')
                arc.dismiss(self,d)
                item['evidence']=v['sources']
                self.new_note(item,'insight',source,pos)
            else:self.new_note(item,'manual',source,pos)

    def transfer(self,d):
        if d['op']=='export':
            return dict(format='xiaoqian-memory-1',items=[
                {k:m.get(k,False) for k in ('text','kind','project','pinned','core')} for m in self.notes()])
        obj=d.get('file')
        if not isinstance(obj,dict) or obj.get('format')!='xiaoqian-memory-1':
            raise LibraryError('只支持小千导出的记忆 JSON 文件。')
        rows=obj.get('items')
        if not isinstance(rows,list) or len(rows)>mem.MAX_NOTES:raise LibraryError('导入文件格式异常或超过 2,000 条。')
        notes=self.notes()
        added=0
        for row in rows:
            if not isinstance(row,dict) or len(notes)>=mem.MAX_NOTES:continue
            try:n=mem.make_note(row.get('text'),row.get('kind'),row.get('project',''),row.get('pinned',False))
            except LibraryError:continue
            if row.get('core') is True:n.update(core=True,pinned=True)
            if mem.conflict(n,notes)[0]!='new':continue
            notes.append(self.new_note(n,'import'))
            added+=1
        return dict(added=added,skipped=len(rows)-added)

    def request(self,d):
        op=d.get('op')
        if op=='refreshLayers':return arc.manual(self,d)
        with self.tx():
            extra={}
            if op=='layers':return arc.panel(self,d)
            if op=='versions':return dict(items=self.versions(d.get('id')))
            if op=='open':return dict(chat=self.get_chat(d.get('id'),d.get('activate',True)))
            if op=='search':return dict(results=self.find(d.get('text','')))
            if op=='boot':
                snap=self.snapshot()
                last=snap['last']
                if last and any(m['id']==last for m in snap['sessions']):snap['chat']=self.get_chat(last)
                elif snap['sessions']:snap['chat']=self.get_chat(snap['sessions'][0]['id'])
                return snap
            if op=='prefs':
                p=self.prefs()
                k=d.get('key');v=d.get('value')
                if k not in p or (k=='theme' and v not in ('system','light','dark')) or (k!='theme' and type(v) is not bool):
                    raise LibraryError('该设置不可用。')
                p[k]=v
                self.set_config('prefs',p)
                if k in ('history','semantic','recall'):arc.reset(self)
                if not arc.insights_enabled(p) or k=='semantic':arc.clear_insights(self)
            elif op=='dismissInsight':
                arc.dismiss(self,d)
            elif op=='restoreVersion':
                old=self.note(d.get('id'))
                v=next((v for v in self.versions(d['id']) if v['rev']==d.get('version')),None)
                if not old or not v:raise LibraryError(STALE)
                self.manual(dict(v,op='edit',rev=d.get('rev'),core=bool(v.get('core'))))
            elif op in ('delete','rename'):
                sid=d.get('id')
                meta,state=self.info(sid,d.get('rev',-1))
                if op=='delete':
                    self.db.execute('DELETE FROM chats WHERE id=?',(sid,))
                    arc.clear_insights(self)
                    if self.config('last')==sid:self.set_config('last',None)
                else:
                    meta['title']=field(d.get('title'),72,'会话标题').replace('\n',' ')
                    self.save(meta,state,{},activate=False)
            elif op in ('clearNotes','clearChats'):
                if d.get('confirm')!=op:raise LibraryError('请先确认清空。')
                arc.clear_insights(self)
                if op=='clearNotes':self.db.execute('DELETE FROM memories')
                else:
                    self.db.execute('DELETE FROM chats')
                    self.db.execute("DELETE FROM config WHERE k='hidden06'")
                    self.set_config('last',None)
                self.tokens.clear()
            elif op in ('add','remove','pin','edit'):self.manual(d)
            elif op in ('replace','undo'):extra['memory']=self.redeem(d)
            elif op=='export':return self.transfer(d)
            elif op=='import':extra.update(self.transfer(d))
            elif op!='list':raise LibraryError('未知的本地记录操作。')
            return {**self.snapshot(),**extra}

_instance=None
_init=threading.Lock()
def vault():
    global _instance
    if _instance is None:
        with _init:
            if _instance is None:_instance=Vault()
    return _instance
