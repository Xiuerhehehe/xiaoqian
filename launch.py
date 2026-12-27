"""XiaoQian's local, single-instance lifecycle manager. Start/Stop/Restart only."""
import contextlib, json, os, secrets, subprocess, sys, time, traceback
import urllib.request
from pathlib import Path
import xq_win as win
from engine import ROOT, PORT, URL, opener, server, V07

WEB_PORT=19940
WEB=f'http://127.0.0.1:{WEB_PORT}'
STATE=Path.home()/'AppData'/'LocalLow'/'XiaoQian-Community'/'19940'
STATE.mkdir(parents=True,exist_ok=True)
INFO=STATE/'instance.json'
RUNLOG=STATE/'service.log'
PY=Path(sys.executable)
ROOTS={ROOT}
def event(msg):
    print(time.strftime('%H:%M:%S'),msg,flush=True)
def save(data):
    temp=INFO.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False),'utf8')
    for i in range(12):
        try:os.replace(temp,INFO);return
        except PermissionError:
            if i==11:raise
            time.sleep(.05)
def read():
    try:return json.loads(INFO.read_text('utf8'))
    except (OSError,ValueError):return {}
def active(st):
    try:
        return (Path(st['root']) in ROOTS and st['state'] not in ('closed','failed')
                and win.alive(st['pid'],st['born']) and win.info(st['pid'])[0]==PY)
    except (KeyError,OSError,TypeError):return False
def get(url,timeout=2):
    with opener.open(url,timeout=timeout) as res:return json.load(res)
def web_ok():
    try:
        data=get(WEB+'/xq-status')
        return data.get('app')=='xiaoqian-4b' and data['pid']==win.listener(WEB_PORT)
    except Exception:return False

def identify():
    """Refuse services from DSH, the original models or other owners."""
    pid=win.listener(PORT)
    if pid is None:return None
    path,born=win.info(pid)
    src=path.parent.parent
    if src not in ROOTS or path!=src/'runtime'/'llama-server.exe':
        raise RuntimeError('19941 已由别的程序使用，未操作该进程。')
    try:
        health=get(URL+'/health',4)
        models=get(URL+'/v1/models',4)['data']
        adapters=get(URL+'/lora-adapters',4)
        if (health.get('status')!='ok' or len(models)!=1 or models[0]['id']!='xiaoqian-4b'
            or [Path(a['path']) for a in adapters] not in ([src/'chat-lora.gguf'],[src/'chat-lora.gguf',V07])
            or [a['id'] for a in adapters]!=list(range(len(adapters)))
            or win.listener(PORT)!=pid or not win.alive(pid,born)):raise ValueError()
    except Exception as exc:
        raise RuntimeError('端口 19941 的模型尚未就绪或身份不匹配，未关闭任何进程。') from exc
    return pid,(path,born),src

def close_verified(ident):
    pid,expected,src=ident
    if not win.alive(pid,expected[1]):return
    with win.handle(pid,True) as h:
        if win.identity(h)!=expected or identify()!=ident:
            raise RuntimeError('端口或模型已变化，已取消关闭。')
        win.trusted_stop(h,expected,pid,PORT)

def check_memory():
    smi=Path(os.environ['SystemRoot'])/'System32'/'nvidia-smi.exe'
    for attempt in range(10):
        try:
            free=int(subprocess.check_output([str(smi),'--query-gpu=memory.free','--format=csv,noheader,nounits'],
                     timeout=6,creationflags=subprocess.CREATE_NO_WINDOW).splitlines()[0])
        except (OSError,ValueError,IndexError,subprocess.SubprocessError):
            event('显存读取失败，将由本地推理引擎检查。')
            return
        if free>=3250:return
        time.sleep(.4)
    raise RuntimeError(f'独显剩余 {free} MiB，小千未运行。请先释放显存再试（建议至少 3250 MiB）。不会关闭其他程序。')

@contextlib.contextmanager
def backend(cancel):
    found=identify()
    if found:
        event(f'复用同一模型，进程 {found[0]}，位置 {found[2]}')
        try:yield found
        finally:
            if win.alive(found[0],found[1][1]):close_verified(found)
    else:
        check_memory()
        if cancel():raise InterruptedError()
        with server('run',True,True,logdir=STATE,cancel=cancel) as proc:
            found=identify()
            if not found or found[0]!=proc.pid:raise RuntimeError('模型进程校验失败。')
            yield found

def monitor():
    job=win.own_job()
    ident=secrets.token_hex(16)
    marker=STATE/('stop-'+ident)
    st=dict(pid=os.getpid(),born=win.info(os.getpid())[1],root=str(ROOT),id=ident,state='loading')
    def status(value,**fields):
        st.update(state=value,**fields)
        save(st)
    def ending():return marker.exists()
    env=dict(os.environ,XQ_PAGE_KEY=os.environ.get('XQ_UPGRADE_PAGE_KEY') or secrets.token_urlsafe(32))
    status('loading')
    try:
        if win.listener(WEB_PORT):raise RuntimeError('19940 已被占用，未改动现有进程。')
        with backend(ending) as model:
            st.update(model_pid=model[0],model_root=str(model[2]))
            crashes=[]
            while not ending():
                if not win.alive(model[0],model[1][1]) or win.listener(PORT)!=model[0]:
                    raise RuntimeError('小千模型已退出或端口改变。请重新启动。')
                if win.listener(WEB_PORT):raise RuntimeError('网页端口已由其他进程使用。')
                status('web')
                with (STATE/'web.log').open('ab') as log:
                    child=subprocess.Popen([str(PY),'-B','-X','utf8',str(ROOT/'app.py'),'--web-only'],
                        creationflags=subprocess.CREATE_NO_WINDOW,stdin=subprocess.DEVNULL,stdout=log,stderr=log,env=env)
                    try:
                        deadline=time.monotonic()+20
                        while child.poll() is None and not ending():
                            if win.listener(WEB_PORT)==child.pid and web_ok():break
                            if time.monotonic()>deadline:raise RuntimeError('网页启动超时。')
                            time.sleep(.2)
                        if child.poll() is None and not ending():
                            status('ready',web_pid=child.pid)
                            event(f'小千已就绪，网页进程 {child.pid}')
                            last=0; misses=0
                            while not ending() and child.poll() is None:
                                if time.monotonic()-last>5:
                                    last=time.monotonic()
                                    if not win.alive(model[0],model[1][1]) or win.listener(PORT)!=model[0]:
                                        raise RuntimeError('小千模型已退出，停止网页服务。')
                                    misses=0 if web_ok() else misses+1
                                    if misses>=3:break
                                time.sleep(.35)
                    finally:
                        if child.poll() is None:
                            child.terminate()
                            child.wait(10)
                if not ending():
                    crashes=[v for v in crashes if time.time()-v<60]+[time.time()]
                    if len(crashes)>3:raise RuntimeError('网页多次异常退出，请检查 web.log。')
                    event('网页中断，重新启动网页，复用已有模型。')
                    time.sleep(.5)
        status('closed')
    except InterruptedError:status('closed')
    except Exception as e:
        traceback.print_exc()
        status('failed',error=str(e)[-700:])
        return 1
    finally:
        if marker.exists():marker.unlink(missing_ok=True)
    return 0

def start():
    st=read()
    if not active(st):
        if win.listener(WEB_PORT):raise RuntimeError('端口 19940 已被占用，未操作未知服务。')
        model=identify()
        print('已识别小千后台，正在恢复网页。' if model else '正在加载小千 4B，初次启动请稍候。',flush=True)
        with RUNLOG.open('ab') as log:
            proc=subprocess.Popen([str(PY),'-B','-X','utf8',str(ROOT/'launch.py'),'_monitor'],
                  stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        pid=proc.pid
    else:
        print('小千已启动，正在检查网页。',flush=True)
        pid=st['pid'];proc=None
    for i in range(820):
        st=read()
        if st.get('pid')==pid:
            if st['state']=='ready' and active(st) and st.get('web_pid')==win.listener(WEB_PORT) and web_ok():
                print('网页已就绪：',WEB,'  模型来自',st.get('model_root'),flush=True)
                return
            if st.get('state')=='failed':raise RuntimeError(st.get('error','启动失败。'))
        if proc and proc.poll()!=None:raise RuntimeError('后台启动失败，请查看 '+str(RUNLOG))
        if proc is None and not active(st):raise RuntimeError('小千已停止，请重新启动。')
        if i and i%50==0:print('仍在加载…',flush=True)
        time.sleep(.25)
    raise RuntimeError('模型尚未就绪，请稍后重试。')

def stop():
    st=read()
    if active(st):
        if st['state']=='ready':
            try:busy=get(WEB+'/xq-status').get('busy')
            except Exception:busy=False
            if busy:print('正在结束当前回答并释放模型。')
        key=st['id']
        if len(key)!=32 or not all(v in '0123456789abcdef' for v in key):raise RuntimeError('状态标记错误。')
        (STATE/('stop-'+key)).touch()
        for _ in range(160):
            if not win.alive(st['pid'],st['born']):break
            time.sleep(.25)
        else:raise RuntimeError('等待小千关闭超时，未强制结束其他进程。')
    if win.listener(WEB_PORT):raise RuntimeError('19940 还有未受管理的进程，未对其执行操作。')
    found=identify()
    if found:close_verified(found)
    print('小千已关闭。',flush=True)

def main():
    action=sys.argv[1] if len(sys.argv)>1 else 'start'
    if action=='_monitor':return monitor()
    if action not in ('start','stop','restart','status'):return 2
    try:
        if action=='status':
            st=read()
            print(json.dumps(dict(active=active(st),web=web_ok(),model=identify() is not None,
                web_pid=win.listener(WEB_PORT),model_pid=win.listener(PORT),state=st.get('state')),ensure_ascii=False))
            return 0
        with win.control_lock():
            if action in ('stop','restart'):stop()
            if action in ('start','restart'):start()
        return 0
    except Exception as e:
        print('小千：',str(e),'\n日志目录：',STATE,flush=True)
        return 1
if __name__=='__main__':raise SystemExit(main())
