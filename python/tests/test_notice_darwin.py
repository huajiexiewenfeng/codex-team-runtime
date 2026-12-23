"""Local, synthetic E05 recovery and adversarial name changes. No native transport."""
import json
import os
import sys
import uuid

import pytest

from codex_team_context import notice_darwin as mac, notice_process as bridge
from codex_team_context.inbox import InboxService
from test_inbox import initialized, request
from test_notice import NODE, ROOT, notice_team

darwin = pytest.mark.skipif(sys.platform != "darwin", reason="requires Darwin renameatx_np")
TOKEN = "b" * 32


def paths(root):
    return {str(root.resolve()/n) for n in
            ("registry.lock", "state.lock", "state.manager-inbox.json.lock")}


def receipt(lock):
    owner = dict(token=TOKEN, nonce=str(uuid.uuid4()), pid=777, path=str(lock))
    lock.write_text(json.dumps(owner, separators=(",", ":")))
    st = lock.stat()
    return dict(e03Lock=owner, identity=[str(st.st_dev), str(st.st_ino), str(st.st_mtime_ns)],
                changed=str(st.st_ctime_ns))


def test_legacy_portable_no_deletion(tmp_path):
    lock = tmp_path.resolve()/"state.lock"
    data = json.dumps(receipt(lock)).encode()
    assert bridge.cleanup_owned(data, TOKEN, paths(tmp_path), read_only=True) == "required"
    if os.name != "nt":
        assert bridge.cleanup_owned(data, TOKEN, paths(tmp_path)) == "required"
    assert lock.exists()


@darwin
@pytest.mark.parametrize("case", ["foreign", "copied", "symlink", "hardlink", "outside",
                                  "pid", "token", "missing", "duplicate", "truncated"])
def test_refusal(tmp_path, case):
    root = tmp_path.resolve()
    lock = root/("other.lock" if case == "outside" else "state.lock")
    report = receipt(lock)
    other = root/"other"
    if case in ("foreign", "copied", "symlink", "hardlink"):
        lock.rename(other)
        if case == "symlink":
            lock.symlink_to(other)
        elif case == "hardlink":
            os.link(other, lock)
        else:
            lock.write_bytes(other.read_bytes() if case == "copied" else b"foreign")
    elif case == "pid":
        report["e03Lock"]["pid"] += 1
    elif case == "token":
        report["e03Lock"]["token"] = "0"*32
    raw = json.dumps(report).encode()
    data = {"missing": b"", "duplicate": raw+b"\n"+raw, "truncated": b"{}"}.get(case, raw)
    before = lock.lstat(), lock.read_bytes()
    assert not mac.recover(data, TOKEN, paths(root), 777)
    assert (lock.lstat().st_ino, lock.read_bytes()) == (before[0].st_ino, before[1])


@darwin
@pytest.mark.parametrize("contender", [False, True])
def test_exchange_at_move(tmp_path, monkeypatch, contender):
    root = tmp_path.resolve()
    lock = root/"state.lock"
    data = json.dumps(receipt(lock)).encode()
    move = mac._move
    def race(src, name, dst, target):
        if name == lock.name:
            lock.rename(root/"old")
            lock.write_bytes(b"other")
            move(src, name, dst, target)
            if contender:
                lock.write_bytes(b"new")
        else:
            move(src, name, dst, target)
    monkeypatch.setattr(mac, "_move", race)
    try:
        result = mac.recover(data, TOKEN, paths(root), 777)
    except OSError:
        assert contender
    else:
        assert not result
    assert lock.read_bytes() == (b"new" if contender else b"other")
    if contender:
        assert [f.read_bytes() for f in root.glob(".notice-*/held")] == [b"other"]


def timeout(allowed, **kwargs):
    script = ("import {ownedLocks} from " + json.dumps((ROOT/"src/notice-adapter.mjs").as_uri())
              + ";await ownedLocks('" + TOKEN + "')(" + json.dumps(sorted(allowed))
              + ",async()=>{await new Promise(r=>setTimeout(r,5000))})")
    return bridge.invoke_notice_process([str(NODE), "--input-type=module", "-e", script],
                                        b"", os.environ.copy(), TOKEN, allowed, timeout=.4, **kwargs)


@darwin
def test_timeout_then_status(notice_team):
    _, rp, sp, init = initialized(notice_team)
    allowed = {str(rp)+".lock", str(sp)+".lock", str(sp)+".manager-inbox.json.lock"}
    result = timeout(allowed)
    assert result["reasonCode"] == "BRIDGE_TIMEOUT" and result["cleanupStatus"] == "complete"
    assert result["mutationUnknown"] and not result["hostActionExecuted"] and "sendNow" not in result
    current = InboxService(notice_team[0]).handle(request("status", operation_id="init"))
    assert current["operation"]["response"]["inboxVersion"] == init["inboxVersion"]


@darwin
@pytest.mark.parametrize("live", [False, True])
def test_no_proof_or_readonly(tmp_path, monkeypatch, live):
    if live:
        monkeypatch.setattr(mac, "group_gone", lambda pid: False)
    allowed = paths(tmp_path)
    result = timeout(allowed, read_only=not live)
    assert result["cleanupStatus"] == "required" and result["executionEnded"] is not live
    assert all(os.path.isfile(p) for p in allowed)


def test_platform_routing(tmp_path, monkeypatch):
    # Exercise the original handle branch without using any actual Windows APIs.
    from types import SimpleNamespace
    root = tmp_path.resolve()
    lock = root/"state.lock"
    owner = receipt(lock)["e03Lock"]
    raw = json.dumps({"e03Lock": owner}).encode()
    seen = []
    monkeypatch.setattr(bridge, "_delete_owned_windows", lambda *args: seen.append(args))
    for name, count in (("posix", 0), ("nt", 1)):
        monkeypatch.setattr(bridge, "os", SimpleNamespace(path=os.path, name=name))
        assert bridge.cleanup_owned(raw, TOKEN, paths(root)) == "required"
        assert len(seen) == count
    assert seen == [(str(lock), owner)]


@darwin
def test_timeout_does_not_infer_exit(monkeypatch, tmp_path):
    import subprocess

    class Unreaped:
        pid = 123
        def communicate(self, *args, **kwargs):
            raise subprocess.TimeoutExpired("synthetic", 1)
        def poll(self):
            return None
        def kill(self):
            pass
        def wait(self, timeout):
            raise subprocess.TimeoutExpired("synthetic", timeout)

    monkeypatch.setattr(bridge.subprocess, "Popen", lambda *a, **kw: Unreaped())
    monkeypatch.setattr(bridge.os, "killpg", lambda *a: None)
    monkeypatch.setattr(mac, "recover", lambda *a: pytest.fail("cleanup before exit"))
    result = timeout(paths(tmp_path))
    assert result["reasonCode"] == "EXECUTION_RECOVERY_REQUIRED"
    assert not result["executionEnded"] and result["cleanupStatus"] == "required"
    assert result["mutationUnknown"] and not result["hostActionExecuted"]


@darwin
def test_release_never_unlinks_reacquired_name(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    lock = root/"state.lock"
    report = receipt(lock)
    move = mac._move
    def acquire(src, name, dst, target):
        move(src, name, dst, target)
        lock.write_bytes(b"reacquired")
    monkeypatch.setattr(mac, "_move", acquire)
    assert not mac.recover(json.dumps(report).encode(), TOKEN, paths(root), 777)
    assert lock.read_bytes() == b"reacquired"
