"""Sandboxed Python runner for the TEAMLO AI Cloud Computer.

Run as an unprivileged user with resource limits. Reads the user's code on stdin and executes it inside the
working directory. An audit hook (installed before any user code runs) blocks network sockets, subprocesses,
native code loading, and any file access outside the working directory (read-only access to the Python
standard library is allowed)."""
import os
import sys
import sysconfig

WORK = os.path.realpath(os.getcwd())
_READ_OK = tuple(sorted({os.path.realpath(p) for p in (sysconfig.get_paths().values()) if p} | {os.path.realpath(sys.prefix), os.path.realpath(sys.base_prefix),
                                                                                                "/usr/share/zoneinfo", "/usr/lib/python3", "/usr/lib/python3.11"}))
_BLOCK = frozenset({"socket.__new__", "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.gethostbyname", "subprocess.Popen", "os.system",
                    "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty", "os.kill", "os.killpg", "ctypes.dlopen", "ctypes.dlsym",
                    "ctypes.cdata", "ctypes.call_function", "gc.get_objects", "gc.get_referrers", "gc.get_referents", "sys.setprofile", "sys.settrace",
                    "os.chroot", "os.setuid", "os.putenv", "os.unsetenv", "_posixsubprocess.fork_exec", "pty.spawn", "webbrowser.open"})
_PATH_EVENTS = frozenset({"os.listdir", "os.scandir", "os.remove", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown", "os.symlink",
                          "os.link", "os.truncate", "os.utime", "shutil.rmtree", "shutil.copyfile", "shutil.move", "os.chdir", "glob.glob"})


def _inside(p, roots, _any=any):
    return _any(p == r or p.startswith(r.rstrip("/") + "/") for r in roots)


def _hook(event, args, _block=_BLOCK, _paths=_PATH_EVENTS, _work=(WORK,), _read=_READ_OK, _inside=_inside, _rp=os.path.realpath, _dec=os.fsdecode, _isinst=isinstance, _type=type, _str=str, _any=any, _PE=PermissionError):
    if event == "import" and args[0] in ("ctypes", "_ctypes", "_posixsubprocess") and _isinst(args[0], _str):
        raise _PE(f"Blocked in the Cloud Computer sandbox: import {args[0]}")
    if event in _block:
        raise _PE(f"Blocked in the Cloud Computer sandbox: {event}")
    if event == "object.__setattr__" and _type(args[0]).__name__ in ("function", "code", "module"):
        raise _PE("Blocked in the Cloud Computer sandbox: modifying functions")
    if event == "open":
        path, mode = args[0], args[1] or "r"
        if _isinst(path, int):
            return
        p = _rp(_dec(path))
        if _inside(p, _work):
            return
        if _inside(p, _read) and not _any(c in _str(mode) for c in "wax+"):
            return
        raise _PE(f"Only files in your Cloud Computer folder can be opened ({os.fsdecode(path)})")
    if event in _paths:
        for a in args:
            if _isinst(a, (str, bytes)):
                p = _rp(_dec(a))
                if not _inside(p, _work) and not (event in ("os.listdir", "os.scandir", "glob.glob") and _inside(p, _read)):
                    raise _PE(f"Only your Cloud Computer folder is accessible ({os.fsdecode(a)})")


def _seccomp():
    """Kernel-level isolation (inherited, irreversible): no network sockets, no launching programs, no tracing."""
    import ctypes
    import ctypes.util
    lib = ctypes.CDLL(ctypes.util.find_library("seccomp") or "libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    ctx = lib.seccomp_init(0x7FFF0000)  # allow by default
    if not ctx:
        raise SystemExit("sandbox unavailable")
    for name in ("socket", "socketpair", "connect", "bind", "listen", "accept", "accept4", "sendto", "sendmsg", "execve", "execveat", "ptrace",
                 "process_vm_readv", "process_vm_writev", "mount", "umount2", "unshare", "setns", "bpf", "keyctl", "add_key", "request_key",
                 "kexec_load", "init_module", "finit_module", "delete_module", "perf_event_open", "userfaultfd", "io_uring_setup",
                 "io_uring_enter", "io_uring_register", "pivot_root", "chroot", "swapon", "reboot", "open_by_handle_at", "name_to_handle_at"):
        nr = lib.seccomp_syscall_resolve_name(name.encode())
        if nr >= 0 and lib.seccomp_rule_add(ctx, 0x00050001, nr, 0) != 0:  # EPERM
            raise SystemExit("sandbox unavailable")
    if lib.seccomp_load(ctx) != 0:
        raise SystemExit("sandbox unavailable")


_seccomp()
for _m in [m for m in sys.modules if m == "ctypes" or m.startswith(("ctypes.", "_ctypes"))]:
    del sys.modules[_m]
code = sys.stdin.read()
for k in list(os.environ):
    if k not in ("PATH", "HOME", "LANG"):
        del os.environ[k]
sys.addaudithook(_hook)
sys.argv = ["main.py"]
exec(compile(code, "main.py", "exec"), {"__name__": "__main__"})
