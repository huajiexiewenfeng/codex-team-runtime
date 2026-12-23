"""Opt-in clock evidence for private Mac series ledgers."""
import ctypes as ct
import sys
import time
import uuid

POLICY = 'mac-continuous-v1'
NS = 1_000_000_000
SKEW = 250_000_000


class Timebase(ct.Structure):
    _fields_ = [('numer', ct.c_uint32), ('denom', ct.c_uint32)]


def require(ok):
    if not ok:
        raise ValueError('missing or inconsistent clock evidence')


def sample():
    require(sys.platform == 'darwin')
    lib = ct.CDLL('/usr/lib/libSystem.B.dylib')
    buf = ct.create_string_buffer(64)
    length = ct.c_size_t(len(buf))
    read = lib.sysctlbyname
    read.argtypes = [ct.c_char_p, ct.c_void_p, ct.POINTER(ct.c_size_t), ct.c_void_p, ct.c_size_t]
    require(read(b'kern.bootsessionuuid', buf, ct.byref(length), None, 0) == 0)
    boot = buf.value.decode('ascii').lower()
    require(length.value in (36, 37) and len(boot) == 36)
    scale = Timebase()
    require(lib.mach_timebase_info(ct.byref(scale)) == 0 and scale.numer and scale.denom)
    ticks = lib.mach_continuous_time
    ticks.restype = ct.c_uint64
    ticks.argtypes = []
    before = ticks() * scale.numer // scale.denom
    wall = time.time_ns()
    after = ticks() * scale.numer // scale.denom
    return boot, wall, before, after


def observed():
    boot, wall, start, end = sample()
    require(type(boot) is str and str(uuid.UUID(boot)) == boot and uuid.UUID(boot).int)
    require(all(type(n) is int and n > 0 for n in (wall, start, end)))
    require(0 <= end - start <= 50_000_000)
    return boot, wall, start, end


def anchor(permit, expires):
    boot, wall, start, end = observed()
    deadline = start + expires * NS - wall
    require(end < deadline)
    return dict(policy=POLICY, permit=permit, boot=boot, wall=wall, start=start,
                deadline=deadline, expires=expires * NS)


def verify(record, last):
    boot, wall, start, end = observed()
    require(boot == record['boot'])
    require(record['wall'] <= last[0] <= wall and record['start'] <= last[1] <= start)
    if wall >= record['expires'] or end >= record['deadline']:
        raise ValueError('expired')
    require(abs((wall - record['wall']) - (end - record['start'])) <= SKEW)
    return wall, end
