"""Private foreground loop and an explicit, per-project launchd controller."""
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import tempfile
import time

from . import local_wiki as wiki


def hid():
    raw = subprocess.check_output(["/usr/sbin/ioreg","-c","IOHIDSystem","-r","-d","1"],
                                  timeout=4, stderr=subprocess.DEVNULL)
    samples = re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)', raw)
    return min(int(x) for x in samples) // 1000000000


def files(home, folder):
    root = home/folder
    if root.is_symlink():
        raise ValueError
    return sorted(root.glob("*.md"))


def signature(paths):
    return tuple((p, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
                 for p in paths for s in [p.lstat()])


def load(path):
    return json.loads(wiki.read(path)) if os.path.lexists(path) else []


def render(home, history):
    path = home/"Research.md"
    sections = ["\n## " + r["utc"] + "\n\n" + wiki.block(r["source"]) +
                "\n\n### Liaison\n\n" + wiki.block(r["analysis"]) +
                "\n\n### CEO\n\n" + wiki.block(r["decision"]) + "\n" for r in history]
    title = "# 本地研究\n"
    current = wiki.read(path) if os.path.lexists(path) else ""
    page = title + "".join(sections)
    if current == page:
        return
    if current and (not sections or current != title + "".join(sections[:-1])):
        raise ValueError
    if sections:
        wiki.write(path, page)


class Watch:
    def __init__(self, home, health, chat, idle=hid):
        self.home, self.health, self.chat, self.idle = home, health, chat, idle
        self.done = self.scanned = None
        self.delay = 5

    def inputs(self):
        return signature([self.home/"Founder.md"] + files(self.home,"inbox")) + tuple(
            signature([p]) for p in [self.home/".wiki.json"] if os.path.lexists(p))

    def resources(self):
        return signature(files(self.home,"library"))

    def ready(self):
        status = self.health(self.home)
        return all(status[r]["busy"] is False for r in ("ceo","liaison"))

    def research(self, stamp):
        home = self.home
        ledger = home/".research.json"
        records = load(ledger)
        render(home,records)
        rounds = load(home/".wiki.json")
        seen = {r["key"] for r in records}
        used = {x["sha256"] for r in rounds for x in r["sources"][1:]}
        item = None
        for p, *_ in stamp[1]:
            text = wiki.read(p)
            key = wiki.digest(text)
            if key not in seen | used and text.strip():
                item = dict(file="library/"+p.name, text=text)
                source = item["file"]+" "+key
                break
        if not item:
            key = "round-"+str(len(rounds))
            if not rounds or key in seen:
                self.scanned = stamp
                return "idle"
            source = "待解问题 · " + key

        def guard():
            if self.inputs() != stamp[0] or self.resources() != stamp[1] or self.idle() < 120:
                raise BlockingIOError

        def ask(role, instruction):
            guard()
            if not self.ready():
                raise BlockingIOError
            evidence_rule = ("recentInbox 是最近非空工作批次末三份收件原文及来源摘要。"
                             "核对材料内容时原文优先于历史结论和旧研究；未见全文不能推断原件缺项。"
                             "未提供的材料标为未知，不把摘要未提及当作反证。")
            answer = self.chat(home, role, wiki.COMMON + evidence_rule + instruction,
                               json.dumps(context,ensure_ascii=False), max_tokens=2048)
            if not isinstance(answer,str) or not answer.strip() or len(answer)>12000:
                raise ValueError
            return answer.strip()

        recent = next((r["inbox"][-3:] for r in reversed(rounds) if r.get("inbox")), [])
        context = dict(founder=wiki.read(home/"Founder.md"), library=item, recentInbox=recent,
                       history=[{k:r[k] for k in ("utc","ceo","liaison")} for r in rounds[-3:]],
                       previousResearch=records[-2:])
        analysis = ask("liaison","空闲研究。围绕目标和未解决问题自主选择一个有增量价值的问题。"
                       "根据资料指出可核实依据、反例或缺口，不重复旧建议。无价值只答安静。限200字。")
        context["liaisonNow"] = analysis
        quiet = re.match(r"^安静[ \t]*(?:$|[。.！!：:；;\r\n])", analysis) is not None
        decision = "未发起复核" if quiet else ask("ceo","空闲研究。独立复核当轮建议，给出可复用结论、"
                                           "局限与下次验证条件，不做外部承诺。无增量只答安静。限200字。")
        records.append(dict(key=key, source=source, round=len(rounds), analysis=analysis,
                            decision=decision, utc=datetime.now(timezone.utc).isoformat(timespec="seconds")))
        fd = os.open(home,os.O_RDONLY|os.O_DIRECTORY)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            guard()
            wiki.write(ledger,json.dumps(records,ensure_ascii=False))
            render(home,records)
        finally:
            os.close(fd)
        return "quiet" if quiet else "research"

    def step(self):
        now = self.inputs()
        if now != self.done:
            status = wiki.run(self.home,"status")
            if status["pending"] or status["founderChanged"]:
                if not self.ready():
                    return "busy"
                # Research is background evidence, never a new inbox trigger.
                try:
                    research = load(self.home/".research.json")[-2:]
                except (ValueError, OSError, TypeError, KeyError):
                    research = []

                def work_chat(home, role, system, prompt, **kwargs):
                    if research:
                        data = json.loads(prompt)
                        data["previousResearch"] = research
                        prompt = json.dumps(data, ensure_ascii=False)
                        system += "previousResearch 仅供参考，不触发额外工作。"
                    return self.chat(home, role, system, prompt, **kwargs)

                wiki.run(self.home,chat=work_chat)
                return "work"
            if self.done is None and status["round"]:
                # Repair interrupted page publication without starting a model.
                def refuse(*args, **kwargs):
                    raise BlockingIOError
                wiki.run(self.home,chat=refuse)
            self.done = now
        stamp = (now,self.resources())
        if stamp == self.scanned:
            return "idle"
        if self.idle() < 120:
            return "active"
        return self.research(stamp)

    def tick(self):
        try:
            state = self.step()
        except BlockingIOError:
            state = "busy"
        except Exception:
            state = "error"
        self.delay = min(120,self.delay*2) if state in ("busy","error") else 5
        return state,self.delay


def log_state(home, state):
    # Only the resident opens the volume log. A failed log cannot restart the job.
    try:
        flags = os.O_CREAT | os.O_APPEND | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(home/".resident.log", flags, 0o600)
        try:
            st = os.fstat(fd)
            if (stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
                    and st.st_nlink == 1 and not st.st_mode & 0o077):
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                os.write(fd, f"{now} {state}\n".encode("ascii"))
        finally:
            os.close(fd)
    except OSError:
        pass


def serve(home):
    from .local_models import health, chat
    fd = os.open(home/".resident.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        watcher = Watch(home,health,chat)
        previous = None
        while True:
            try:
                before = watcher.inputs()
            except Exception:
                before = None
            state,delay = watcher.tick()
            if previous != state or state in ("work","research"):
                log_state(home,state)
            previous = state
            for _ in range(delay//5):
                time.sleep(5)
                if delay > 5:
                    try:
                        if watcher.inputs() != before:
                            watcher.delay = 5
                            break
                    except Exception:
                        pass
    finally:
        os.close(fd)


def spec(home):
    label = "local.codex.wiki."+wiki.digest(str(home))[:16]
    wait = ('until [[ -f "$1" && -r "$1" ]]; do /bin/sleep 60; done; '
            'exec /bin/sh "$1" serve')
    args = ["/bin/zsh", "-f", "-c", wait, label, str(home/"resident.sh")]
    return dict(Label=label,ProgramArguments=args,
                RunAtLoad=True,KeepAlive=True,ThrottleInterval=30,Nice=15,ProcessType="Background",
                StandardOutPath="/dev/null",StandardErrorPath="/dev/null")


def ctl(*args):
    return subprocess.run(["/bin/launchctl",*args],capture_output=True,text=True,timeout=15)


def manage(home,action,folder,call=ctl):
    desired = spec(home)
    label = desired["Label"]
    candidate = home/(label+".plist")
    expected = plistlib.dumps(desired)
    domain = "gui/"+str(os.getuid())
    target = domain+"/"+label
    dest = folder/candidate.name
    if folder.is_symlink() or not folder.is_dir() or folder.stat().st_uid != os.getuid():
        raise ValueError
    def ours():
        return (not dest.is_symlink() and dest.is_file() and dest.stat().st_uid == os.getuid()
                and dest.stat().st_nlink == 1 and dest.read_bytes() == expected)

    if os.path.lexists(dest) and not ours():
        raise ValueError
    probe = call("print",target)
    loaded = probe.returncode == 0
    if loaded:
        if not ours() or ("path = "+str(dest)) not in [l.strip() for l in probe.stdout.splitlines()]:
            raise ValueError
    elif probe.returncode != 113:
        raise ValueError
    if action == "status":
        return "loaded" if loaded else ("installed" if ours() else "absent")
    if action == "start":
        if candidate.is_symlink() or candidate.read_bytes() != expected:
            raise ValueError
        if loaded:
            return "loaded"
        if not ours():
            with tempfile.NamedTemporaryFile(dir=folder) as f:
                f.write(expected)
                f.flush()
                os.fsync(f.fileno())
                os.link(f.name,dest)
        if not ours() or call("bootstrap",domain,str(dest)).returncode:
            raise ValueError
        return "loaded"
    if action != "stop":
        raise ValueError
    if loaded and call("bootout",domain,str(dest)).returncode:
        raise ValueError
    if ours():
        dest.unlink()
    return "absent"


def main():
    try:
        os.umask(0o077)
        path, action = sys.argv[1:]
        home = Path(path)
        if not home.is_absolute() or home.resolve(strict=True)!=home or not home.is_dir():
            raise ValueError
        if action == "serve":
            serve(home)
        else:
            folder = Path.home()/"Library"/"LaunchAgents"
            if action == "start":
                folder.mkdir(exist_ok=True)
            print(manage(home,action,folder))
        return 0
    except Exception:
        print("unavailable")
        return 2


if __name__ == "__main__":
    sys.exit(main())
