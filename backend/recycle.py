"""Windows Shell recycling. A failed recycle is never retried as permanent removal."""

from __future__ import annotations

import os

import pythoncom
from win32com.server.exception import COMException
from win32com.server.policy import DesignatedWrapPolicy
from win32com.shell import shell, shellcon

from backend.paths import Context, File, key

FOFX_RECYCLEONDELETE = 0x00080000
E_ABORT = -2147467260


class _RecycleSink(DesignatedWrapPolicy):
    """Refuse a Shell fallback to non-recycled deletion. Track per-file success."""

    _com_interfaces_ = [shell.IID_IFileOperationProgressSink]
    _public_methods_ = [
        "StartOperations",
        "FinishOperations",
        "PreRenameItem",
        "PostRenameItem",
        "PreMoveItem",
        "PostMoveItem",
        "PreCopyItem",
        "PostCopyItem",
        "PreDeleteItem",
        "PostDeleteItem",
        "PreNewItem",
        "PostNewItem",
        "UpdateProgress",
        "ResetTimer",
        "PauseTimer",
        "ResumeTimer",
    ]

    def __init__(self, records: list[File], ctx: Context):
        self.records = {key(f.path): f for f in records}
        self.ctx = ctx
        self.completed = set()
        self._wrap_(self)

    def _noop(self, *args):
        pass

    StartOperations = FinishOperations = UpdateProgress = ResetTimer = PauseTimer = ResumeTimer = _noop
    PreMoveItem = PostMoveItem = PreCopyItem = PostCopyItem = _noop
    PreRenameItem = PostRenameItem = PreNewItem = PostNewItem = _noop

    def PreDeleteItem(self, flags, item):
        if self.ctx.cancel.is_set() or not flags & shellcon.TSF_DELETE_RECYCLE_IF_POSSIBLE:
            raise COMException(scode=E_ABORT, desc="Recycle operation refused")
        record = self.records.get(key(item.GetDisplayName(shellcon.SIGDN_FILESYSPATH)))
        if not record or not record.current(self.ctx.ignored):
            raise COMException(scode=E_ABORT, desc="The scanned file has changed")

    def PostDeleteItem(self, flags, item, result, destination):
        if result >= 0 and destination is not None:
            record = self.records.get(key(item.GetDisplayName(shellcon.SIGDN_FILESYSPATH)))
            if record:
                self.completed.add(record)


def recycle(records: list[File], ctx: Context) -> set[File]:
    if not records:
        return set()
    sink = _RecycleSink(records, ctx)
    try:
        operation = pythoncom.CoCreateInstance(
            shell.CLSID_FileOperation, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IFileOperation
        )
        flags = (
            shellcon.FOF_NO_UI
            | shellcon.FOF_ALLOWUNDO
            | shellcon.FOF_NORECURSION
            | shellcon.FOF_WANTNUKEWARNING
            | FOFX_RECYCLEONDELETE
        )
        operation.SetOperationFlags(flags)
        handler = pythoncom.WrapObject(sink, shell.IID_IFileOperationProgressSink)
        cookie = operation.Advise(handler)
        try:
            for record in records:
                if ctx.cancel.is_set():
                    return set()
                try:
                    item = shell.SHCreateItemFromParsingName(record.path, None, shell.IID_IShellItem)
                    operation.DeleteItem(item, None)
                except (OSError, pythoncom.com_error):
                    continue
            operation.PerformOperations()
        finally:
            operation.Unadvise(cookie)
    except (OSError, pythoncom.com_error):
        # Some entries may have succeeded before the operation was aborted.
        pass
    return {f for f in sink.completed if not os.path.lexists(f.path)}
