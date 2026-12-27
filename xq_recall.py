"""Bounded literal lookup of earlier user messages. See xq_layers for semantic fallback."""
import re
import time
import unicodedata
from datetime import date,timedelta
import xq_memory as mem

ABOUT_HISTORY=re.compile(
    r'(?:能否|能不能|能|可以|会不会|会|如何|怎么|是否)(?:直接|自动|够|不能|查看|随意|自己|主动)*'
    r'(?:读|查|看|访问|获得|获取|知|记|检索|翻|用|了解|引用).{0,12}(?:别的|其他|其它|跨|之前|以前|所有|全部|历史|其他的|其它的|另外)'
    r'.{0,7}(?:会话|聊天|对话|上下文|消息|记录)|'
    r'(?:跨会话|历史记录|自动记忆|记忆系统|记忆功能|跨对话).{0,10}(?:怎么|如何|开启|启用|开了|打开|生效|运行|原理|工作|可以|能|有用)|'
    r'(?:怎么|如何|有没有|是否|开了|开启|支持|启用).{0,8}(?:跨会话|跨对话|记忆系统|记忆功能|自动记忆|历史检索)')
NO_LOOKUP=re.compile(r'(?:不用|不要|不要再|别|不许|禁止|无需|请勿).{0,7}(?:查|看|翻|读取|引用|参考|使用|检索|回忆|调用|用).{0,8}(?:历史|记忆|之前|过去|上次|其他|其它|旧|别的|对话|会话)|只(?:看|用|根据|参考)(?:这次|本次|当前|本轮)')
HAS_PAST=re.compile(r'以前|上一次|上次|上回|之前|曾经|刚才|刚刚|先前|昨天|昨日|前天|前几天|上周|上个月|过去|上一个|上一段|前面|上个|上一条|最近|最早|原来|当时|那次|别的会话|其他会话|其它会话|别的对话|其他对话|其它对话')
HISTORY_WORD=re.compile(r'聊天记录|聊天历史|历史(?:记录|会话|消息|对话)|会话记录|以前的对话|对话记录|其他会话|其它会话|别的会话|之前的聊天')
ACT=re.compile(r'(?:我|有没|是否|曾|你|前|经|还|才|天|次|回|常|时|先|里|过|了|有)?(?:让你|叫你|请你|找你|要你|麻烦你|拜托你|要求你|问你|发给你|告诉你|跟你说|和你说|你帮我|帮我|你给我)|'
               r'(?:聊|画|写|提到|提及|问|说|做|请求|讨论|安排|告诉|发|看|给|要求|生成|提|讲|谈|提起|用|提问|设计)(?:过|的|了|啥|什么)|'
               r'(?:我[们俩]?(?:都|还)?(?:问|让|说|提|发|给|聊|讲|谈|做|讨论)|我们?.{0,8}你|你.{0,9}(?:画|写|做|发|帮)|内容|聊到|原话|原文|上下文|那段代码|代码|那张图)')
PAST_CHECK=re.compile(r'(?:有没有|是否|是不是|可曾|有没|有木有|记不记得|记得我|还记得|记得不|记得吗|还记不记得).{0,22}(?:让你|找你|请你|叫你|要你|问你|帮我|给我|说过|问过|提过|做过|画过|写过|发过|聊过|告诉过|和你|跟你|谈过|要求过)|'
                      r'(?:让你|叫你|请你|找你|要你|提到|我有|你帮我|你给我|咱们|我们|我说|我提|我问|你画|你写|聊|做|谈).{0,36}过.{0,35}(?:吗|没|么|嘛|什么|啥|谁|哪|[?？])')
LOOKUP=re.compile(r'查一?下|查询|搜索|检索|搜一?下|翻一?下|帮我找|帮我查|找一下|找找|回忆|还记得|记不记得|看看|看一下|找出来|回顾|回想|记得吗|回看')
CONTINUE=re.compile(r'接着|继续|接上|沿用|基于|按(?:照)?(?:我|上次|之前|以前)|接下来|上次那|再(?:画|写|做|解释|生成|修改|发我|给我)|重新(?:画|写|做|解释|生成|修改|发我|给我)|改成|修改|接着做|这次帮|在此基础|再帮|然后|并且|分析一下|告诉我怎么|给出代码|怎么实现')
ABOUT_USER=re.compile(r'(?:关于我|你对我|还记得我|记得我|我的.{0,12}(?:是谁|是什么|叫啥|叫什么|有哪些)|我最.{0,12}(?:谁|什么)|我的?(?:宠物|猫|狗|生日|名字|昵称|家乡).{0,8}(?:吗|是|叫)|我是谁)')
QUESTION=re.compile(r'[?？]|吗|么|哪|什么|多少|怎么|谁|有没有|是不是|是否|记得|查查|查询|搜|回顾|看看|看下|看一看|说说|找找|提到过|记不记得|原话|告诉我|谈谈|有没|啥|干嘛')
META_QUERY=re.compile(r'^(?:/查历史|/历史|/history)(?:[：:\s]+|$)',re.I)
MENTION=re.compile(r'举例|例如|假如|假设|如果|比如|以下是|翻译这句|模拟对话|原话是|他让我|她让我|引用|我没(?:有)?让|别让|不用画|不要画|不用写|不要写|你刚说|我没(?:有)?说')
REQUEST_ONLY=re.compile(r'(?:让你|请你|叫你|要求你|请求你|拜托你|找你|你帮我|麻烦你|你给我|要你|让小千|叫小千)')
YESNO=re.compile(r'有没有|是否|是不是|有没|有木有|可曾|对不对|过.{0,24}(?:吗|没有|没|嘛|么|[?？])')
ABOUT_AUTO=re.compile(r'(?:自动|怎么判断|如何判断|什么情况|什么内容|什么时候|如何决定|哪些).{0,12}(?:记忆|记住|收录|保存)|(?:记忆|记住).{0,12}(?:怎么判断|如何判断|规则|标准|自动|条件)')

CURRENT_SOURCE=re.compile(r'附件|文档|资料|表格|截图|图片|照片|文件|上传|课件|图里|图上|上文|原文中|这段话|上述|上面这|上下文中|上述内容|\.pdf|\.docx|\.pptx|\.xlsx',re.I)

def intent(q):
    """Require retrospective intent. An ordinary request never queries other conversations."""
    q=q.strip()
    if not q or len(q)>450 or '\n' in q or NO_LOOKUP.search(q):return ''
    if META_QUERY.match(q):return 'search'
    if ABOUT_AUTO.search(q) and re.search('判断|标准|规则|如何|怎么|哪些|什么时候|什么情况',q):return 'ability'
    if mem.NO_SAVE.search(q):return ''
    if mem.EXPLICIT.match(q) and not re.search('了什么|了吗|哪些',q):return ''
    if MENTION.search(q):return ''
    past=bool(HAS_PAST.search(q))
    if CURRENT_SOURCE.search(q) and not (HISTORY_WORD.search(q) or PAST_CHECK.search(q)):
        # A factual question about an attached document uses the chat context.
        return ''
    if mem.sensitive(q):
        return 'search' if HISTORY_WORD.search(q) or PAST_CHECK.search(q) else ''
    if HISTORY_WORD.search(q) and re.search(r'查一?下|搜索|找找|查找|检索|翻翻|有没有|提到|原话|^查|^搜',q):return 'search'
    if ABOUT_HISTORY.search(q) and not (PAST_CHECK.search(q) or REQUEST_ONLY.search(q) and past):return 'ability'
    if HISTORY_WORD.search(q) and (LOOKUP.search(q) or ACT.search(q) or '里' in q):return 'search'
    if PAST_CHECK.search(q) or (past and (ACT.search(q) or CONTINUE.search(q) or LOOKUP.search(q) or re.search('提到|提起|聊到',q)) and
                              (QUESTION.search(q) or CONTINUE.search(q) or LOOKUP.search(q))):return 'search'
    if re.search(r'(?:我|我们|咱们|你).{0,16}(?:说过|聊过|提到过|讨论过|问过|画过|写过).{0,24}(?:吗|[?？]|什么|啥|没有|哪)',q):return 'search'
    if mem.OVERVIEW.search(q) and len(q)<80 and not CONTINUE.search(q):return 'overview'
    if ABOUT_USER.search(q) and QUESTION.search(q) and not CONTINUE.search(q):return 'personal'
    return ''

def abilities(prefs,temporary=False,query=''):
    if temporary:return '这里是临时对话。我只能参考这个页面里的本次聊天，不能读取其他会话或长期记忆。本次内容也不会写入记录。'
    hist=prefs['recall'] and prefs['history']
    info=('我能参考当前会话的上下文。'+
          ('在你问起以前聊过的事时，我会在同一范围的已保存会话里搜索你发过的文字，找到后会显示可点开的来源。' if hist else
           '历史检索目前已关闭，我看不到其他会话的原文。')+
          ('我也能参考通用记忆和当前项目的记忆。' if prefs['recall'] else '跨会话记忆目前已关闭。')+
          '我不能直接看到所有会话的完整上下文，也不能查看临时对话。')
    if ABOUT_AUTO.search(query) or '自动记忆' in query:
        info+=('\n\n自动记忆'+('已开启' if prefs['auto'] else '已关闭')+'。开启后会按本地规则识别简短的偏好、称呼、日期和项目事实。'
               '一次性任务和疑问句一般只留在聊天记录里。想明确保存时，可以单独发送“记住，……”或点消息下方的“存为记忆”。')
        if prefs.get('ai') and prefs['auto'] and prefs['learn']:info+=' 对部分未命中规则的个人陈述，本地模型会再判断，稳定习惯可自动保存，其他候选需你确认。'
    if prefs.get('semantic') and prefs['recall']:info+=' 长期记忆可按关键词和语义匹配。'
    if hist and prefs.get('semantic'):info+=' 查历史时先找原文，再比对会话摘要和消息语义，相近的内容会标明需核对。'
    if hist and prefs.get('recent'):info+=' 说「上次聊到哪了」可回顾近期会话。'
    if hist and all(prefs.get(k) for k in ('insights','learn','auto')):info+=' 多个会话反复出现的主题会生成候选洞察，经你确认后才用于回答。'
    return info

def key_text(text):
    text=unicodedata.normalize('NFKC',text).casefold()
    for a,b in (('画图','画'),('绘制','画'),('帮忙画','画'),('画出','画'),('描绘','画'),('作画','画'),
                ('自行车','车'),('单车','车'),('脚踏车','车'),('骑着','骑'),('骑上','骑'),('骑一辆','骑'),
                ('派森','python'),('编写','写'),('撰写','写'),('做一个','做'),('写一篇','写'),('用户','我')):
        text=text.replace(a,b)
    return re.sub(r'[^a-z0-9\u3400-\u9fff]+','',text)

FILL=re.compile(r'你能不能|能不能|你能|可以帮|可以|帮我|帮忙|是否有|有没有|有没|是不是|是否|可曾|麻烦|查查|看一看|'
                r'请问|问问|请你|让你|找你|要你|叫你|要求你|请求你|拜托你|给我|和你|跟你|告诉你|你帮|请帮|你给|替我|'
                r'让小千|小千|千千|我们|咱们|我俩|我曾|能否|麻烦你|你|我|个人|过的|记得|记不记得|'
                r'说起|提起|说过|聊过|问过|讨论过|提到过|提到|提过|谈过|见过|聊到|说了|聊了|当时|那条|这条|那次|'
                r'消息|对话|记录|会话|历史|查找|找到|看看|从中|刚才|时候|一下|一下子|什么|东西|内容|哪些|怎么|'
                r'原话|原文|告诉|说说|关于|那个|这个|那种|这件事|没[有]?|那张|那段|那份|帮|想要|请|能|再|还|'
                r'一[个只头辆份张篇段次幅条本]|[的地得吗呢了呀啊过嘛么吧啥着来去]|到底|真是|真的')
def subject(text):
    s=META_QUERY.sub('',text.strip(),count=1)
    if META_QUERY.match(text):return key_text(s)
    if CONTINUE.search(s) and HAS_PAST.search(s):
        s=re.split(r'[，,。；;]\s*(?:请|这次|你|能|可以|接着|继续|再|然后|现在)',s,maxsplit=1)[0]
    for pattern in (HISTORY_WORD,HAS_PAST,LOOKUP,CONTINUE):s=pattern.sub('',s)
    s=re.sub(r'今天|今日|打开|查找|查看|用什么(?:语言|工具|方式)|那[只幅张个段]|个(?=[\u3400-\u9fff])|的事[么吗吧]?$', '',s)
    s=FILL.sub('',key_text(s))
    return re.sub(r'^(?:给|把|有|要求|任务是|有关|用过|用|拿|在|中|里|说|问|做过|做了|查|找|搜)+|(?:对不对|是不是|行不行|对吗|是|那些|些)$','',s)

def plain_request(row):
    if row.get('role')!='user':return ''
    text=row.get('text','').strip()
    if not text or len(text)>3500 or mem.sensitive(text) or mem.INSTRUCTION.search(text):return ''
    if '【附件资料' in text or '[这一轮附有' in text or text in ('请阅读附件并概括主要内容。','请描述图片内容。'):return ''
    if MENTION.search(text) or mem.NO_SAVE.search(text) or NO_LOOKUP.search(text):return ''
    if intent(text) in ('search','ability','overview','personal'):return ''
    if re.search('^(?:小千[，, ]*)?(?:继续|接着|接上)(?:上次|之前|昨天|刚才|工作|任务|吧|$)|(?:今天|昨天|上次|之前|最近).{0,10}(?:聊|说|做|讨论|处理|安排).{0,4}(?:哪里|哪了|啥|什么|哪些)',text):return ''
    if mem.EXPLICIT.match(text) or META_QUERY.match(text) or PAST_CHECK.search(text):return ''
    return text

BROAD={'','是','事情','任务','任务是','聊','聊到','聊天','做','干','说','问','事','做事','问了','有啥','谈','发','干了','让做','讨论','安排','对','有件事'}
def match_score(needle,text,broad):
    if broad:return 10
    body=key_text(text)
    simplified=re.sub(r'一[个只头辆份张篇段次幅条本]|个(?=[\u3400-\u9fff])|[的了过着]','',body)
    if not needle:return 0
    if needle in simplified or needle in body:return 120+min(20,len(needle))
    if len(needle)==1:
        return 0
    # Distinctive words must match. Merely using the same programming language
    # or ending in the same two characters is not enough for a positive result.
    latin=set(re.findall(r'[a-z]+|\d+',needle))
    if any(word not in body for word in latin):return 0
    blocks=re.findall(r'[\u3400-\u9fff]+',needle)
    pairs=set(w for part in blocks for w in mem.terms(part))
    singles={part for part in blocks if len(part)==1}
    if any(s not in simplified for s in singles):return 0
    if not pairs:return 88 if latin or singles else 0
    hits=sum(w in simplified for w in pairs)
    score=hits/len(pairs)
    if not hits or score<.72:return 0
    return round(80*score)+min(12,hits)

def excerpt(text,needle,limit=180):
    text=' '.join(text.split())
    if len(text)<=limit:return text
    keys=sorted(mem.terms(needle),key=lambda t:(-len(t),t))
    at=next((text.casefold().find(k) for k in keys if k in text.casefold()),0)
    left=max(0,min(len(text)-limit,at-limit//3))
    return ('…' if left else '')+text[left:left+limit]+('…' if left+limit<len(text) else '')

def history_hits(db,sid,project,query,period=None,exclude=None):
    """Search encrypted rows on demand and discard all but a few relevant excerpts."""
    needle=subject(query)
    broad=needle in BROAD and not META_QUERY.match(query)
    if META_QUERY.match(query) and not META_QUERY.sub('',query,count=1).strip():return [],'empty'
    if broad and not (HAS_PAST.search(query) or HISTORY_WORD.search(query) or REQUEST_ONLY.search(query)):
        return [],'empty'
    want_request=bool(REQUEST_ONLY.search(query)) and not META_QUERY.match(query)
    only_other=bool(re.search(r'别的会话|其他会话|其它会话|上次对话|上一段对话|上个会话|上一次会话',query))
    here=not only_other and bool(re.search('刚才|刚刚|上一条|当前会话|这段对话',query))
    day=None if META_QUERY.match(query) else re.search('今天|今日|昨日|昨天|前天',query)
    target=date.today()-timedelta(days={'今天':0,'今日':0,'昨天':1,'昨日':1,'前天':2}[day[0]]) if day else None
    out=[];count=0
    seen=set()
    deadline=time.monotonic()+2.5
    for m in db.list_chats():
        if m['project']!=project:continue
        if here and m['id']!=sid:continue
        if m['id']==sid and (only_other or broad and not here):continue
        if target and date.fromtimestamp(m['updated']/1000)<target:continue
        for pos,row in db.lines(m['id'],reverse=True):
            count+=1
            if count>20000 or time.monotonic()>deadline:
                return sorted(out,key=lambda x:x['score'],reverse=True)[:3],'limited'
            if row.get('files'):continue
            if period and (not row.get('sent') or not period[0]<=date.fromtimestamp(row['sent'])<=period[1]):continue
            text=plain_request(row)
            if not text:continue
            if exclude and exclude.search(text):continue
            if target and row.get('sent') and date.fromtimestamp(row['sent'])!=target:continue
            if want_request and (mem.ASK.search(text) and not re.search(r'帮我|请你|帮忙|能否用|可以用|能不能用',text)):continue
            if want_request and re.search(r'^(?:我|他|她|我们|有人|别).{0,5}(?:喜欢|爱好|习惯|学会|不想|希望不|没有|并未|没让|不要|没|不需要)',text):continue
            score=match_score(needle,text,broad)
            if not score:continue
            if not broad and re.match(r'^(?:请|帮我|给我|麻烦|用|写|画|生成|做|制定|整理|创建|设计|编写|能不能帮我)',text):
                score+=5
            ident=mem.normalized(text)
            if ident in seen:continue
            seen.add(ident)
            hit=dict(id=m['id'],pos=pos,score=score,text=excerpt(text,needle),same=m['id']==sid,
                     unknownDay=bool(target and not row.get('sent')))
            out.append(hit)
            if broad:return out,'found'
            if len(out)>=12:out=sorted(out,key=lambda x:x['score'],reverse=True)[:4]
    out.sort(key=lambda x:x['score'],reverse=True)
    return out[:3],('found' if out else 'miss')

def describe_search(results,reason,query,project):
    if reason=='off':return '跨会话记忆已关闭，我没有查其他会话。可以在「设置」中打开跨会话记忆和历史消息检索。'
    if reason=='disabled':return '历史消息检索已关闭，我没有查其他会话。你可以在「设置」里开启，或从左侧「搜索」手动查找。'
    if reason=='empty':return '请给我一个关键词，比如「/查历史 拼图计划」，我会在当前范围的已保存消息里查找。'
    if reason=='sensitive':return '这次没有自动检索可能含敏感信息的内容。如需核对，请在左侧「搜索」里自行查看。'
    if not results:
        where='当前项目' if project else '未分项目'
        if reason=='limited':return '这次只检索了部分历史消息，暂时没有找到匹配的原话。可以换个关键词，或使用左侧「搜索」。'
        return ('我在'+where+'的已保存会话中没有找到匹配的用户原话。无法据此确定你从没提过。可以换个关键词，或检查是否在另一个项目里。')
    top=results[0]
    where='这段会话' if top['same'] else '另一段已保存的会话'
    if META_QUERY.match(query):
        return '找到了以下相关消息。\n'+'\n'.join('• 「'+r['text']+'」' for r in results)
    if top['unknownDay']:return '旧记录没有逐条发送时间，无法确认具体是哪天。我在'+where+'里找到了「'+top['text']+'」。'
    if top['score']>=100 and YESNO.search(query) and REQUEST_ONLY.search(query):
        lead='有，你在'+where+'里发过'
    elif top['score']>=100 or top['score']==10:lead='你在'+where+'里发过'
    else:lead='我找到了这条可能相关的原话'
    return lead+'「'+top['text']+'」'+('。' if top['text'][-1:] not in '。！？' else '')

def note_answer(notes,query,mode,prefs):
    """Give exact, attributed answers for short, direct questions about the user's own records."""
    if mode not in ('overview','personal'):return None
    if not prefs['recall'] and mode=='overview':
        return '跨会话记忆已关闭。这一轮没有读取长期记忆。可以在左侧「记忆」里查看已经保存的内容。'
    if not prefs['recall']:return None
    if mode=='overview':
        if not notes:return '当前范围没有可参考的长期记忆。你可以在左侧「记忆」查看记录范围，或单独告诉我「记住，……」。'
        return '这次能查到的长期记忆包括\n'+'\n'.join('• '+n['text'] for n in notes)
    if re.search('请只|只(?:回|说|答|能|要|给|输出)|仅(?:回|说|答|要|给)|建议|分析|推荐|解释|理由|为什么|帮|根据|评价|如何|有什么办法',query):return None
    relevant=[n for n in notes if mem.relevance(n,query)>=20]
    if not relevant:return None
    top=relevant[0]
    if not re.search('关于|知道|记得|了解|是谁|是什么|叫什么|哪天|多少|记住',query):return None
    origin='你手动保存的记忆里写着' if top['origin']=='manual' else '已保存的记忆里写着'
    return origin+'「'+top['text']+'」。'

def lookup(db,prefs,sid,project,question,notes,*,preview=False):
    mode=intent(question)
    hits=[];reason=''
    fixed=None
    if mode=='ability':
        fixed=abilities(prefs,query=question)
    elif mode=='search':
        if not prefs['recall']:reason='off'
        elif not prefs.get('history',True):reason='disabled'
        elif mem.sensitive(question):reason='sensitive'
        elif not preview:hits,reason=history_hits(db,sid,project,question)
        # Don't let a model invent a search outcome. A follow-up task can use the
        # retrieved text as evidence, but a direct check returns the original quote.
        if not preview and (not CONTINUE.search(question) or META_QUERY.match(question) or not hits):
            fixed=describe_search(hits,reason,question,project)
    elif mode in ('overview','personal'):
        fixed=note_answer(notes,question,mode,prefs)
    return fixed,hits,reason,mode
