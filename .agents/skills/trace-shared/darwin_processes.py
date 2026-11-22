"""Read macOS process facts via libproc when ps/lsof are unavailable."""
from __future__ import annotations

import ctypes as c
import os
from datetime import datetime
from functools import lru_cache

# Layouts from the macOS SDK's <sys/proc_info.h> (64-bit Darwin).
PROC_PIDTBSDINFO = 3
PROC_PIDVNODEPATHINFO = 9
SZOMB = 5
MAXCOMLEN = 16
MAXPATHLEN = 1024


class BSDInfo(c.Structure):
    _fields_ = [
        ("flags", c.c_uint32), ("status", c.c_uint32), ("exit_status", c.c_uint32),
        ("pid", c.c_uint32), ("ppid", c.c_uint32), ("uids_gids_reserved", c.c_uint32 * 7),
        ("comm", c.c_char * MAXCOMLEN), ("name", c.c_char * (2 * MAXCOMLEN)),
        ("nfiles", c.c_uint32), ("pgid", c.c_uint32), ("jobc", c.c_uint32),
        ("tty_device", c.c_uint32), ("tty_group", c.c_uint32), ("nice", c.c_int32),
        ("start_seconds", c.c_uint64), ("start_microseconds", c.c_uint64),
    ]


class VnodeInfoPath(c.Structure):
    _fields_ = [
        ("device", c.c_uint32), ("mode", c.c_uint16), ("nlink", c.c_uint16),
        ("inode", c.c_uint64), ("uid", c.c_uint32), ("gid", c.c_uint32),
        ("times_size_blocks", c.c_int64 * 10), ("blocksize_flags_gen_rdev", c.c_uint32 * 4),
        ("reserved", c.c_int64 * 2), ("type_pad_fsid", c.c_int32 * 4),
        ("path", c.c_char * MAXPATHLEN),
    ]


@lru_cache(maxsize=1)
def _libproc():
    lib = c.CDLL("/usr/lib/libproc.dylib")
    lib.proc_listallpids.argtypes = [c.c_void_p, c.c_int]
    lib.proc_pidpath.argtypes = [c.c_int, c.c_void_p, c.c_uint32]
    lib.proc_pidinfo.argtypes = [c.c_int, c.c_int, c.c_uint64, c.c_void_p, c.c_int]
    return lib


def process_rows() -> list[dict]:
    lib = _libproc()
    count = lib.proc_listallpids(None, 0)
    if count <= 0:
        return []
    pids = (c.c_int * (count * 2))()
    count = lib.proc_listallpids(pids, c.sizeof(pids))
    rows = []
    for pid in pids[:max(count, 0)]:
        info = BSDInfo()
        if pid <= 0 or lib.proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, c.byref(info), c.sizeof(info)) != c.sizeof(info):
            continue
        path = c.create_string_buffer(4 * MAXPATHLEN)
        executable = os.fsdecode(path.value) if lib.proc_pidpath(pid, path, c.sizeof(path)) > 0 else os.fsdecode(info.comm)
        date = datetime.fromtimestamp(info.start_seconds)
        rows.append({"pid": pid, "ppid": info.ppid, "pgid": info.pgid,
                     "started_at": f"{date:%a %b} {date.day} {date:%H:%M:%S %Y}",
                     "command": executable, "cwd": "", "state": "Z" if info.status == SZOMB else "",
                     "birth": info.start_seconds * 1_000_000 + info.start_microseconds})
    return rows


def process_cwds(pids: list[int]) -> dict[int, str]:
    lib = _libproc()
    found = {}
    for pid in pids:
        paths = (VnodeInfoPath * 2)()
        if lib.proc_pidinfo(pid, PROC_PIDVNODEPATHINFO, 0, paths, c.sizeof(paths)) == c.sizeof(paths) and paths[0].path:
            found[pid] = os.fsdecode(paths[0].path)
    return found
