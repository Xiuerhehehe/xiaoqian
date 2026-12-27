"""XiaoQian local chat UI. The private library is only exposed to this page."""
from engine import *
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
import secrets, sys, threading, traceback
import xq_chat as core
import xq_files as docs
import sqlite3
import xq_store as storage
import xq_session as session

ASSETS = P(__file__).resolve().parent
FRONT='http://127.0.0.1:19940'
nonce=os.environ.get('XQ_PAGE_KEY') or secrets.token_urlsafe(32)
gate=threading.Lock()
imports=threading.BoundedSemaphore(2)
MAX_JSON=19*1024*1024

def legacy(data):
    records=data['messages']
    if not records or records[-1].get('role')!='user':raise core.InputError('请重新发送消息。')
    if records[0]['role']=='assistant':records=records[1:]
    out={}
    def grab(ev,**kv):
        if ev=='done':out.update(kv)
    core.run(dict(history=records[:-1],text=records[-1]['content'],plain=data.get('plain'),variant=data.get('variant','classic'),
                  images=[data['image']] if data.get('image') else []),grab)
    return dict(reply=out['reply'],cut=out['cut'])

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        # Do not persist file names, client payloads, or the supervisor's health checks.
        pass
    def headers_for(self,code,mime,size=None):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if size is not None:self.send_header('Content-Length',str(size))
        self.end_headers()
    def send(self,code,obj,mime='application/json; charset=utf-8'):
        body=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.headers_for(code,mime,len(body));self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')!=FRONT[7:]:return self.send_error(403)
        route=self.path.partition('?')[0]
        if route=='/xq-status':
            return self.send(200,dict(app='xiaoqian-4b',version='0.7',pid=os.getpid(),busy=gate.locked()))
        if route=='/':
            page=(ASSETS/'index.html').read_bytes().replace(b'__NONCE__',nonce.encode())
            options='<option value="classic">经典 v0.6</option><option value="off">关闭适配器</option>'
            if has_v07():
                mark=' selected' if V07_DEFAULT else ''
                options=f'<option value="v07"{mark}>聊天增强 v0.7</option>'+options.replace('value="classic"', 'value="classic"' if mark else 'value="classic" selected')
            return self.send(200,page.replace(b'__MODES__',options.encode()),'text/html; charset=utf-8')
        if route in ('/ui.js','/ui.css','/library.js','/library.css'):
            return self.send(200,(ASSETS/route[1:]).read_bytes(),'text/javascript; charset=utf-8' if route.endswith('.js') else 'text/css; charset=utf-8')
        if route in ('/avatar.png','/hero.png'):
            return self.send(200,(ROOT/route[1:]).read_bytes(),'image/png')
        self.send_error(404)
    def do_POST(self):
        if self.headers.get('Host')!=FRONT[7:] or self.headers.get('Origin')!=FRONT or self.headers.get('X-Local')!=nonce:
            return self.send(403,{'error':'此页面对应的服务已重启，请另开新标签页。'})
        route=self.path
        if route not in ('/chat','/file','/estimate','/stream','/library'):return self.send_error(404)
        streaming=False
        def emit(kind,**payload):
            line=json.dumps(dict(event=kind,**payload),ensure_ascii=False,separators=(',',':'))+'\n'
            self.wfile.write(line.encode('utf-8'));self.wfile.flush()
        def failure(code,text):
            if streaming:emit('error',message=text)
            else:self.send(code,dict(error=text))
        try:
            size=int(self.headers.get('Content-Length','0'))
            if size<=0 or size>(docs.MAX_UPLOAD if route=='/file' else MAX_JSON):
                return failure(413,'附件为空或过大，单个文件最多 16 MiB，请分批发送。')
            self.connection.settimeout(90)
            if route=='/file':
                if not imports.acquire(False):return failure(429,'正在读取其他附件，请稍后再试。')
                try:
                    name=unquote(self.headers.get('X-Name',''))
                    return self.send(200,docs.extract(name,self.rfile.read(size)))
                finally:imports.release()
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict):raise core.InputError('无效的消息。')
            if route=='/estimate':return self.send(200,session.preview(data))
            if route=='/library' and data.get('op') in ('open','boot','list','search','export','layers','versions'):
                result=storage.vault().request(data)
                return self.send(200,dict(result,busy=gate.locked()))
            if not gate.acquire(False):return failure(409,'小千正在回答另一条消息，请稍后再试。')
            try:
                if route=='/library':
                    result=storage.vault().request(data)
                    session.smart.clear()
                    return self.send(200,result)
                if route=='/chat':return self.send(200,legacy(data))
                self.headers_for(200,'application/x-ndjson; charset=utf-8')
                streaming=True
                session.run(data,emit)
            finally:gate.release()
        except (ConnectionResetError,BrokenPipeError,ConnectionAbortedError):return
        except (core.InputError,docs.ImportFailure,storage.LibraryError) as e:failure(400,str(e))
        except (sqlite3.Error,PermissionError):failure(503,'无法访问本地记录。请检查磁盘空间和当前账户的数据目录权限。')
        except (KeyError,TypeError,ValueError):failure(400,'消息或附件格式有误，请重新选择文件。')
        except Exception as e:
            print('Request failed:',type(e).__name__,flush=True)
            failure(503,'本地模型暂时无法完成请求。请缩短输入，或稍后重试。')

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    def server_bind(self):
        self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

def serve_web(port=19940):
    global FRONT
    FRONT=f'http://127.0.0.1:{port}'
    with LocalServer(('127.0.0.1',port),Handler) as server:
        threading.Thread(target=storage.arc.maintain,args=(lambda:storage._instance,gate),daemon=True,name='LocalArchive').start()
        server.serve_forever()

if __name__=='__main__':
    if sys.argv[1:]==['--web-only']:
        serve_web()
    else:
        from launch import main
        raise SystemExit(main())
