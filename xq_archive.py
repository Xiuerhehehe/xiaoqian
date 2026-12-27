"""Local, rebuildable index. All snippets, summaries and CPU embeddings are sealed.
The source lines remain authoritative. Never index assistant output or attachments.
"""
import base64
import collections
import datetime as dt
import hashlib
import re
import time

import xq_memory as mem
import xq_recall as recall
import xq_smart as smart

SCHEMA="""
CREATE TABLE IF NOT EXISTS digest06(
 chat TEXT PRIMARY KEY REFERENCES chats(id) ON DELETE CASCADE,
 upto INTEGER NOT NULL, rev INTEGER NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS passage06(
 chat TEXT REFERENCES chats(id) ON DELETE CASCADE,
 pos INTEGER NOT NULL, data BLOB NOT NULL, PRIMARY KEY(chat,pos));
"""
DAY=86400
BATCH=32
# Inputs to automatic history processing are more restricted than a manual sidebar search.
PRIVATE=re.compile(r'账号|帐号|账户|家庭住址|地址是|门锁|证件|手机号|微信号|微信是|联系方式|医院|病情|生病|抑郁|焦虑症|薪水|工资|收入|银行卡|学校是|定位|性取向|性经历|宗教|政治倾向|[^\s]+@[^\s]+|[\u4e00-\u9fff]{2,}(?:路|街道)\d+号')
TODO=re.compile('待办|待完成|尚未|未完成|还没|下一步|下次再|明天继续|之后继续|留到|等会再|计划|准备做')
FINISH=re.compile('已经完成|已完成|不用继续|取消计划|做完了|完工了|全部完成|不做了')
SMALL=re.compile(r'^(?:小千|千千|早安|早上好|晚上好|谢谢|你好|收到|好呀|没问题|行|好|好的|是的|知道了|嗯|确定|可以|再见|晚安|继续|ok|对的|在吗|嗨|哈喽|辛苦了|没事|你是谁|打个招呼|请介绍一下你自己|[，,。!！~～？?\s])+$',re.I)

def allowed(row):
    text=recall.plain_request(row)
    if not text or row.get('files') or PRIVATE.search(text) or SMALL.fullmatch(text):return ''
    if text.startswith('/') or len(text)<3 or re.search(r'不要存|不希望被记录|不要回忆|清空记忆|删除记忆|忘掉|忘记这|只回复收到$|^[\d\s+*/×÷=()？?-]+$',text):return ''
    return text

def enabled(p):
    return p['history'] and p['recall']

def insights_enabled(p):
    return enabled(p) and p['insights'] and p['auto'] and p['learn']

def encode(text):
    # 512 float16 components. Use the same frozen encoder for questions and records.
    return base64.b64encode(smart.encoder()(text).astype('<f2').tobytes()).decode('ascii')

def vector(raw):
    import numpy as np
    return np.frombuffer(base64.b64decode(raw),dtype='<f2').astype('float32')

def summary(parts):
    # Extractive summary, derived only from eligible user speech. Keep the goal and recent turns.
    if not parts:return dict(parts=[],text='',todo='')
    unique={}
    for p in parts:
        k=mem.normalized(p['text'])
        unique.pop(k,None)
        unique[k]=p
    items=list(unique.values())
    task=''
    for p in items:
        if FINISH.search(p['text']):task=''
        elif TODO.search(p['text']):task=p['text'][:95]
    if len(items)>4:items=items[:1]+items[-3:]
    result=[dict(pos=p['pos'],text=recall.excerpt(p['text'],'',88),sent=p['sent']) for p in items]
    return dict(parts=result,text=' · '.join(p['text'] for p in result),todo=task)

def digest(db,sid):
    row=db.db.execute('SELECT upto,rev,data FROM digest06 WHERE chat=?',(sid,)).fetchone()
    if not row:return -1,0,summary([])
    return row[0],row[1],db.open('digest06:'+sid,row[2])

def part(db,sid,pos,raw):
    return dict(db.open(f'passage06:{sid}:{pos}',raw),pos=pos,id=sid)

def documents(db,sid,limit=20000):
    sql='SELECT pos,data FROM passage06 WHERE chat=? ORDER BY pos DESC LIMIT ?'
    for pos,raw in db.db.execute(sql,(sid,limit)):
        yield part(db,sid,pos,raw)

def extract(db,sid,upto,limit=BATCH,reverse=False):
    order='DESC' if reverse else 'ASC'
    last=upto
    items=[]
    for pos,raw in db.db.execute(f'SELECT pos,body FROM lines WHERE chat=? AND pos>? ORDER BY pos {order} LIMIT ?',(sid,upto,limit)):
        last=max(last,pos)
        row=db.open(f'line:{sid}:{pos}',raw)
        text=allowed(row)
        if text:
            items.append(dict(pos=pos,sent=row.get('sent',0),text=recall.excerpt(text,'',360)))
    return items,last

def live_digest(db,meta):
    # Reflect new messages immediately, including before the idle indexer catches up.
    upto,rev,d=digest(db,meta['id'])
    if rev!=meta['rev'] and upto<meta['size']-1:
        pending,_=extract(db,meta['id'],upto,44,True)
        if pending:d=summary(d['parts']+pending[::-1])
    return d

def backlog(db):
    return db.db.execute('SELECT count(*) FROM chats c LEFT JOIN digest06 d ON c.id=d.chat WHERE d.rev IS NULL OR c.rev<>d.rev').fetchone()[0]

def step(vault,stop=lambda:False):
    # Snapshot a small append-only batch. No ONNX calls inside a SQLite transaction.
    with vault.tx() as db:
        prefs=db.prefs()
        if not enabled(prefs):return False
        row=db.db.execute('SELECT c.id,c.rev,c.meta FROM chats c LEFT JOIN digest06 d ON c.id=d.chat WHERE d.rev IS NULL OR c.rev<>d.rev ORDER BY c.updated DESC LIMIT 1').fetchone()
        if not row:return False
        sid,rev,raw=row
        meta=db.open('meta:'+sid,raw)
        upto,prev,old=digest(db,sid)
        items,last=extract(db,sid,upto)
    merged=summary(old['parts']+items)
    if not any(TODO.search(p['text']) or FINISH.search(p['text']) for p in items):
        merged['todo']=old['todo']
    if prefs['semantic']:
        for p in items:
            if stop():return False
            p['v']=encode(p['text'])
        if merged['text']:
            merged['v']=old.get('v') if merged['text']==old['text'] else None
            if not merged['v']:merged['v']=encode(merged['text'])
    with vault.tx() as db:
        if db.prefs()!=prefs or db.db.execute('SELECT rev FROM chats WHERE id=?',(sid,)).fetchone()!=(rev,):return False
        if digest(db,sid)[:2]!=(upto,prev):return False
        for p in items:
            pos=p['pos']
            db.db.execute('INSERT OR REPLACE INTO passage06 VALUES(?,?,?)',(sid,pos,db.seal(f'passage06:{sid}:{pos}',p)))
        done=last>=meta['size']-1
        db.db.execute('INSERT OR REPLACE INTO digest06 VALUES(?,?,?,?)',(sid,last,rev if done else 0,db.seal('digest06:'+sid,merged)))
    return True

def reset(db):
    db.db.execute('DELETE FROM digest06')
    db.db.execute('DELETE FROM passage06')

# A closed vocabulary prevents automatic inference of identity or sensitive traits.
# Phrase matches seed topic clusters. Near synonyms can join by vector similarity.
TOPICS=[
    ('本地部署','多次关注本地部署和离线运行',r'本地部署|本地运行|离线部署|离线运行|本机部署|本机运行|断网使用|离线使用'),
    ('免费方案','选方案时经常关注是否免费',r'完全免费|不花钱|不要付费|免费方案|免费使用|免费的|零成本'),
    ('兼容与备份','改动前经常要求保留原有功能或做好备份',r'保留原|不影响|不要影响|别修改原|不要改动原|做好备份|先备份'),
    ('编程','多次讨论 Python 编程',r'python|派森'),
    ('模型开发','多次讨论模型训练或微调',r'模型训练|训练.{0,6}模型|微调|lora|量化模型'),
    ('AI 记忆','多次关注 AI 记忆与跨会话功能',r'记忆系统|跨会话|长期记忆|记忆功能|历史检索|上下文压缩'),
    ('简短表达','经常要求简短回答或先给结论',r'简短|简洁|精简|先.{0,3}结论|简单点|长话短说|简明扼要'),
    ('详细讲解','经常要求分步骤或详细讲解',r'详细说明|具体一点|详细一点|逐步讲|一步一步|详细讲|分步骤|详细解释'),
    ('学习安排','多次讨论学习和复习安排',r'学习计划|复习|备考|错题|学习安排|复习计划'),
    ('视觉设计','多次关注界面设计与布局',r'界面设计|页面布局|网页设计|布局|配色|美化界面'),
    ('绘画','多次提出绘画或插画需求',r'画一|画个|帮我画|插画|绘制|绘画|画图'),
    ('写作','多次讨论写作或文字润色',r'写作|写一篇|润色|改写|作文|文章结构'),
    ('奶茶','多次讨论奶茶口味',r'奶茶|珍珠奶绿|三分糖|少冰')
]
TOPICS=[(k,t,re.compile(expr,re.I)) for k,t,expr in TOPICS]
def group_id(project,key):
    return hashlib.sha256((project+'\x00'+key).encode()).hexdigest()[:24]

def cluster(db):
    groups=collections.defaultdict(dict)
    # Keep only a rolling evidence sample. Count chats, never the number of repeated prompts.
    count=0
    for m in db.list_chats()[:300]:
        if count>=1200:break
        for p in documents(db,m['id'],min(30,1200-count)):
            count+=1
            if not p['sent'] or p['sent']<time.time()-90*DAY:continue
            text=p['text']
            if re.search('不想|不喜欢|不再|不需要|讨厌|拒绝|转述|假设|避免|并非|不是|不要用|别用|不感兴趣',text):continue
            for key,label,pattern in TOPICS:
                if pattern.search(text):
                    group=groups[m['project'],key,label]
                    group.setdefault(m['id'],p)
    result=[]
    for (project,key,label),items in groups.items():
        if len(items)<2:continue
        rows=list(items.values())
        # Within each topic remove isolated mentions if a consistent subset exists.
        if len(rows)>=3 and all(p.get('v') for p in rows):
            import numpy as np
            a=np.stack([vector(p['v']) for p in rows])
            mean=a.mean(axis=0)
            keep=[p for p,score in zip(rows,a@mean) if score>=.44]
            if len(keep)>=2:rows=keep
        rows.sort(key=lambda p:p['sent'],reverse=True)
        result.append(dict(id=group_id(project,key),project=project,topic=key,text=label,
                       confidence='高' if len(rows)>=4 and len({dt.date.fromtimestamp(p['sent']) for p in rows})>=2 else '中' if len(rows)>=3 else '低',
                       count=len(rows),first=rows[-1]['sent'],last=rows[0]['sent'],
                       sources=[dict(id=p['id'],pos=p['pos']) for p in rows[:6]]))
    return sorted(result,key=lambda x:(x['count'],x['last']),reverse=True)

def rebuild(db):
    if not insights_enabled(db.prefs()):raise mem.LibraryError('请先开启跨会话记忆、历史消息检索、自动记忆、偏好学习和用户洞察。')
    values=cluster(db)
    hidden=set(db.config('hidden06',[]))
    db.set_config('insights06',[v for v in values if v['id'] not in hidden])
    db.set_config('last06',int(time.time()))

def clear_insights(db):
    db.db.execute("DELETE FROM config WHERE k IN ('insights06','last06')")

def candidates(db,project):
    if not insights_enabled(db.prefs()):return []
    return [v for v in db.config('insights06',[]) if v['project']==project and v['last']>=time.time()-90*DAY]

def dismiss(db,d):
    project=mem.project_name(d.get('project',''))
    if not any(v['id']==d.get('insight') for v in candidates(db,project)):
        raise mem.LibraryError('候选已发生变化，请刷新后再试。')
    hidden=db.config('hidden06',[])
    hidden.append(d['insight'])
    db.set_config('hidden06',hidden[-2000:])
    db.set_config('insights06',[v for v in db.config('insights06',[]) if v['id']!=d['insight']])

def panel(db,d):
    scope=mem.project_name(d.get('project',''))
    prefs=db.prefs()
    result=dict(recent=[],insights=candidates(db,scope),last=db.config('last06',0),pending=backlog(db),
                ready=0,passages=0,issue=_issue,project=scope)
    if not enabled(prefs):return result
    for m in db.list_chats():
        if m['project']!=scope:continue
        sid=m['id']
        result['passages']+=db.db.execute('SELECT count(*) FROM passage06 WHERE chat=?',(sid,)).fetchone()[0]
        if digest(db,sid)[1]==m['rev']:result['ready']+=1
        if len(result['recent'])>=15 or not prefs['recent']:continue
        s=live_digest(db,m)
        if s['text']:
            title=m['title']
            if PRIVATE.search(title) or mem.NO_SAVE.search(title) or mem.sensitive(title):title='本地会话'
            result['recent'].append(dict(id=sid,title=title,updated=m['updated'],text=s['text'],
                                         todo=s['todo'],pos=s['parts'][-1]['pos']))
    return result

_issue=''
def maintain(get_vault,gate):
    """Idle, low priority CPU work only. No second model process, no network."""
    global _issue
    while True:
        time.sleep(.65)
        vault=get_vault()
        if not vault or gate.locked():continue
        try:
            if step(vault,gate.locked):
                _issue=''
                continue
            if gate.locked():continue
            with vault.tx() as db:
                if insights_enabled(db.prefs()) and not backlog(db) and time.time()-db.config('last06',0)>7*DAY:
                    rebuild(db)
            _issue=''
            time.sleep(5)
        except Exception as exc:
            _issue='后台整理暂时不可用，仍可按原文查找。'
            print('Archive idle:',type(exc).__name__,flush=True)
            time.sleep(60)

def manual(vault,d):
    # Limit each click. Never monopolize the local service to backfill a large import.
    global _issue
    until=time.monotonic()+4
    try:
        while time.monotonic()<until and step(vault):pass
        _issue=''
    except Exception as exc:
        _issue='语义整理未完成，仍可按原文查找。'
        print('Archive refresh:',type(exc).__name__,flush=True)
    with vault.tx() as db:
        if insights_enabled(db.prefs()):rebuild(db)
        return panel(db,d)
