"""Read-only local Windows handles. Imported code is never executed.

Children use a single native name relative to the open parent, without reparse
processing. Directory enumeration and file reads use handles, never rebuilt paths.
DLL binding is lazy so POSIX imports do not depend on Windows APIs.
"""

import ctypes as c
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

U32, U16, I64, HANDLE = c.c_uint32, c.c_uint16, c.c_int64, c.c_void_p
READ_ACCESS = 0x100081  # SYNCHRONIZE | FILE_READ_ATTRIBUTES | FILE_READ_DATA/LIST_DIRECTORY
REPARSE, DIRECTORY, HIDDEN = 0x400, 0x10, 0x2


class UnicodeString(c.Structure):
    _fields_ = [("Length", U16), ("MaximumLength", U16), ("Buffer", c.c_void_p)]


class ObjectAttributes(c.Structure):
    _fields_ = [
        ("Length", U32),
        ("RootDirectory", HANDLE),
        ("ObjectName", c.POINTER(UnicodeString)),
        ("Attributes", U32),
        ("SecurityDescriptor", c.c_void_p),
        ("SecurityQualityOfService", c.c_void_p),
    ]


class IoStatus(c.Structure):
    _fields_ = [("Status", c.c_void_p), ("Information", c.c_size_t)]


class FileInfo(c.Structure):
    _fields_ = [
        ("attributes", U32),
        ("times", U32 * 6),
        ("volume", U32),
        ("size_high", U32),
        ("size_low", U32),
        ("links", U32),
        ("index_high", U32),
        ("index_low", U32),
    ]


class DirectoryInfo(c.Structure):
    _fields_ = [
        ("NextEntryOffset", U32),
        ("FileIndex", U32),
        ("CreationTime", I64),
        ("LastAccessTime", I64),
        ("LastWriteTime", I64),
        ("ChangeTime", I64),
        ("EndOfFile", I64),
        ("AllocationSize", I64),
        ("FileAttributes", U32),
        ("FileNameLength", U32),
        ("EaSize", U32),
        ("ShortNameLength", c.c_byte),
        ("ShortName", U16 * 12),
        ("FileId", I64),
        ("FileName", U16 * 1),
    ]


@dataclass(frozen=True)
class HandleInfo:
    attributes: int
    size: int
    disk: bool = True


def safe_component(name: str) -> bool:
    """No path traversal, streams, Win32 aliases, or reserved DOS device names."""
    base = name.split(".", 1)[0].upper()
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    return bool(name) and not (
        name in {".", ".."}
        or any(char in name for char in '\\/:\0<>"|?*')
        or any(ord(char) < 32 for char in name)
        or name.endswith((".", " "))
        or base in reserved
        or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]", base)
    )


class WindowsHandles:
    def __init__(self):
        if os.name != "nt":
            raise OSError("Windows filesystem APIs are unavailable")
        self.kernel = c.WinDLL("kernel32", use_last_error=True)
        self.nt = c.WinDLL("ntdll", use_last_error=True)
        definitions = [
            (
                self.kernel.CreateFileW,
                [c.c_wchar_p, U32, U32, c.c_void_p, U32, U32, HANDLE],
                HANDLE,
            ),
            (self.kernel.CloseHandle, [HANDLE], c.c_int),
            (self.kernel.GetFileType, [HANDLE], U32),
            (self.kernel.GetFileInformationByHandle, [HANDLE, c.POINTER(FileInfo)], c.c_int),
            (self.kernel.GetFinalPathNameByHandleW, [HANDLE, c.c_wchar_p, U32, U32], U32),
            (self.kernel.GetFileInformationByHandleEx, [HANDLE, c.c_int, c.c_void_p, U32], c.c_int),
            (self.kernel.ReadFile, [HANDLE, c.c_void_p, U32, c.POINTER(U32), c.c_void_p], c.c_int),
            (
                self.nt.NtCreateFile,
                [
                    c.POINTER(HANDLE),
                    U32,
                    c.POINTER(ObjectAttributes),
                    c.POINTER(IoStatus),
                    c.c_void_p,
                    U32,
                    U32,
                    U32,
                    U32,
                    c.c_void_p,
                    U32,
                ],
                c.c_int32,
            ),
            (self.nt.RtlNtStatusToDosError, [U32], U32),
        ]
        for function, args, result in definitions:
            function.argtypes, function.restype = args, result

    def info(self, handle: int) -> HandleInfo:
        data = FileInfo()
        if not self.kernel.GetFileInformationByHandle(handle, c.byref(data)):
            raise c.WinError(c.get_last_error())
        return HandleInfo(
            data.attributes,
            (data.size_high << 32) | data.size_low,
            self.kernel.GetFileType(handle) == 1,
        )

    @contextmanager
    def root(self, path: Path):
        if not path.is_absolute() or re.fullmatch(r"[A-Za-z]:", path.drive) is None:
            raise OSError("Windows imports require a local drive workspace")
        handle = self.kernel.CreateFileW(
            "\\\\?\\" + str(path), READ_ACCESS, 7, None, 3, 0x02000000 | 0x00200000, None
        )
        if handle == HANDLE(-1).value:
            raise c.WinError(c.get_last_error())
        try:
            info = self.info(handle)
            if not info.disk or not info.attributes & DIRECTORY or info.attributes & REPARSE:
                raise OSError("Workspace must be an ordinary directory")
            buffer = c.create_unicode_buffer(32768)
            size = self.kernel.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
            if (
                not size
                or size >= len(buffer)
                or Path(buffer.value.removeprefix("\\\\?\\")) != path
            ):
                raise OSError("Workspace handle does not match configured path")
            yield handle
        finally:
            self.kernel.CloseHandle(handle)

    @contextmanager
    def child(self, parent: int, name: str):
        if not safe_component(name):
            raise OSError("Unsafe Windows entry name")
        encoded = name.encode("utf-16-le", errors="surrogatepass")
        if len(encoded) > 65532:
            raise OSError("Windows entry name is too long")
        buffer = c.create_unicode_buffer(name)
        text = UnicodeString(len(encoded), len(encoded) + 2, c.cast(buffer, c.c_void_p))
        attributes = ObjectAttributes(
            c.sizeof(ObjectAttributes), parent, c.pointer(text), 0, None, None
        )
        handle, status = HANDLE(), IoStatus()
        # FILE_OPEN; FILE_SYNCHRONOUS_IO_NONALERT | FILE_OPEN_REPARSE_POINT.
        # No FILE_DIRECTORY_FILE combination; inspect the opened handle instead.
        result = self.nt.NtCreateFile(
            c.byref(handle),
            READ_ACCESS,
            c.byref(attributes),
            c.byref(status),
            None,
            0,
            7,
            1,
            0x20 | 0x00200000,
            None,
            0,
        )
        if result < 0:
            raise c.WinError(self.nt.RtlNtStatusToDosError(result & 0xFFFFFFFF))
        try:
            yield handle.value
        finally:
            self.kernel.CloseHandle(handle)

    def entries(self, handle: int) -> Iterator[tuple[str, int]]:
        first = True
        header = DirectoryInfo.FileName.offset
        while True:
            buffer = c.create_string_buffer(64 * 1024)
            if not self.kernel.GetFileInformationByHandleEx(
                handle, 11 if first else 10, buffer, len(buffer)
            ):
                error = c.get_last_error()
                if error == 18:  # ERROR_NO_MORE_FILES
                    return
                raise c.WinError(error)
            first = False
            offset = 0
            while True:
                if offset + c.sizeof(DirectoryInfo) > len(buffer):
                    raise OSError("Invalid Windows directory information")
                data = DirectoryInfo.from_buffer(buffer, offset)
                end = offset + header + data.FileNameLength
                next_offset = data.NextEntryOffset
                if (
                    data.FileNameLength % 2
                    or end > len(buffer)
                    or (
                        next_offset
                        and (
                            next_offset % 8
                            or next_offset < header + data.FileNameLength
                            or offset + next_offset >= len(buffer)
                        )
                    )
                ):
                    raise OSError("Invalid Windows directory information")
                name = buffer.raw[offset + header : end].decode("utf-16-le", errors="surrogatepass")
                if name not in {".", ".."}:
                    yield name, data.FileAttributes
                if not next_offset:
                    break
                offset += next_offset

    def read(self, handle: int, limit: int) -> bytes:
        buffer, count = c.create_string_buffer(limit), U32()
        if not self.kernel.ReadFile(handle, buffer, limit, c.byref(count), None):
            raise c.WinError(c.get_last_error())
        return buffer.raw[: count.value]
