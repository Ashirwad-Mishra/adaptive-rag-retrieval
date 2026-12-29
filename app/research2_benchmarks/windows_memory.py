"""Windows physical-memory and process high-water measurements without extra packages."""

import ctypes
from ctypes import wintypes


class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                *[(name, ctypes.c_uint64) for name in
                  ("total", "available", "pagefile", "pagefile_free", "virtual",
                   "virtual_free", "extended_free")]]


class ProcessMemory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("page_faults", wintypes.DWORD),
                *[(name, ctypes.c_size_t) for name in
                  ("peak", "current", "peak_pool_paged", "pool_paged",
                   "peak_pool_nonpaged", "pool_nonpaged", "pagefile", "peak_pagefile")]]


def physical_memory():
    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status


def process_memory():
    stats = ProcessMemory()
    stats.length = ctypes.sizeof(stats)
    api = ctypes.windll.kernel32
    api.GetCurrentProcess.restype = wintypes.HANDLE
    get_memory = api.K32GetProcessMemoryInfo
    get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
    if not get_memory(api.GetCurrentProcess(), ctypes.byref(stats), stats.length):
        raise ctypes.WinError()
    return stats
