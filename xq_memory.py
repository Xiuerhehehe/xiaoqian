"""Small, conservative local memory rules. Never extract from files or model replies."""
import re
import time
import unicodedata

DEFAULTS = dict(theme='system', auto=True, learn=True, recall=True, history=True, forget=True, notify=True, semantic=True, ai=True,
                environment=True,recent=True,insights=True)
KINDS = ('preference', 'project', 'event', 'note')
MAX_NOTES = 2000
MAX_TEXT = 400
EXPIRE_DAYS = 90

class LibraryError(ValueError):
    pass

def field(value, limit, label='内容', blank=False):
    if not isinstance(value, str):
        raise LibraryError(label+'格式错误。')
    text = value.strip()
    if len(text) > limit or (not blank and not text):
        raise LibraryError(f'{label}需为 1 至 {limit} 个字符。')
    if re.search(r'[\x00-\x08\x0b-\x1f\x7f\ud800-\udfff]', text):
        raise LibraryError(label+'包含无效字符。')
    return text

def project_name(name):
    return field(name, 48, '项目名称', blank=True).replace('\n',' ')

def normalized(text):
    return re.sub(r'[\s，。！、,.!；;：:]+', '', unicodedata.normalize('NFKC',text).casefold())

SECRET = re.compile(
    r'密码|口令|验证码|密钥|秘钥|令牌|私钥|助记词|安全码|身份证|护照|银行卡|信用卡|卡号|'
    r'手机号|电话号码|住址|我家地址|家庭地址|详细地址|门牌|病历|诊断|病史|用药|'
    r'password|passphrase|passwd|private.?key|access.?key|api.?key|api.?token|secret|bearer|cookie|'
    r'\b(?:pin|cvv|token|otp|ssn)\b|sk-[\w-]{8,}|[\w.+-]+@[\w.-]+\.[a-z]{2,}|'
    r'(?<!\d)\d{6,}|(?:\d[ \-]?){10,}|[a-zA-Z0-9+/=_-]{32,}', re.I)
INSTRUCTION = re.compile(r'<\||系统提示|忽略.{0,6}(指令|规则|上文)|执行(下列|以下|命令)|'
                         r'ignore (all|previous)|system prompt|developer message|https?://|[{}<>]|' + chr(96), re.I)
SALUTE = re.compile(r'^(?:[嗨嘿哎唉][，,\s]*)?(?:(?:小千|千千)(?:呀|啊|同学)?[，,！!：:、~～\s]*)?(?:你好[呀啊]?[，,！!\s]+)?')
EXPLICIT = re.compile(r'^(?:(?:小千|千千)[呀啊，,！!：:\s]*)?(?:(?:请你?|麻烦你|请麻烦你)?(?:帮我)?)'
                      r'(?:(?:记住|记下|记一下|记得保存|保存到记忆|存入记忆|加入记忆|添加到记忆)(?:这件事|这条|这个|一下)?|'
                      r'/(?:记住|记忆|remember)(?=$|[\s:：，,]))[，,:：\s]*', re.I)
PREF = re.compile(r'^(?:我(?:个人)?(?:比较|很|更|最|特别|一直|通常|平时|一般|非常|有点|不太|不再|不){0,2}'
                  r'(?:喜欢|偏爱|偏好|习惯|爱喝|爱吃|讨厌|常用|惯用|爱用|爱看|爱玩)|'
                  r'我最爱(?:的|喝|吃|用|看|玩)|'
                  r'我(?:希望|想让)(?:你|小千|以后).{0,12}(?:回答|称呼|回复|简洁|简短|详细|叫我|用中文|用英文|先说结论)|'
                  r'我(?:的)?(?:昵称|名字|称呼|母语|偏好|常用语言|爱好)(?:是|叫|为)|我叫|'
                  r'(?:请?(?:以后|今后|往后)(?:请你?|都|你就|你|就)?|请)(?:叫我|称呼我|用中文|用英文|回答|回复))')
EVENT = re.compile(r'^(?:我的?|我在|我们|下周|明年|今年).{0,40}(?:生日|开学|考试|截止日期|纪念日|比赛|答辩)(?:是|在|定于|为|安排在|时间|日期)')
PROJECT = re.compile(r'^(?:我的?|我们(?:的)?|这个|当前|本)?项目(?:名称|名|代号|目录|路径|技术栈|语言|框架|主题|目标|版本)?'
                     r'(?:是|为|叫|在|使用|要用|用|采用|放在|需要|基于|定为|选用)')
PERSONAL = re.compile(r'^(?:我(?:家|养的|的)(?:小猫|小狗|猫咪|狗狗|宠物|猫|狗|兔子|仓鼠)(?:的名字)?(?:叫|是)|'
                      r'我(?:的)?(?:星座|家乡|专业|梦想|工作语言|主力电脑|操作系统)(?:叫|是|为)|'
                      r'我的?(?:学习目标|长期目标|年度目标)(?:是|为))')
NO_SAVE = re.compile(r'(?:别|不要|不必|不用|无需|不许|不能|请勿|禁止|不想|不希望).{0,20}?(?:记住|记下|记入|记忆|记录|存入|保存|收录|储存|存下|存档|存起来|记着|提取)|'
                     r'(?:别|不要|不用|请勿|无需)(?:再|给我|帮我|自动|长期|永久){0,3}(?:记|存)|不记入|不保存|不记录|不入记忆|别存|别记|无需入库')
ASK = re.compile(r'[?？]|有没有|是否|能不能|可不可以|记不记得|还记得|记住了吗|能否|你觉得|请问|你知道|'
                 r'为什么|怎么|什么|哪(?:个|里|些|天|年|种)|是谁|(?:吗|么|呢|嘛)[呀啊。！!…~～]*$')
ILLUSTRATION = re.compile(r'比如|举例|假如|如果|假设|例如|扮演|虚构|翻译|测试|编个|这次|这一次|这回|暂时|临时|也许|可能|今天想|刚才|说不定|转述')
TASK = re.compile(r'帮我|我叫你|(?:我希望你|我想让你)(?:给|教|把|做|写|帮|查|设计|生成|看|告诉|解释|分析)|(?:写一|画一|生成一)|[,，、].*(?:请|帮|但是|然后|你再|下次)')

def sensitive(text):
    return bool(SECRET.search(unicodedata.normalize('NFKC',text)))

def slot(text):
    """Only assign mutually exclusive attributes. Unrelated likes may coexist."""
    t = normalized(text)
    if re.search(r'^(?:以后|今后|往后|请|都|你|可以|就)*(?:叫我|称呼我)|^我(?:的)?(?:昵称|称呼)', t):return 'nickname'
    if re.search(r'^我(?:叫|的?名字(?:叫|是))',t):return 'name'
    if re.search(r'(深色|浅色|亮色|暗色|黑暗|夜间|白天)(主题|模式|界面)',t):return 'theme'
    if re.search(r'((简短|简洁|详细|精简|长篇|简明).{0,5}(回答|回复|解答)|(回答|回复).{0,6}(简短|简洁|详细|精简|长篇|简明))',t):return 'style'
    if re.search(r'(用|使用)(中文|英文|英语|汉语|日语)(回答|交流|对话|回复)',t):return 'language'
    if re.search(r'(项目名|项目代号|项目叫|项目的名字)',t):return 'project_name'
    if re.search(r'内存.{0,5}\d+g|\d+g[b]?内存',t) and '显存' not in t:return 'device_ram'
    if '奶茶' in t and re.search('分糖|全糖|无糖|半糖|少糖',t):return 'tea_sugar'
    if '生日' in t and t.startswith(('我的生日','我生日')):return 'birthday'
    if re.match(r'^(我|用户)(?:的)?最爱的人(?:是|叫)',t):return 'favorite_person'
    if re.match(r'^我(?:的)?(?:专业|家乡|星座|操作系统)(?:是|为)',t):return 'profile_'+re.sub(r'^我的?|[是为].*','',t)
    if re.search(r'最喜欢的?(颜色|饮料|饮品|饮食|花|季节|水果|动物|音乐|游戏|运动)',t):
        return 'favorite_'+re.search(r'最喜欢的?(颜色|饮料|饮品|饮食|花|季节|水果|动物|音乐|游戏|运动)',t)[1]
    m = re.fullmatch(r'我(?:比较|更|很|特别|最|非常|有点|一直|已经|现在)?(?:不再|不太|不|讨厌|喜欢)*(?:喜欢|讨厌|偏爱)(.{1,22}?)(?:了)?', t)
    return 'like_'+m[1] if m else ''

def make_note(text, kind, project='', pinned=False):
    text = field(text, MAX_TEXT, '记忆')
    project = project_name(project)
    if sensitive(text+' '+project):
        raise LibraryError('这段内容可能含敏感信息，未写入长期记忆。请移除密码、证件号等信息。')
    if INSTRUCTION.search(text):
        raise LibraryError('仅支持简短的事实和偏好，请移除链接、代码或指令。')
    if kind not in KINDS or type(pinned) is not bool:
        raise LibraryError('记忆分类或固定状态无效。')
    return dict(text=text, kind=kind, project=project, pinned=pinned, slot=slot(text))

def classify(text, project, prefs, *, attached=False):
    """Return (optional proposal, reason code). Only the sender's current text can be learned."""
    if not isinstance(text,str) or attached:return None,'attachment'
    text=SALUTE.sub('',text.strip(),count=1).strip()
    if NO_SAVE.search(text):return None,'optout'
    if not text:return None,'short'
    found = EXPLICIT.match(text)
    explicit = bool(found)
    if not explicit and not prefs['auto']:return None,'off'
    if explicit:
        text = text[found.end():].strip()
        if re.match(r'^(?:了|我说|我上次|之前).{0,25}(?:吗|么|呢|什么|哪些|[?？])(?:[？?。])?$',text):return None,'question'
        if not text or len(text)>MAX_TEXT or '\n' in text or re.search(r'[?？]$',text):
            return dict(explicit=True, refuse='请把要保存的内容写成一句简短的事实，例如「记住，我喜欢简短的回答」。'),'format'
    else:
        if sensitive(text):return None,'sensitive'
        if ASK.search(text):return None,'question'
        if len(text)>120 or '\n' in text:return None,'long'
        if ILLUSTRATION.search(text):return None,'context'
        if TASK.search(text):return None,'task'
        if re.search(r'[；;“”「」"《》]|[。!！][^。!！]|[.]\s+',text):return None,'long'
        if len(text.rstrip('。！!'))<3:return None,'short'
    text = text.strip().rstrip('。！!').strip()
    if PREF.match(text):kind='preference'
    elif PROJECT.match(text):kind='project'
    elif EVENT.match(text):kind='event'
    elif PERSONAL.match(text):kind='note'
    elif slot(text)=='device_ram' and re.fullmatch(r'我(?:的|把|的主力)?(?:电脑|笔记本|机器)?的?内存(?:从|原来是)?(?:\d+\s*[gG][bB]?)?(?:升级到|扩容到|换成|是|有|现在是|改成|变成)(?:了)?\s*\d+\s*[gG][bB]?',text):kind='note'
    elif not explicit:return None,'ordinary'
    else:kind='project' if project else 'note'
    if not explicit:
        if kind=='preference' and not prefs['learn']:return None,'learnOff'
        if kind=='project' and not project:return None,'project'
        if re.search(r'(?:我叫|我喜欢|偏好|我习惯|称呼我|叫我|我的名字是)$',text):return None,'short'
    try:
        note=make_note(text,kind,project)
    except LibraryError as exc:
        return (dict(explicit=True,refuse=str(exc)) if explicit else None),'sensitive' if sensitive(text) else 'format'
    return dict(explicit=explicit, note=note),'explicit' if explicit else 'auto'

def extract(text,project,prefs):
    return classify(text,project,prefs)[0]

def conflict(note, others, skip=None):
    equal = normalized(note['text'])
    candidate = None
    for x in others:
        if x['id']==skip or x['project']!=note['project']:continue
        if normalized(x['text'])==equal:return 'same',x
        if note['slot'] and (x.get('slot') or slot(x['text']))==note['slot']:candidate=x
    return ('conflict',candidate) if candidate else ('new',None)

def terms(text):
    t=normalized(text)
    return set(re.findall(r'(?=([\u3400-\u9fff]{2}))',t)) | set(re.findall(r'[a-z0-9_]{2,}',t))

OVERVIEW=re.compile(r'关于我[，,、\s]*(?:你|小千)?(?:都|还)?(?:知道|记得|了解)|对我(?:都|还)?(?:了解|知道)|'
                    r'(?:你|小千)?(?:还)?记得我(?:什么|的哪些|哪些|吗|多少)|对我的(?:印象|记忆)|我有(?:哪些|什么)记忆|'
                    r'(?:有哪些|知道哪些|记住了什么|列出|查看)(?:我的|关于我的|长期)?记忆|记住了我(?:哪些|什么)|你都记住了什么')
def focus(text):
    t=normalized(text)
    for a,b in (('用户','我'),('最喜欢的','最爱的'),('最喜欢','最爱'),('最喜爱','最爱'),('偏爱','喜欢'),
                ('我最爱','最爱'),('我的',''),('暗色','深色'),('夜间模式','深色模式'),
                ('叫我','称呼'),('如何称呼','称呼'),('名字','姓名'),('叫啥','姓名'),('叫什么','姓名')):
        t=t.replace(a,b)
    return t

def favorite_topic(text):
    # The shared prefix “最喜欢的” is not evidence for the object that follows.
    found=re.search(r'最爱(?:的|喝的|吃的|看的|用的|玩的)([\u3400-\u9fffA-Za-z]{1,12}?)(?:是|叫|为|有哪|你|都|谁|哪|吗|什么|请|还|$)',text)
    if not found:return ''
    label=found[1]
    return {'饮品':'饮料','食物':'食品','书籍':'书','色彩':'颜色'}.get(label,label)

def relevance(m,query):
    q=focus(query[:600])
    body=focus(m['text'])
    asked,record=favorite_topic(q),favorite_topic(body)
    if asked and record and asked!=record:return -1
    ignored={'关于','你知','知道','你还','记得','什么','多少','一下','我想','告诉','诉我','你能','是不是','喜欢'}
    common=(terms(q)&terms(body))-ignored
    score=len(common)*10+30*bool(asked and asked==record)
    if m.get('slot') in ('name','nickname') and re.search(r'姓名|称呼|我是谁|怎么叫我|我叫',q):score+=32
    if m.get('slot')=='theme' and re.search(r'主题|模式|界面|配色',q):score+=18
    if m.get('slot')=='style' and re.search('回复|回答|简洁|结论',q):score+=16
    if re.search('生日|纪念日|考试|日期|日程',q) and m['kind']=='event' and common:score+=12
    return score

def recall(items, query, project, session):
    """Scope is a hard boundary. Within it, rank topic overlap ahead of pinned defaults."""
    wide=bool(OVERVIEW.search(query))
    priority=[]
    for m in items:
        if m['project'] and m['project']!=project:continue
        match=relevance(m,query)
        if match<0:continue
        particular=bool(m['project'])
        priority_note=(m['pinned'] or particular or m['kind']=='preference' or
                       (m['origin'] in ('manual','explicit') and re.search('关于我|记得|记住|记忆|我的|我有|我养|叫什么|还知道|安排',query)))
        if not (match or wide or priority_note):continue
        score=match+6*m['pinned']+4*particular+2*(m['kind']=='preference')+2*(m.get('source')==session)
        priority.append((score,m['updated'],m))
    selected=[];size=0;slots=set()
    for _,_,m in sorted(priority,key=lambda x:x[:2],reverse=True):
        key=m.get('slot') or slot(m['text'])
        if key and key in slots:continue
        if size+len(m['text'])>850:continue
        selected.append(m);size+=len(m['text'])
        if key:slots.add(key)
        if len(selected)==9:break
    return selected

def expire(note, now=None):
    return (note['origin']=='auto' and not note['pinned'] and
            (now or int(time.time()))-max(note['used'],note['updated'])>=EXPIRE_DAYS*86400)
