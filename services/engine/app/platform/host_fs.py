"""Owner-bound file access and single-process locks on POSIX and Windows."""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path

if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    _INVALID = ctypes.c_void_p(-1).value
    _REPARSE = 0x400
    _OPEN_REPARSE = 0x00200000
    _BACKUP_SEMANTICS = 0x02000000

    class _FileInfo(ctypes.Structure):
        _fields_ = [("attributes", wintypes.DWORD), ("created_low", wintypes.DWORD),
                    ("created_high", wintypes.DWORD), ("accessed_low", wintypes.DWORD),
                    ("accessed_high", wintypes.DWORD), ("written_low", wintypes.DWORD),
                    ("written_high", wintypes.DWORD), ("volume", wintypes.DWORD),
                    ("size_high", wintypes.DWORD), ("size_low", wintypes.DWORD),
                    ("links", wintypes.DWORD), ("file_high", wintypes.DWORD),
                    ("file_low", wintypes.DWORD)]

    class _AclSize(ctypes.Structure):
        _fields_ = [("ace_count", wintypes.DWORD), ("used", wintypes.DWORD),
                    ("free", wintypes.DWORD)]

    _kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.HANDLE)
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.GetFileInformationByHandle.argtypes = (wintypes.HANDLE, ctypes.POINTER(_FileInfo))
    _kernel.GetFileInformationByHandle.restype = wintypes.BOOL
    _kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel.CloseHandle.restype = wintypes.BOOL
    _kernel.GetCurrentProcess.restype = wintypes.HANDLE
    _advapi.OpenProcessToken.argtypes = (wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE))
    _advapi.GetTokenInformation.argtypes = (wintypes.HANDLE, wintypes.DWORD,
                                            ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.POINTER(wintypes.DWORD))
    _advapi.GetSecurityInfo.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p,
                                        ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.POINTER(ctypes.c_void_p))
    _advapi.EqualSid.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    _advapi.EqualSid.restype = wintypes.BOOL
    _advapi.GetAclInformation.argtypes = (ctypes.c_void_p, ctypes.c_void_p,
                                          wintypes.DWORD, wintypes.DWORD)
    _advapi.GetAclInformation.restype = wintypes.BOOL
    _advapi.GetAce.argtypes = (ctypes.c_void_p, wintypes.DWORD,
                               ctypes.POINTER(ctypes.c_void_p))
    _advapi.GetAce.restype = wintypes.BOOL
    _advapi.ConvertSidToStringSidW.argtypes = (ctypes.c_void_p,
                                               ctypes.POINTER(ctypes.c_void_p))
    _advapi.ConvertSidToStringSidW.restype = wintypes.BOOL
    _kernel.LocalFree.argtypes = (ctypes.c_void_p,)

    def _win_error() -> OSError:
        return ctypes.WinError(ctypes.get_last_error())

    def _owner_is_current(handle: int) -> bool:
        token = wintypes.HANDLE()
        if not _advapi.OpenProcessToken(_kernel.GetCurrentProcess(), 0x0008,
                                        ctypes.byref(token)):
            raise _win_error()
        descriptor = ctypes.c_void_p()
        owner = ctypes.c_void_p()
        try:
            needed = wintypes.DWORD()
            _advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
            if not needed.value:
                raise _win_error()
            user = ctypes.create_string_buffer(needed.value)
            if not _advapi.GetTokenInformation(token, 1, user, needed,
                                               ctypes.byref(needed)):
                raise _win_error()
            current_sid = ctypes.cast(user, ctypes.POINTER(ctypes.c_void_p))[0]
            result = _advapi.GetSecurityInfo(handle, 1, 1, ctypes.byref(owner),
                                              None, None, None, ctypes.byref(descriptor))
            if result:
                raise ctypes.WinError(result)
            return bool(_advapi.EqualSid(owner, current_sid))
        finally:
            if descriptor:
                _kernel.LocalFree(descriptor)
            _kernel.CloseHandle(token)

    def _private_acl(handle: int) -> bool:
        descriptor = ctypes.c_void_p()
        dacl = ctypes.c_void_p()
        try:
            result = _advapi.GetSecurityInfo(handle, 1, 4, None, None,
                                              ctypes.byref(dacl), None,
                                              ctypes.byref(descriptor))
            if result:
                raise ctypes.WinError(result)
            if not dacl:
                return False
            info = _AclSize()
            if not _advapi.GetAclInformation(dacl, ctypes.byref(info),
                                              ctypes.sizeof(info), 2):
                raise _win_error()
            allowed = {"S-1-5-18", "S-1-5-32-544"}
            token = wintypes.HANDLE()
            if not _advapi.OpenProcessToken(_kernel.GetCurrentProcess(), 0x0008,
                                            ctypes.byref(token)):
                raise _win_error()
            try:
                needed = wintypes.DWORD()
                _advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(needed))
                user = ctypes.create_string_buffer(needed.value)
                if not _advapi.GetTokenInformation(token, 1, user, needed,
                                                   ctypes.byref(needed)):
                    raise _win_error()
                sid = ctypes.cast(user, ctypes.POINTER(ctypes.c_void_p))[0]
                allowed.add(_sid_text(sid))
            finally:
                _kernel.CloseHandle(token)
            for index in range(info.ace_count):
                ace = ctypes.c_void_p()
                if not _advapi.GetAce(dacl, index, ctypes.byref(ace)):
                    raise _win_error()
                kind = ctypes.c_ubyte.from_address(ace.value).value
                if kind == 1:
                    continue  # deny ACEs do not widen access
                if kind != 0 or _sid_text(ace.value + 8) not in allowed:
                    return False
            return True
        finally:
            if descriptor:
                _kernel.LocalFree(descriptor)

    def _sid_text(sid: int) -> str:
        rendered = ctypes.c_void_p()
        if not _advapi.ConvertSidToStringSidW(sid, ctypes.byref(rendered)):
            raise _win_error()
        try:
            return ctypes.wstring_at(rendered)
        finally:
            _kernel.LocalFree(rendered)

    def _handle(path: Path, access: int, creation: int, *, directory: bool = False) -> int:
        # Parent junctions are refused; the installed state root is ACL-private.
        for parent in (path, *path.parents):
            try:
                if parent.lstat().st_file_attributes & _REPARSE:
                    raise OSError("reparse point in protected path")
            except FileNotFoundError:
                continue
        handle = _kernel.CreateFileW(str(path), access, 0x7, None, creation,
                                     _OPEN_REPARSE | (_BACKUP_SEMANTICS if directory else 0),
                                     None)
        if handle == _INVALID:
            raise _win_error()
        try:
            info = _FileInfo()
            if not _kernel.GetFileInformationByHandle(handle, ctypes.byref(info)):
                raise _win_error()
            if info.attributes & _REPARSE or not _owner_is_current(handle) or not _private_acl(handle):
                raise PermissionError("unsafe owner, ACL or reparse point")
            if bool(info.attributes & 0x10) != directory:
                raise PermissionError("unexpected file type")
            return handle
        except BaseException:
            _kernel.CloseHandle(handle)
            raise


def open_private(path: Path, flags: int, mode: int = 0o600) -> int:
    """Open one regular owner-owned file without following a final symlink."""
    if os.name != "nt":
        return os.open(path, flags | os.O_NOFOLLOW, mode)
    access = (0x80000000 if flags & os.O_ACCMODE != os.O_WRONLY else 0)
    access |= 0x40000000 if flags & os.O_ACCMODE != os.O_RDONLY else 0
    creation = 1 if flags & os.O_EXCL else 4 if flags & os.O_CREAT else 3
    handle = _handle(Path(path), access, creation)
    try:
        fd = msvcrt.open_osfhandle(handle, (flags & (os.O_ACCMODE | os.O_APPEND)) | os.O_BINARY)
    except BaseException:
        _kernel.CloseHandle(handle)
        raise
    if flags & os.O_TRUNC:
        os.ftruncate(fd, 0)
    return fd


def owned(fd: int, info: os.stat_result) -> bool:
    if not stat.S_ISREG(info.st_mode):
        return False
    if os.name == "nt":
        return _owner_is_current(msvcrt.get_osfhandle(fd))
    return info.st_uid == os.getuid()


def private_mode(info: os.stat_result) -> bool:
    # Windows privacy is enforced by the installer's inherited NTFS ACL.
    return os.name == "nt" or stat.S_IMODE(info.st_mode) == 0o600


def restrict(fd: int) -> None:
    if os.name != "nt":
        os.fchmod(fd, 0o600)


def owned_directory(path: Path) -> bool:
    if os.name == "nt":
        handle = _handle(Path(path), 0x80000000, 3, directory=True)
        _kernel.CloseHandle(handle)
        return True
    info = path.stat()
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()


def lock(fd: int, *, nonblocking: bool = False) -> None:
    if os.name == "nt":
        position = os.lseek(fd, 0, os.SEEK_CUR)
        try:
            os.lseek(fd, 4096, os.SEEK_SET)  # keep the holder PID at byte 0 readable
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK if nonblocking else msvcrt.LK_LOCK, 1)
            except OSError as exc:
                if nonblocking and exc.errno in (errno.EACCES, errno.EAGAIN):
                    raise BlockingIOError(errno.EAGAIN, "file lock is held") from exc
                raise
        finally:
            os.lseek(fd, position, os.SEEK_SET)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))


def unlock(fd: int) -> None:
    if os.name == "nt":
        position = os.lseek(fd, 0, os.SEEK_CUR)
        try:
            os.lseek(fd, 4096, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.lseek(fd, position, os.SEEK_SET)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


def read_at(fd: int, size: int, offset: int) -> bytes:
    if hasattr(os, "pread"):
        return os.pread(fd, size, offset)
    position = os.lseek(fd, 0, os.SEEK_CUR)
    try:
        os.lseek(fd, offset, os.SEEK_SET)
        return os.read(fd, size)
    finally:
        os.lseek(fd, position, os.SEEK_SET)


def write_at(fd: int, data: bytes, offset: int) -> int:
    if hasattr(os, "pwrite"):
        return os.pwrite(fd, data, offset)
    position = os.lseek(fd, 0, os.SEEK_CUR)
    try:
        os.lseek(fd, offset, os.SEEK_SET)
        return os.write(fd, data)
    finally:
        os.lseek(fd, position, os.SEEK_SET)
