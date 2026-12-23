"""Fixed macOS local checker. No arbitrary executable, profile, input paths or environment."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

from .discovery import check
from .research_front import plan_valid, rows_valid

_SOURCE = r"""
#include <stdio.h>
#include <unistd.h>
#include <stdlib.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <netinet/in.h>
extern int sandbox_init(const char *, unsigned long, char **);
static int limit(int k, rlim_t n) {
    struct rlimit r={n,n};
    return setrlimit(k,&r);
}
static int denied(int r){return r==-1 && (errno==EPERM || errno==EACCES);}
static int n,h,t,group[128],v[128];
static int signal_for(int skip) {
    int count[2]={0}, yes[2]={0}, miss[2]={0};
    for(int i=0;i<n;i++) if(i!=skip){
        int g=group[i];
        count[g]++; yes[g]+=(v[i]==1); miss[g]+=(v[i]==2);
    }
    for(int g=0;g<2;g++) if(count[g]-miss[g]<h)return 0;
    int delta=yes[0]*count[1]-yes[1]*count[0], goal=t*count[0]*count[1];
    if((delta-miss[1]*count[0])*10000>=goal)return 1;
    return (delta+miss[0]*count[1])*10000<goal ? -1 : 0;
}
int main(void) {
    char *err=0;
    if(limit(RLIMIT_CPU,1)||limit(RLIMIT_NOFILE,16)||limit(RLIMIT_FSIZE,0)
       ||limit(RLIMIT_CORE,0)||limit(RLIMIT_STACK,4*1024*1024))return 70;
    if(sandbox_init("(version 1)(deny default)",0,&err))return 71;
    if(getenv("HOME")||getenv("PATH")||getenv("B2_PROBE"))return 72;
    if(!denied(open("../forbidden/outside",O_RDONLY))||!denied(open("alias",O_RDONLY))||
       !denied(open("../forbidden/outside",O_WRONLY))||!denied(open("alias",O_WRONLY)))return 73;
    int fd=socket(AF_INET,SOCK_STREAM,0);
    if(fd>=0){
        struct sockaddr_in a={.sin_family=AF_INET,.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
        if(!denied(bind(fd,(void*)&a,sizeof a)))return 74;
        close(fd);
    }else if(!denied(fd))return 75;
    int child=fork();
    if(child==0)_exit(76);
    if(!denied(child))return 77;
    if(scanf("%d",&n)!=1||n<0||n>128)return 78;
    if(n==0){puts("guarded");return 0;}
    if(scanf("%d%d",&h,&t)!=2||h<1||h>128||t<1||t>10000)return 79;
    for(int i=0;i<n;i++)
        if(scanf("%d%d",&group[i],&v[i])!=2||group[i]<0||group[i]>1||v[i]<0||v[i]>2)return 80;
    printf("guarded %d",signal_for(-1));
    for(int i=0;i<n;i++)printf(" %d",v[i]==2?2:signal_for(i));
    puts("");
    return 0;
}
"""
BUILD = hashlib.sha256(_SOURCE.encode()).hexdigest()


@contextmanager
def checker():
    check(sys.platform == "darwin", "no verified sandbox")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        exe = root / "check"
        (root / "forbidden").mkdir()
        cwd = root / "empty"
        cwd.mkdir()
        canary = root / "forbidden/outside"
        canary.write_bytes(b"non-sensitive probe")
        (cwd / "alias").symlink_to(canary)
        check((cwd / "alias").read_bytes() == canary.read_bytes() and os.access(canary, os.W_OK))
        built = subprocess.run(["/usr/bin/clang", "-Os", "-x", "c", "-", "-lsandbox",
                                "-o", str(exe)], input=_SOURCE.encode(), cwd=root,
                               env={"TMPDIR": str(root), "PATH": "/usr/bin:/bin"},
                               timeout=15, capture_output=True)
        check(built.returncode == 0, "compiler unavailable")
        exe.chmod(0o500)
        binary_hash = hashlib.sha256(exe.read_bytes()).hexdigest()

        def invoke(payload):
            check(len(payload) <= 1024 and not exe.is_symlink()
                  and hashlib.sha256(exe.read_bytes()).hexdigest() == binary_hash, "binary")
            proc = subprocess.Popen([str(exe)], cwd=cwd, env={}, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)
            try:
                out, err = proc.communicate(payload, timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            check(proc.returncode == 0 and not err and len(out) <= 1024,
                  "sandbox or process failed: " + str(proc.returncode))
            check(canary.read_bytes() == b"non-sensitive probe")
            return proc.pid, out.split()

        _, probe = invoke(b"0\n")
        check(probe == [b"guarded"], "missing sandbox")
        proof = dict(build=BUILD, binary=binary_hash, profile="deny-default",
                     probes=["read", "write", "alias-read", "alias-write", "loopback-bind",
                             "fork", "environment"], cpuSeconds=1, timeoutSeconds=3,
                     stackMiB=4, maxRows=128)

        def execute(plan, rows):
            plan_valid(plan)
            rows_valid(rows)
            args = [len(rows), plan["minKnown"], plan["minGapBps"]]
            for r in rows:
                args += [int(r["group"] != plan["direction"][0]),
                         2 if r["value"] is None else r["value"]]
            wire = (" ".join(map(str, args)) + "\n").encode()
            pid, parsed = invoke(wire)
            check(len(parsed) == len(rows)+2 and parsed[0] == b"guarded", "output")
            names = {b"-1": "against", b"0": "unknown", b"1": "supports"}
            signal = names[parsed[1]]
            changes = {}
            for r, code in zip(rows, parsed[2:]):
                if r["value"] is None:
                    check(code == b"2")
                else:
                    changes[r["ref"]] = names[code]
            return dict(pid=pid, exitCode=0, proof=proof, signal=signal, removed=changes,
                        sensitive=[k for k,v in changes.items() if v != signal],
                        units=1+len(changes), wireHash=hashlib.sha256(wire).hexdigest())
        yield proof, execute
