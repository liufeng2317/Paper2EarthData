"""The sandbox of ``paper2earthdata agent``: the process restricts itself by Landlock, then runs the command; the
command and every process it starts can read only the listed paths and write only the listed writable ones. Other
processes, the user's included, are not affected, and no privileges are needed.

    python -m paper2earthdata.landlock --ro <path> ... --rw <path> ... [--cwd <dir>] -- <command> ...

Linux 5.13+ with Landlock enabled (``available()``). Paths that do not exist are skipped. Rules on a file grant only
the rights that apply to files. Standard library only."""
from __future__ import annotations

import ctypes
import os
import stat
import sys

SYS_CREATE, SYS_ADD_RULE, SYS_RESTRICT = 444, 445, 446        # the same numbers on x86_64 and aarch64
RULE_PATH_BENEATH = 1
PR_SET_NO_NEW_PRIVS = 38
EXECUTE, WRITE_FILE, READ_FILE, READ_DIR = 1 << 0, 1 << 1, 1 << 2, 1 << 3
ALL_ABI1 = (1 << 13) - 1                                       # every file-system right of ABI 1
FILE_RIGHTS = EXECUTE | WRITE_FILE | READ_FILE
READ = EXECUTE | READ_FILE | READ_DIR


class RulesetAttr(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def available() -> bool:
    """Whether the kernel supports Landlock."""
    try:
        return ctypes.CDLL(None, use_errno=True).syscall(SYS_CREATE, None, 0, 1) >= 1   # 1: the ABI version
    except (OSError, AttributeError):
        return False


def restrict(read_only: list[str], read_write: list[str]) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    attr = RulesetAttr(ALL_ABI1)
    fd = libc.syscall(SYS_CREATE, ctypes.byref(attr), ctypes.sizeof(attr), 0)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "landlock_create_ruleset")
    for paths, rights in ((read_only, READ), (read_write, ALL_ABI1)):
        for p in paths:
            try:
                pfd = os.open(p, os.O_PATH | os.O_CLOEXEC)
            except OSError:
                continue
            try:
                allowed = rights if stat.S_ISDIR(os.fstat(pfd).st_mode) else rights & FILE_RIGHTS
                rule = PathBeneath(allowed, pfd)
                if libc.syscall(SYS_ADD_RULE, fd, RULE_PATH_BENEATH, ctypes.byref(rule), 0) != 0:
                    raise OSError(ctypes.get_errno(), f"landlock_add_rule {p}")
            finally:
                os.close(pfd)
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(NO_NEW_PRIVS)")
    if libc.syscall(SYS_RESTRICT, fd, 0) != 0:
        raise OSError(ctypes.get_errno(), "landlock_restrict_self")
    os.close(fd)


def main(argv: list[str]) -> None:
    ro, rw, mode, cwd = [], [], None, None
    i = 0
    while i < len(argv) and argv[i] != "--":
        if argv[i] in ("--ro", "--rw"):
            mode = argv[i]
        elif argv[i] == "--cwd":
            cwd = argv[i + 1]
            i += 1
        else:
            (ro if mode == "--ro" else rw).append(argv[i])
        i += 1
    cmd = argv[i + 1:]
    if not cmd:
        raise SystemExit(__doc__)
    if cwd:
        os.chdir(cwd)
    restrict(ro, rw)
    os.execvp(cmd[0], cmd)


if __name__ == "__main__":
    main(sys.argv[1:])
