import os,json,time,subprocess,pathlib,urllib.request,urllib.error,contextlib,socket
P=pathlib.Path
ROOT=P(__file__).resolve().parent
os.chdir(ROOT)
R=ROOT/'runtime'
BASE=ROOT/'chat.gguf'
VE=next(R.glob('*VE-BF16.gguf'))
PORT=19941
URL=f'http://127.0.0.1:{PORT}'
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def model_folder():return ROOT
def api(path,**kwargs):
 data=json.dumps(kwargs,ensure_ascii=False).encode() if kwargs else None
 try:
  with opener.open(urllib.request.Request(URL+'/'+path,data,{'Content-Type':'application/json'}),timeout=600) as r:return json.load(r)
 except urllib.error.HTTPError as e:raise RuntimeError(e.code,e.read(600)) from e

# v0.7 is optional. Keep the C: application compatible with the existing F: model store.
import hashlib
from functools import lru_cache
V07=ROOT/'xiaoqian-v07.gguf'
V07_SHA='32a435d96f9ab88b24c071f5cbbfee07fcb505029b73a85ead2d008d9d0a0d56'
V07_DEFAULT=False
def installed_adapters(disk):
 paths=[disk/'chat-lora.gguf']
 try:
  if V07.is_file() and not V07.is_symlink() and V07.stat().st_size==1836032 and hashlib.sha256(V07.read_bytes()).hexdigest()==V07_SHA:
   paths.append(V07)
 except OSError:pass
 return paths
@lru_cache(maxsize=1)
def has_v07():
 # Detect a running 0.6-only service as well as a newly started dual adapter service.
 data=api('lora-adapters')
 return len(data)==2 and data[0].get('id')==0 and data[1].get('id')==1 and P(data[1]['path'])==V07
def adapter_scales(plain=False,variant='classic'):
 enabled=has_v07()
 use_new=not plain and variant=='v07'
 if use_new and not enabled:raise RuntimeError('新版适配器未加载，请重启小千或使用经典版。')
 options=[dict(id=0,scale=int(not plain and not use_new))]
 if enabled:options.append(dict(id=1,scale=int(use_new)))
 return options

@contextlib.contextmanager
def server(mode='test',vision=False,adapt=False,device=os.environ.get('XQ_DEVICE','Vulkan1'),untied=False,logdir=None,cancel=None):
 with socket.socket() as s:s.bind(('127.0.0.1',PORT))
 disk=model_folder() if mode=='run' else ROOT
 model=disk/'chat.gguf' if untied or adapt else BASE
 context='16384' if mode=='run' else ('768' if mode=='emb' else '4096')
 a=[str(disk/'runtime'/'llama-server.exe'),'-m',str(model),'--offline','--cors-origins','localhost','--host','127.0.0.1','--port',str(PORT),'--device',device,'-ngl','99','-fa','on','-np','1','-c',context,'-b','256','-ub','256','--cache-ram','0','--reasoning','off','--alias','xiaoqian-4b','--no-warmup','--threads','5']
 if mode=='run':a+=['-ctk','q8_0','-ctv','q8_0','--no-context-shift']
 if mode=='emb':a+=['--embedding','--pooling','none','--embd-normalize','-1']
 if vision:a+=['--mmproj',str(disk/'runtime'/VE.name),'--no-mmproj-offload','--image-max-tokens','512']
 else:a+=['--no-mmproj']
 if adapt:
  paths=installed_adapters(disk) if mode=='run' else [disk/'chat-lora.gguf']
  a+=['--lora',','.join(str(p) for p in paths)]
  if len(paths)>1:a+=['--lora-init-without-apply']
 has_v07.cache_clear()
 logfile=(P(logdir) if logdir else ROOT)/(mode+'.log')
 with open(logfile,'wb') as f:
  proc=subprocess.Popen(a,stdout=f,stderr=f,creationflags=subprocess.CREATE_NO_WINDOW)
  try:
   for _ in range(300):
    if cancel and cancel():raise InterruptedError('启动已取消')
    if proc.poll()!=None:raise RuntimeError(logfile.read_text(errors='replace')[-1200:])
    try:
     if api('health').get('status')=='ok':break
    except Exception:pass
    time.sleep(.5)
   else:raise TimeoutError()
   yield proc
  finally:
   if proc.poll()==None:proc.terminate();proc.wait(15)
if __name__=='__main__':
 with server('emb'):
  t=api('tokenize',content='小千，你好呀',add_special=False)['tokens'];print(t)
  x=api('embeddings',input=t)[0]['embedding']
  print(len(x),len(x[0]),max(x[-1]))
  print(api('apply-template',messages=[dict(role='user',content='你好')])['prompt'])
