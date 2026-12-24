"""Check open file identities and optional positions in one pinned Windows process."""

import ctypes as c
import msvcrt
import struct
from contextlib import contextmanager
from ctypes.wintypes import BOOL, DWORD, HANDLE, ULONG
from pathlib import Path


def _bind(library, name, result, *args):
    function = getattr(library, name)
    function.argtypes = args
    function.restype = result
    return function


_kernel = c.WinDLL("kernel32", use_last_error=True)
_nt = c.WinDLL("ntdll", use_last_error=True)
_ptr = c.c_void_p
_current = _bind(_kernel, "GetCurrentProcess", HANDLE)()
_open = _bind(_kernel, "OpenProcess", HANDLE, DWORD, BOOL, DWORD)
_close = _bind(_kernel, "CloseHandle", BOOL, HANDLE)
_wait = _bind(_kernel, "WaitForSingleObject", DWORD, HANDLE, DWORD)
_image = _bind(_kernel, "QueryFullProcessImageNameW", BOOL, HANDLE, DWORD, _ptr, _ptr)
_times = _bind(_kernel, "GetProcessTimes", BOOL, HANDLE, _ptr, _ptr, _ptr, _ptr)
_query = _bind(_nt, "NtQueryInformationProcess", c.c_long, HANDLE, ULONG, _ptr, ULONG, _ptr)
_duplicate = _bind(_kernel, "DuplicateHandle", BOOL, HANDLE, HANDLE, HANDLE, _ptr, DWORD, BOOL, DWORD)
_type = _bind(_kernel, "GetFileType", DWORD, HANDLE)
_path = _bind(_kernel, "GetFinalPathNameByHandleW", DWORD, HANDLE, _ptr, DWORD, DWORD)
_info = _bind(_kernel, "GetFileInformationByHandleEx", BOOL, HANDLE, DWORD, _ptr, DWORD)
_file = _bind(_nt, "NtQueryInformationFile", c.c_long, HANDLE, _ptr, _ptr, ULONG, ULONG)

_PROCESS_ACCESS = 0x400 | 0x40 | 0x100000  # QUERY_INFORMATION, DUP_HANDLE, SYNCHRONIZE
_PROCESS_HANDLE_INFORMATION = 51
_FILE_NAME_OPENED = 8
_FILE_ID_INFO = 18
_FILE_POSITION_INFORMATION = 14
_FILETIME_UNIX_EPOCH = 116444736000000000


def _check(success):
    if not success:
        raise c.WinError(c.get_last_error())


def _handles(process):
    # ProcessHandleInformation has a two-pointer header followed by
    # PROCESS_HANDLE_TABLE_ENTRY_INFO records. Refuse any other layout.
    size = 256 * 1024
    returned = ULONG()
    while size <= 8 * 1024 * 1024:
        buffer = c.create_string_buffer(size)
        status = _query(process, _PROCESS_HANDLE_INFORMATION, buffer, size, c.byref(returned))
        if status == 0:
            count = struct.unpack_from("<Q", buffer)[0]
            if not 16 + count * 40 == returned.value <= size:
                raise OSError("Incomplete handle snapshot")
            for handle, kind in struct.iter_unpack("<Q20xI8x", memoryview(buffer)[16:returned.value]):
                yield handle, kind
            return
        if status & 0xffffffff not in (0xc0000004, 0xc0000023):  # length mismatch, too small
            raise OSError("Handle snapshot unavailable")
        size = max(size * 2, returned.value)
    raise OSError("Handle snapshot too large")


def _file_type():
    # Object type indices are assigned by Windows. Find File on this boot.
    with Path(__file__).open("rb") as local:
        handle = msvcrt.get_osfhandle(local.fileno())
        for value, kind in _handles(_current):
            if value == handle:
                return kind
    raise OSError("File handle type unavailable")


def _disk_path(handle, buffer):
    c.set_last_error(0)
    kind = _type(handle)
    if kind == 0 and c.get_last_error():
        raise c.WinError(c.get_last_error())
    if kind != 1:  # FILE_TYPE_DISK only. Successful UNKNOWN is not a disk classification.
        return None
    length = _path(handle, buffer, len(buffer), _FILE_NAME_OPENED)
    if not 0 < length < len(buffer):
        raise OSError("Disk handle path unavailable")
    return Path(buffer.value.removeprefix("\\\\?\\"))


def _check_identity(handle, identity):
    # Match the actual open file against the prepared volume and 128-bit ID.
    info = c.create_string_buffer(24)
    _check(_info(handle, _FILE_ID_INFO, info, len(info)))
    if (int.from_bytes(info[:8], "little"), int.from_bytes(info[8:], "little")) != identity:
        raise OSError("File identity mismatch")


def _position(handle):
    ios = (c.c_size_t * 2)()
    offset = c.c_int64()
    status = _file(handle, ios, c.byref(offset), c.sizeof(offset), _FILE_POSITION_INFORMATION)
    if status or ios[0] or ios[1] != c.sizeof(offset) or offset.value < 0:
        raise OSError("File position unavailable")
    return offset.value


class _Reader:
    def __init__(self, process):
        self.process = process
        self.file_type = _file_type()
        self.buffer = c.create_unicode_buffer(32768)

    def alive(self):
        result = _wait(self.process, 0)
        if result == 0:  # WAIT_OBJECT_0
            return False
        if result != 258:  # WAIT_TIMEOUT
            raise c.WinError(c.get_last_error())
        return True

    def scan(self, identify, cancel, *, positions=True):
        """Return source/handle/optional offset rows, or None on any uncertainty."""
        rows = []
        try:
            for value, kind in _handles(self.process):
                if cancel.is_set():
                    return None
                if kind != self.file_type:
                    continue
                # Zero requested rights, no SAME_ACCESS or CLOSE_SOURCE. Only
                # query the local duplicate. A seek would affect the game too.
                handle = HANDLE()
                _check(_duplicate(self.process, value, _current, c.byref(handle), 0, False, 0))
                try:
                    path = _disk_path(handle, self.buffer)
                    match = identify(path) if path else None
                    if match:
                        source, identity = match
                        _check_identity(handle, identity)
                        rows.append((source, value, _position(handle) if positions else None))
                finally:
                    _check(_close(handle))
        except (OSError, ValueError):
            # A disappeared handle could have hidden a competing source.
            return None
        return rows


@contextmanager
def sampler(pid, image, started_ns):
    """Pin once. Never reopen a PID after exit or follow a recycled PID."""
    if c.sizeof(HANDLE) != 8:
        raise OSError("Music observation requires x64 Python")
    process = _open(_PROCESS_ACCESS, False, pid)
    _check(process)
    try:
        path = c.create_unicode_buffer(32768)
        size = DWORD(len(path))
        _check(_image(process, 0, path, c.byref(size)))
        times = [c.c_uint64() for _ in range(4)]
        _check(_times(process, *(c.byref(value) for value in times)))
        created_ns = (times[0].value - _FILETIME_UNIX_EPOCH) * 100
        if Path(path.value) != image or created_ns > started_ns:
            raise OSError("Attachment identity changed")
        yield _Reader(process)
    finally:
        _check(_close(process))
