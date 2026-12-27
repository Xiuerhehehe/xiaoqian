"""Scoped Windows process checks. Never stop a process by image name alone."""
import ctypes as C
from ctypes import wintypes as W
import contextlib, os, socket, struct
from pathlib import Path

k=C.WinDLL('kernel32',use_last_error=True)
def win(fn,rtype,*types):
    fn.restype=rtype
    fn.argtypes=list(types)
    return fn

H=W.HANDLE
U=W.DWORD
V=C.c_void_p
P=C.POINTER
openproc=win(k.OpenProcess,H,U,W.BOOL,U)
close=win(k.CloseHandle,W.BOOL,H)
query=win(k.QueryFullProcessImageNameW,W.BOOL,H,U,W.LPWSTR,P(U))
times=win(k.GetProcessTimes,W.BOOL,H,V,V,V,V)
kill=win(k.TerminateProcess,W.BOOL,H,U)
wait=win(k.WaitForSingleObject,U,H,U)
tcp=win(C.WinDLL('iphlpapi').GetExtendedTcpTable,U,V,P(U),W.BOOL,U,U,U)
mutex=win(k.CreateMutexW,H,V,W.BOOL,W.LPCWSTR)
release=win(k.ReleaseMutex,W.BOOL,H)
createjob=win(k.CreateJobObjectW,H,V,W.LPCWSTR)
assign=win(k.AssignProcessToJobObject,W.BOOL,H,H)
setjob=win(k.SetInformationJobObject,W.BOOL,H,C.c_int,V,U)
current=win(k.GetCurrentProcess,H)

def listener(port):
    # TCP_TABLE_OWNER_PID_LISTENER, IPv4 only. A wildcard also conflicts.
    count=U()
    for _ in range(5):
        buf=C.create_string_buffer(max(128,count.value))
        count.value=C.sizeof(buf)
        rc=tcp(buf,C.byref(count),False,2,3,0)
        if rc==122:continue
        if rc:raise C.WinError(rc)
        hits=set()
        for i in range(struct.unpack_from('<I',buf)[0]):
            _,ip,p,_,_,pid=struct.unpack_from('<6I',buf,4+24*i)
            if socket.ntohs(p&65535)==port and ip in (0,0x0100007f):hits.add(pid)
        if len(hits)>1:raise RuntimeError(f'端口 {port} 有多个监听进程，未操作。')
        return next(iter(hits),None)
    raise RuntimeError('无法读取本机端口列表。')

@contextlib.contextmanager
def handle(pid,stop=False):
    h=openproc(0x1000|0x100000|(1 if stop else 0),False,pid)
    if not h:raise C.WinError(C.get_last_error())
    try:yield h
    finally:close(h)

def identity(h):
    name=C.create_unicode_buffer(32768)
    n=U(len(name))
    stamps=(C.c_ulonglong*4)()
    if not query(h,0,name,C.byref(n)) or not times(h,*[C.byref(stamps,8*i) for i in range(4)]):
        raise C.WinError(C.get_last_error())
    return Path(name.value),stamps[0]

def info(pid):
    with handle(pid) as h:return identity(h)

def alive(pid,stamp):
    try:
        with handle(pid) as h:return wait(h,0)==258 and identity(h)[1]==stamp
    except OSError:return False

@contextlib.contextmanager
def control_lock():
    h=mutex(None,False,r'Local\XiaoQian.MrEcho.19940.Control')
    if not h:raise C.WinError(C.get_last_error())
    try:
        if wait(h,190000) not in (0,128):raise RuntimeError('另一个小千启动或关闭操作尚未结束。')
        try:yield
        finally:release(h)
    finally:close(h)

def own_job():
    # All newly created children die if this supervisor is interrupted.
    # Never assign an unrelated process or the caller's console to this job.
    job=createjob(None,None)
    if not job:raise C.WinError(C.get_last_error())
    data=C.create_string_buffer(144 if C.sizeof(V)==8 else 112)
    struct.pack_into('<I',data,16,0x2000)
    if not setjob(job,9,data,C.sizeof(data)) or not assign(job,current()):
        err=C.get_last_error()
        close(job)
        raise C.WinError(err)
    return job # kernel closes this noninheritable handle on process exit

def attach(job,h):
    return bool(assign(job,h))

def trusted_stop(h,expected,pid,port):
    if wait(h,0)==0:return
    if identity(h)!=expected or listener(port)!=pid:
        raise RuntimeError('进程身份已改变，停止操作已取消。')
    if not kill(h,0) and wait(h,0)!=0:raise C.WinError(C.get_last_error())
    if wait(h,15000)!=0:raise RuntimeError('等待小千退出超时。')
