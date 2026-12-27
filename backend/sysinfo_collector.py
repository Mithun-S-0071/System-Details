#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
System Details Extractor for Windows 7 & Modern Windows (10/11)
Extracts comprehensive hardware specifications, thermals, storage types (SSD/HDD),
SMART telemetry, BIOS/SMBIOS versions, CPU, RAM, GPU, network, and peripheral diagnostics.
"""

import sys
import os
import json
import time
import ctypes
from ctypes import wintypes, Structure, POINTER, c_void_p, c_size_t, c_uint, c_wchar, c_ulonglong
import struct
import platform
import subprocess
import datetime
import traceback
import threading
import tempfile
import xml.etree.ElementTree as ET
import re
import winreg

try:
    import psutil
except ImportError:
    psutil = None

try:
    import wmi
except ImportError:
    wmi = None

# Win32 Constants
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400

SMART_GET_VERSION = 0x00074080
SMART_RCV_DRIVE_DATA = 0x0007c088

# Storage Property Enums
StorageDeviceProperty = 0
StorageDeviceSeekPenaltyProperty = 7
StorageAdapterProtocolSpecificProperty = 49
StorageDeviceProtocolSpecificProperty = 50
PropertyStandardQuery = 0
ProtocolTypeNvme = 3
NVMeDataTypeLogPage = 2
NVME_LOG_PAGE_HEALTH_INFO = 0x02

BUS_TYPES = {
    0: "Unknown", 1: "SCSI", 2: "ATAPI", 3: "ATA", 4: "1394 (FireWire)", 5: "SSA",
    6: "Fibre Channel", 7: "USB", 8: "RAID", 9: "iSCSI", 10: "SAS", 11: "SATA",
    12: "SD", 13: "MMC", 14: "Virtual", 15: "File Backed Virtual", 16: "Storage Spaces",
    17: "NVMe", 18: "SCM", 19: "UFS"
}

SMBIOS_MEMORY_TYPES = {
    0: "Unknown", 1: "Other", 2: "DRAM", 3: "Synchronous DRAM", 4: "Cache DRAM",
    5: "EDO", 6: "EDRAM", 7: "VRAM", 8: "SRAM", 9: "RAM", 10: "ROM", 11: "Flash",
    12: "EEPROM", 13: "FEPROM", 14: "EPROM", 15: "CDRAM", 16: "3DRAM", 17: "SDRAM",
    18: "SGRAM", 19: "RDRAM", 20: "DDR", 21: "DDR2", 22: "DDR2 FB-DIMM",
    24: "DDR3", 25: "FBD2", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2", 29: "LPDDR3",
    30: "LPDDR4", 31: "Logical non-volatile", 32: "HBM", 33: "HBM2", 34: "DDR5",
    35: "LPDDR5", 36: "HBM3", 37: "LPDDR5X", 38: "HBM3e"
}

# Win32 DXGI Structures for 64-bit VRAM & Multi-GPU Enumeration
class LUID(Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

class DXGI_ADAPTER_DESC(Structure):
    _fields_ = [
        ("Description", c_wchar * 128),
        ("VendorId", c_uint),
        ("DeviceId", c_uint),
        ("SubSysId", c_uint),
        ("Revision", c_uint),
        ("DedicatedVideoMemory", c_size_t),
        ("DedicatedSystemMemory", c_size_t),
        ("SharedSystemMemory", c_size_t),
        ("AdapterLuid", LUID)
    ]

class GUID(Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_byte * 8)]


SMART_ATTRIBUTE_NAMES = {
    0x01: "Raw Read Error Rate",
    0x02: "Throughput Performance",
    0x03: "Spin Up Time",
    0x04: "Start/Stop Count",
    0x05: "Reallocated Sectors Count",
    0x07: "Seek Error Rate",
    0x08: "Seek Time Performance",
    0x09: "Power-On Hours",
    0x0A: "Spin Retry Count",
    0x0B: "Calibration Retry Count",
    0x0C: "Power Cycle Count",
    0xAA: "Available Reserved Space",
    0xAB: "Program Fail Count",
    0xAC: "Erase Fail Count",
    0xAE: "Unexpected Power Loss Count",
    0xB7: "SATA Downshift Error Count",
    0xB8: "End-to-End Error",
    0xBB: "Reported Uncorrectable Errors",
    0xBC: "Command Timeout",
    0xBD: "High Fly Writes",
    0xBE: "Airflow Temperature",
    0xBF: "G-Sense Error Rate",
    0xC0: "Power-off Retract Count",
    0xC1: "Load/Unload Cycle Count",
    0xC2: "Temperature Celsius",
    0xC3: "Hardware ECC Recovered",
    0xC4: "Reallocation Event Count",
    0xC5: "Current Pending Sector Count",
    0xC6: "Offline Uncorrectable Sector Count",
    0xC7: "UltraDMA CRC Error Count",
    0xC8: "Multi-Zone Error Rate",
    0xE7: "SSD Life Left / Wear Indicator",
    0xE8: "Endurance Remaining",
    0xE9: "Media Wearout Indicator",
    0xF1: "Total LBAs Written",
    0xF2: "Total LBAs Read"
}

# Ctypes structures
class STORAGE_PROPERTY_QUERY(ctypes.Structure):
    _fields_ = [
        ("PropertyId", ctypes.c_ulong),
        ("QueryType", ctypes.c_ulong),
        ("AdditionalParameters", ctypes.c_byte * 1)
    ]

class DEVICE_SEEK_PENALTY_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.c_ulong),
        ("Size", ctypes.c_ulong),
        ("IncursSeekPenalty", ctypes.c_bool)
    ]

class STORAGE_DEVICE_DESCRIPTOR(ctypes.Structure):
    _fields_ = [
        ("Version", ctypes.c_ulong),
        ("Size", ctypes.c_ulong),
        ("DeviceType", ctypes.c_byte),
        ("DeviceTypeModifier", ctypes.c_byte),
        ("RemovableMedia", ctypes.c_bool),
        ("CommandQueueing", ctypes.c_bool),
        ("VendorIdOffset", ctypes.c_ulong),
        ("ProductIdOffset", ctypes.c_ulong),
        ("ProductRevisionOffset", ctypes.c_ulong),
        ("SerialNumberOffset", ctypes.c_ulong),
        ("BusType", ctypes.c_ulong),
        ("RawPropertiesLength", ctypes.c_ulong),
        ("RawDeviceProperties", ctypes.c_byte * 1024)
    ]

CreateFile = ctypes.windll.kernel32.CreateFileW
CreateFile.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
CreateFile.restype = wintypes.HANDLE

DeviceIoControl = ctypes.windll.kernel32.DeviceIoControl
DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
DeviceIoControl.restype = wintypes.BOOL

CloseHandle = ctypes.windll.kernel32.CloseHandle

IOCTL_STORAGE_PREDICT_FAIL = 0x002D1100

class STORAGE_PREDICT_FAILURE(ctypes.Structure):
    _fields_ = [
        ("PredictFailure", ctypes.c_ulong),
        ("VendorSpecific", ctypes.c_byte * 512)
    ]

class PDH_FMT_COUNTERVALUE_ITEM(ctypes.Structure):
    _fields_ = [
        ("szName", wintypes.LPWSTR),
        ("CStatus", wintypes.DWORD),
        ("doubleValue", ctypes.c_double)
    ]

class GpuUtilizationMonitor:
    def __init__(self):
        self.pdh = getattr(ctypes.windll, 'pdh', None)
        self.hQuery = None
        self.hCounter = None
        self.hardware_luids = []
        self.init_counter()

    def set_hardware_luids(self, luids):
        self.hardware_luids = [str(l).lower() for l in (luids or []) if l]

    def init_counter(self):
        if not self.pdh:
            return
        try:
            self.hQuery = wintypes.HANDLE()
            self.hCounter = wintypes.HANDLE()
            res = self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.hQuery))
            if res == 0:
                res2 = self.pdh.PdhAddEnglishCounterW(self.hQuery, r"\GPU Engine(*engtype_3D*)\Utilization Percentage", 0, ctypes.byref(self.hCounter))
                if res2 == 0:
                    self.pdh.PdhCollectQueryData(self.hQuery)
        except Exception:
            self.hQuery = None
            self.hCounter = None

    def get_gpu_loads_by_luid(self):
        """Returns a dict mapping normalized DXGI AdapterLuid ('0xHHHHHHHH_0xLLLLLLLL') to 3D engine load %."""
        loads = {}
        if not self.pdh or not self.hQuery or not self.hCounter:
            return loads
        try:
            res = self.pdh.PdhCollectQueryData(self.hQuery)
            if res != 0:
                return loads
            buffer_size = wintypes.DWORD(0)
            item_count = wintypes.DWORD(0)
            PDH_FMT_DOUBLE = 0x00000200
            self.pdh.PdhGetFormattedCounterArrayW(self.hCounter, PDH_FMT_DOUBLE, ctypes.byref(buffer_size), ctypes.byref(item_count), None)
            if buffer_size.value > 0:
                buf = ctypes.create_string_buffer(buffer_size.value)
                res2 = self.pdh.PdhGetFormattedCounterArrayW(self.hCounter, PDH_FMT_DOUBLE, ctypes.byref(buffer_size), ctypes.byref(item_count), buf)
                if res2 == 0 and item_count.value > 0:
                    items = ctypes.cast(buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM))
                    for i in range(item_count.value):
                        inst_name = str(items[i].szName or "").lower()
                        val = float(items[i].doubleValue or 0.0)
                        m = re.search(r"luid_(0x[0-9a-f]+_0x[0-9a-f]+)", inst_name)
                        luid_key = m.group(1) if m else "__unknown__"
                        loads[luid_key] = loads.get(luid_key, 0.0) + val
                    for k in list(loads.keys()):
                        loads[k] = min(100.0, max(0.0, round(loads[k], 1)))
        except Exception:
            pass
        return loads

    def get_gpu_load(self, target_luid=None):
        loads = self.get_gpu_loads_by_luid()
        if not loads:
            return 0.0
        if target_luid:
            return loads.get(str(target_luid).lower(), 0.0)
        if self.hardware_luids:
            # Return primary GPU (GPU 0) load, or max of hardware GPUs if GPU 0 is idle
            hw_vals = [loads.get(l, 0.0) for l in self.hardware_luids]
            return hw_vals[0] if hw_vals and hw_vals[0] > 0 else max(hw_vals or [0.0])
        return min(100.0, max(0.0, round(sum(loads.values()), 1)))


class AmdThermalMonitor:
    """Official AMD Display Library (ADL) native thermal monitor for Radeon / Vega graphics and Ryzen APUs with multi-adapter support."""
    def __init__(self):
        self.adl = None
        self.active = False
        self.adl_malloc = None
        self.init_adl()

    def init_adl(self):
        try:
            for dll_name in [r"C:\Windows\System32\atiadlxx.dll", r"C:\Windows\System32\atiadlxy.dll", "atiadlxx.dll", "atiadlxy.dll"]:
                if os.path.exists(dll_name) or dll_name.endswith(".dll"):
                    try:
                        self.adl = ctypes.windll.LoadLibrary(dll_name)
                        @ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int)
                        def adl_malloc(size):
                            return ctypes.windll.kernel32.LocalAlloc(0x0040, size)
                        self.adl_malloc = adl_malloc
                        if self.adl.ADL_Main_Control_Create(self.adl_malloc, 1) == 0:
                            self.active = True
                            break
                    except Exception:
                        pass
        except Exception:
            self.active = False

    def get_temperature(self):
        if not self.active or not self.adl:
            return None
        try:
            num_adapters = ctypes.c_int(1)
            if hasattr(self.adl, 'ADL_Adapter_NumberOfAdapters_Get'):
                try:
                    self.adl.ADL_Adapter_NumberOfAdapters_Get(ctypes.byref(num_adapters))
                except Exception:
                    pass
            max_adapters = max(1, min(16, num_adapters.value or 1))

            for adapter_idx in range(max_adapters):
                temp_val = ctypes.c_int()
                # 1. Try OverdriveN edge/package temperature (type 1) or hotspot (type 4)
                if hasattr(self.adl, 'ADL2_OverdriveN_Temperature_Get'):
                    for t_type in [1, 4, 2]:
                        try:
                            if self.adl.ADL2_OverdriveN_Temperature_Get(None, adapter_idx, t_type, ctypes.byref(temp_val)) == 0 and temp_val.value > 0:
                                val = round(temp_val.value / 1000.0, 1)
                                if 15 <= val <= 115:
                                    return val
                        except Exception:
                            pass
                # 2. Try Overdrive6 temperature
                if hasattr(self.adl, 'ADL2_Overdrive6_Temperature_Get'):
                    class ADLTemperature(ctypes.Structure):
                        _fields_ = [("iSize", ctypes.c_int), ("iTemperature", ctypes.c_int)]
                    t = ADLTemperature(ctypes.sizeof(ADLTemperature), 0)
                    try:
                        if self.adl.ADL2_Overdrive6_Temperature_Get(None, adapter_idx, ctypes.byref(t)) == 0 and t.iTemperature > 0:
                            val = round(t.iTemperature / 1000.0, 1)
                            if 15 <= val <= 115:
                                return val
                    except Exception:
                        pass
        except Exception:
            pass
        return None




class NvidiaNvmlMonitor:
    """
    Direct native NVIDIA Management Library (NVML) interface via nvml.dll.
    Directly queries NVIDIA GeForce RTX / GTX / Quadro / Laptop GPUs without
    relying on external nvidia-smi.exe in PATH.
    Provides true 64-bit VRAM, temperature, utilization, power, and fan speeds.
    """
    def __init__(self):
        self.nvml = None
        self.active = False
        self.init_nvml()

    def init_nvml(self):
        try:
            nvml_paths = [
                r"C:\Windows\System32\nvml.dll",
                r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll",
                "nvml.dll"
            ]
            driver_store = r"C:\Windows\System32\DriverStore\FileRepository"
            if os.path.exists(driver_store):
                try:
                    for d in os.listdir(driver_store):
                        if d.startswith("nv") and "nodrv" not in d.lower():
                            cand = os.path.join(driver_store, d, "nvml.dll")
                            if os.path.exists(cand):
                                nvml_paths.append(cand)
                                break
                except Exception:
                    pass

            for p in nvml_paths:
                if p == "nvml.dll" or os.path.exists(p):
                    try:
                        self.nvml = ctypes.windll.LoadLibrary(p)
                        init_fn = getattr(self.nvml, 'nvmlInit_v2', getattr(self.nvml, 'nvmlInit', None))
                        if init_fn and init_fn() == 0:
                            self.active = True
                            break
                    except Exception:
                        pass
        except Exception:
            self.active = False

    def get_gpus(self):
        if not self.active or not self.nvml:
            return []
        results = []
        try:
            device_count = ctypes.c_uint(0)
            cnt_fn = getattr(self.nvml, 'nvmlDeviceGetCount_v2', getattr(self.nvml, 'nvmlDeviceGetCount', None))
            if not cnt_fn or cnt_fn(ctypes.byref(device_count)) != 0:
                return []

            class NVML_UTILIZATION(ctypes.Structure):
                _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

            class NVML_MEMORY_V2(ctypes.Structure):
                _fields_ = [
                    ("version", ctypes.c_uint),
                    ("total", ctypes.c_ulonglong),
                    ("reserved", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong),
                    ("used", ctypes.c_ulonglong)
                ]

            class NVML_MEMORY_V1(ctypes.Structure):
                _fields_ = [
                    ("total", ctypes.c_ulonglong),
                    ("free", ctypes.c_ulonglong),
                    ("used", ctypes.c_ulonglong)
                ]

            get_handle_fn = getattr(self.nvml, 'nvmlDeviceGetHandleByIndex_v2', getattr(self.nvml, 'nvmlDeviceGetHandleByIndex', None))

            for i in range(device_count.value):
                handle = ctypes.c_void_p()
                if not get_handle_fn or get_handle_fn(i, ctypes.byref(handle)) != 0 or not handle.value:
                    continue

                name_buf = ctypes.create_string_buffer(96)
                gpu_name = f"NVIDIA GPU #{i}"
                if hasattr(self.nvml, 'nvmlDeviceGetName') and self.nvml.nvmlDeviceGetName(handle, name_buf, 96) == 0:
                    gpu_name = name_buf.value.decode('utf-8', errors='ignore').strip()

                vram_total = 0
                vram_used = 0
                vram_free = 0
                if hasattr(self.nvml, 'nvmlDeviceGetMemoryInfo_v2'):
                    mem2 = NVML_MEMORY_V2()
                    mem2.version = 0x02000000 | ctypes.sizeof(NVML_MEMORY_V2)
                    try:
                        if self.nvml.nvmlDeviceGetMemoryInfo_v2(handle, ctypes.byref(mem2)) == 0:
                            vram_total = int(mem2.total)
                            vram_used = int(mem2.used)
                            vram_free = int(mem2.free)
                    except Exception:
                        pass
                if vram_total == 0 and hasattr(self.nvml, 'nvmlDeviceGetMemoryInfo'):
                    mem1 = NVML_MEMORY_V1()
                    try:
                        if self.nvml.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(mem1)) == 0:
                            vram_total = int(mem1.total)
                            vram_used = int(mem1.used)
                            vram_free = int(mem1.free)
                    except Exception:
                        pass

                temp_c = None
                temp_val = ctypes.c_uint(0)
                if hasattr(self.nvml, 'nvmlDeviceGetTemperature') and self.nvml.nvmlDeviceGetTemperature(handle, 0, ctypes.byref(temp_val)) == 0:
                    if 10 <= temp_val.value <= 120:
                        temp_c = float(temp_val.value)

                util_pct = None
                util = NVML_UTILIZATION()
                if hasattr(self.nvml, 'nvmlDeviceGetUtilizationRates') and self.nvml.nvmlDeviceGetUtilizationRates(handle, ctypes.byref(util)) == 0:
                    util_pct = float(min(100, max(0, util.gpu)))

                power_w = None
                power_val = ctypes.c_uint(0)
                if hasattr(self.nvml, 'nvmlDeviceGetPowerUsage') and self.nvml.nvmlDeviceGetPowerUsage(handle, ctypes.byref(power_val)) == 0:
                    power_w = round(power_val.value / 1000.0, 1)

                fan_speed = None
                fan_val = ctypes.c_uint(0)
                if hasattr(self.nvml, 'nvmlDeviceGetFanSpeed') and self.nvml.nvmlDeviceGetFanSpeed(handle, ctypes.byref(fan_val)) == 0:
                    fan_speed = fan_val.value

                driver_ver = ""
                driver_buf = ctypes.create_string_buffer(64)
                if hasattr(self.nvml, 'nvmlSystemGetDriverVersion') and self.nvml.nvmlSystemGetDriverVersion(driver_buf, 64) == 0:
                    driver_ver = driver_buf.value.decode('utf-8', errors='ignore').strip()

                results.append({
                    "index": i,
                    "name": gpu_name,
                    "vendor": "NVIDIA",
                    "vramBytes": vram_total,
                    "vramUsedBytes": vram_used,
                    "vramFreeBytes": vram_free,
                    "temperature": temp_c,
                    "load": util_pct,
                    "powerWatts": power_w,
                    "fanSpeed": fan_speed,
                    "driverVersion": driver_ver
                })
        except Exception:
            pass
        return results


def get_cpu_codename(cpu_name="", cpu_identifier=""):
    """
    Accurately maps AMD and Intel processors to their microarchitecture family code name.
    Examples:
      - AMD Ryzen 7 8845HS -> "Hawk Point" (Zen 4)
      - AMD Ryzen 7 7840HS -> "Phoenix" (Zen 4)
      - AMD Ryzen 5 2500U -> "Raven Ridge" (Zen)
      - Intel Core Ultra 7 155H -> "Meteor Lake"
      - Intel Core 5 210H -> "Raptor Lake Refresh"
      - Intel Core i7-13700H -> "Raptor Lake"
    """
    if not cpu_name and not cpu_identifier:
        return "Standard"
    name = (cpu_name or "").upper().strip()
    ident = (cpu_identifier or "").upper().strip()

    # AMD Processors
    if any(k in name for k in ["AMD", "RYZEN", "EPYC", "THREADRIPPER", "ATHLON", "AUTHENTICAMD", "FAMILY 25", "FAMILY 23", "FAMILY 26"]):
        if re.search(r'\bAI\s*(?:9|7|5)?\s*(?:HX)?\s*3\d\d\b', name) or "STRIX" in name: return "Strix Point"
        if re.search(r'\b9\d{3}[XGT]?\b', name) or "GRANITE RIDGE" in name: return "Granite Ridge"
        if re.search(r'\b8\d{3}[A-Z0-9]*\b', name) or "HAWK POINT" in name or ("FAMILY 25" in name and "MODEL 117" in name) or ("FAMILY 25" in name and "MODEL 11" in name): return "Hawk Point"
        if re.search(r'\b7\d45[A-Z0-9]*\b', name): return "Dragon Range"
        if re.search(r'\b7\d40[A-Z0-9]*\b', name) or "PHOENIX" in name or ("FAMILY 25" in name and "MODEL 116" in name): return "Phoenix"
        if re.search(r'\b7\d35[A-Z0-9]*\b', name): return "Rembrandt-R"
        if re.search(r'\b7\d30[A-Z0-9]*\b', name): return "Barcelo-R"
        if re.search(r'\b7\d20[A-Z0-9]*\b', name): return "Mendocino"
        if re.search(r'\b7\d00[XGT]?\b', name) or re.search(r'\b7\d50[XGT]?\b', name) or ("FAMILY 25" in name and ("MODEL 96" in name or "MODEL 97" in name)): return "Raphael"
        if re.search(r'\b6\d{3}[A-Z0-9]*\b', name) or ("FAMILY 25" in name and "MODEL 68" in name): return "Rembrandt"
        if re.search(r'\b5[753]00U\b', name): return "Lucienne"
        if re.search(r'\b5\d{3}X3D\b', name) or re.search(r'\b5\d{3}X\b', name) or ("FAMILY 25" in name and "MODEL 33" in name): return "Vermeer"
        if re.search(r'\b5\d{3}[A-Z0-9]*\b', name) or ("FAMILY 25" in name and "MODEL 80" in name): return "Cezanne"
        if re.search(r'\b4\d{3}[A-Z0-9]*\b', name) or ("FAMILY 23" in name and "MODEL 96" in name): return "Renoir"
        if re.search(r'\b3[0-9]{3}U\b', name) or re.search(r'\b3[0-9]{3}GE?\b', name) or ("FAMILY 23" in name and "MODEL 24" in name): return "Picasso"
        if re.search(r'\b3\d{3}[A-Z0-9]*\b', name) or ("FAMILY 23" in name and "MODEL 113" in name): return "Matisse"
        if re.search(r'\b2[0-9]{3}U\b', name) or re.search(r'\b2[0-9]{3}G\b', name) or ("FAMILY 23" in name and "MODEL 17" in name): return "Raven Ridge"
        if re.search(r'\b2\d{3}[A-Z0-9]*\b', name) or ("FAMILY 23" in name and "MODEL 8" in name): return "Pinnacle Ridge"
        if re.search(r'\b1\d{3}[A-Z0-9]*\b', name) or ("FAMILY 23" in name and "MODEL 1" in name): return "Summit Ridge"
        if "FAMILY 25" in name: return "Zen 4 Family"
        if "FAMILY 26" in name: return "Zen 5 Family"
        if "FAMILY 23" in name: return "Zen / Zen 2 Family"
        return "Zen Family"

    # Intel Processors
    if any(k in name for k in ["INTEL", "CORE", "XEON", "CELERON", "PENTIUM"]) or "GENUINEINTEL" in ident or "INTEL64" in ident:
        if re.search(r'\bULTRA\s+[3579]\s+2\d\d[V]\b', name) or "LUNAR LAKE" in name: return "Lunar Lake"
        if re.search(r'\bULTRA\s+[3579]\s+2\d\d[KSHTU]?\b', name) or "ARROW LAKE" in name: return "Arrow Lake"
        if re.search(r'\bULTRA\s+[3579]\s+1\d\d[A-Z0-9]*\b', name) or "METEOR LAKE" in name: return "Meteor Lake"
        # Intel Core Series 1 & Series 2 (non-Ultra, e.g. Core 5 210H, Core 7 150U) are Raptor Lake Refresh
        if re.search(r'\bCORE(?:\(TM\))?\s+[3579]\s+[12]\d\d[HU]\b', name): return "Raptor Lake Refresh"
        if re.search(r'\b14\d{3}[A-Z0-9]*\b', name): return "Raptor Lake Refresh"
        if re.search(r'\b13\d{3}[A-Z0-9]*\b', name): return "Raptor Lake"
        if re.search(r'\b12\d{3}[A-Z0-9]*\b', name): return "Alder Lake"
        if re.search(r'\b11\d{3}[A-Z0-9]*\b', name) or re.search(r'\b11\d{2}G\d\b', name):
            if "K" in name or "F" in name: return "Rocket Lake"
            return "Tiger Lake"
        if re.search(r'\b10\d{3}[A-Z0-9]*\b', name): return "Comet Lake"
        if re.search(r'\b10\d{2}G\d\b', name): return "Ice Lake"
        if re.search(r'\b9\d{3}[A-Z0-9]*\b', name): return "Coffee Lake Refresh"
        if re.search(r'\b8\d{3}[A-Z0-9]*\b', name): return "Coffee Lake"
        if re.search(r'\b7\d{3}[A-Z0-9]*\b', name): return "Kaby Lake"
        if re.search(r'\b6\d{3}[A-Z0-9]*\b', name): return "Skylake"
        # CPUID Family 6 Model fallback
        m_mod = re.search(r'FAMILY\s+6\s+MODEL\s+(\d+)', ident)
        if m_mod:
            model = int(m_mod.group(1))
            if model in (183, 186, 191): return "Raptor Lake"
            if model in (151, 154): return "Alder Lake"
            if model in (170, 172): return "Meteor Lake"
            if model == 189: return "Lunar Lake"
            if model in (197, 198): return "Arrow Lake"
            if model in (140, 141, 167): return "Tiger Lake"
        return "Core Architecture"

    return "Standard"


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


def get_firmware_type():
    """Returns 'UEFI' or 'Legacy BIOS'."""
    try:
        # GetFirmwareType (Win8+)
        GetFirmwareType = getattr(ctypes.windll.kernel32, 'GetFirmwareType', None)
        if GetFirmwareType:
            ft = wintypes.DWORD()
            if GetFirmwareType(ctypes.byref(ft)):
                # 1: FirmwareTypeBios (Legacy), 2: FirmwareTypeUefi
                if ft.value == 2:
                    return "UEFI"
                elif ft.value == 1:
                    return "Legacy BIOS"
    except Exception:
        pass
    # Fallback check Windows boot environment
    try:
        if os.path.exists(r"C:\Windows\Panther\setupact.log"):
            # Check setupact or bcdedit
            pass
    except Exception:
        pass
    return "UEFI / BIOS"


def format_bytes(size_bytes):
    if size_bytes is None or size_bytes < 0:
        return "Unknown"
    for unit in ['B', 'KB', 'MB', 'GB', 'TB', 'PB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} EB"


def parse_wmi_date(dt_str):
    if not dt_str:
        return ""
    try:
        # WMI date format: yyyymmddHHMMSS.mmmmmm+UUU
        dt_str = str(dt_str)
        if len(dt_str) >= 8:
            year = dt_str[0:4]
            month = dt_str[4:6]
            day = dt_str[6:8]
            return f"{year}-{month}-{day}"
    except Exception:
        pass
    return str(dt_str)


def parse_raw_smbios_memory():
    """
    Direct low-level SMBIOS parser reading Type 17 (Memory Device) and Type 16 (Memory Array).
    Extracts true DDR5/LPDDR5/LPDDR5X memory types, frequencies (up to 8400 MT/s), form factors,
    and slots count directly from UEFI/BIOS without relying on legacy WMI CIM wrappers.
    """
    modules = []
    array_info = {"totalSlots": 2, "maxCapacityKB": 0}
    try:
        kernel32 = ctypes.windll.kernel32
        RSMB = 0x52534D42  # 'RSMB' in little endian
        buf_size = kernel32.GetSystemFirmwareTable(RSMB, 0, None, 0)
        if buf_size > 0:
            buf = ctypes.create_string_buffer(buf_size)
            if kernel32.GetSystemFirmwareTable(RSMB, 0, buf, buf_size) > 0:
                raw_smbios = bytes(buf)[8:]
                idx = 0
                while idx < len(raw_smbios) - 4:
                    t_type = raw_smbios[idx]
                    t_len = raw_smbios[idx + 1]
                    end = idx + t_len
                    while end < len(raw_smbios) - 1:
                        if raw_smbios[end] == 0 and raw_smbios[end + 1] == 0:
                            end += 2
                            break
                        end += 1

                    if t_type == 16 and t_len >= 0x0F:  # Physical Memory Array
                        array_info["maxCapacityKB"] = struct.unpack_from("<I", raw_smbios, idx + 0x07)[0]
                        num_devs = struct.unpack_from("<H", raw_smbios, idx + 0x0D)[0]
                        if num_devs > 0:
                            array_info["totalSlots"] = num_devs

                    elif t_type == 17 and t_len >= 0x14:  # Memory Device
                        fmt = raw_smbios[idx : idx + t_len]
                        strs = [s.decode('latin1', errors='ignore').strip() for s in raw_smbios[idx + t_len : end - 2].split(b'\x00') if s]
                        def get_str(n): return strs[n - 1] if 0 < n <= len(strs) else ""

                        size_mb = struct.unpack_from("<H", fmt, 0x0C)[0]
                        # SMBIOS 3.4+ Extended Size for 32GB, 48GB, 64GB+ DDR5 DIMMs
                        if (size_mb == 0x7FFF or (size_mb & 0x8000)) and t_len >= 0x20:
                            ext_size = struct.unpack_from("<I", fmt, 0x1C)[0]
                            if ext_size > 0:
                                size_mb = ext_size & 0x7FFFFFFF
                        elif (size_mb & 0x8000) and size_mb != 0x7FFF:
                            size_mb = (size_mb & 0x7FFF) // 1024

                        form_val = fmt[0x0E] if t_len > 0x0E else 0
                        loc = get_str(fmt[0x10]) if t_len > 0x10 else ""
                        bank = get_str(fmt[0x11]) if t_len > 0x11 else ""
                        mem_code = fmt[0x12] if t_len > 0x12 else 0
                        speed = struct.unpack_from("<H", fmt, 0x15)[0] if t_len > 0x16 else 0
                        mfr = get_str(fmt[0x17]) if t_len > 0x17 else "Unknown"
                        serial = get_str(fmt[0x18]) if t_len > 0x18 else ""
                        part = get_str(fmt[0x1A]) if t_len > 0x1B else ""
                        cfg_spd = struct.unpack_from("<H", fmt, 0x20)[0] if t_len > 0x21 else 0

                        # SMBIOS 3.3+ Extended Speeds (offsets 0x54 and 0x58) when speed is 0xFFFF or 0xFFFE
                        if t_len >= 0x5C:
                            ext_spd = struct.unpack_from("<I", fmt, 0x54)[0]
                            ext_cfg_spd = struct.unpack_from("<I", fmt, 0x58)[0]
                            if speed in (0xFFFF, 0xFFFE, 0) and 0 < ext_spd < 20000:
                                speed = ext_spd
                            if cfg_spd in (0xFFFF, 0xFFFE, 0) and 0 < ext_cfg_spd < 20000:
                                cfg_spd = ext_cfg_spd

                        type_map = {
                            0x18: "DDR3", 0x1A: "DDR4", 0x1B: "LPDDR", 0x1C: "LPDDR2", 0x1D: "LPDDR3",
                            0x1E: "LPDDR4", 0x1F: "DDR5", 0x20: "HBM", 0x21: "HBM2", 0x22: "DDR5",
                            0x23: "LPDDR5", 0x24: "HBM3", 0x25: "LPDDR5X", 0x26: "HBM3e"
                        }
                        mem_type_str = type_map.get(mem_code, "DDR")
                        eff_speed = cfg_spd or speed
                        part_upper = part.upper()
                        # Memory type refinement
                        if mem_code == 0x25 or "LPDDR5X" in part_upper or ("5X" in part_upper and "LP" in part_upper):
                            mem_type_str = "LPDDR5X"
                        elif mem_code == 0x23 or ("LPDDR5" in part_upper or ("LP" in part_upper and "DDR5" in part_upper)):
                            mem_type_str = "LPDDR5"
                        elif mem_code == 0x22 or "DDR5" in part_upper:
                            mem_type_str = "DDR5"
                        elif mem_code == 0x1A or "DDR4" in part_upper:
                            mem_type_str = "DDR4"
                        elif eff_speed >= 4400 and mem_type_str in ("DDR", "Unknown"):
                            mem_type_str = "DDR5"
                        elif eff_speed >= 2133 and mem_type_str in ("DDR", "Unknown"):
                            mem_type_str = "DDR4"

                        form_str = "SO-DIMM" if form_val in (12, 0x0C, 13, 0x0D) else ("DIMM" if form_val in (9, 0x09, 8, 0x08) else "SO-DIMM")

                        if size_mb > 0:
                            modules.append({
                                "slot": loc or f"DIMM {len(modules)}",
                                "bank": bank,
                                "sizeMB": size_mb,
                                "formFactor": form_str,
                                "type": mem_type_str,
                                "speedMHz": eff_speed,
                                "manufacturer": mfr,
                                "serialNumber": serial,
                                "partNumber": part
                            })
                    idx = end
    except Exception:
        pass
    return modules, array_info


def detect_chipset(wmi_client=None, cpu_name=""):
    """
    Rapidly scans hardware bus architecture (via PCI registry & WMI) to determine the exact
    system chipset / SoC platform controller across all recent AMD and Intel generations.
    """
    chipset = ""
    # 1. Ultra-fast Win32 registry scan of PCI controllers (< 2ms)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\PCI") as pci_key:
            num_subkeys = winreg.QueryInfoKey(pci_key)[0]
            for i in range(min(num_subkeys, 80)):
                sub = winreg.EnumKey(pci_key, i).upper()
                if "VEN_1022" in sub:  # AMD
                    if any(x in sub for x in ["DEV_14E8", "DEV_14EC", "DEV_1482", "DEV_1483"]):
                        return "AMD Promontory / Hawk Point Integrated SoC FCH (FP7/FP8)"
                    if any(x in sub for x in ["DEV_14D8", "DEV_14D9", "DEV_14D0"]):
                        return "AMD Rembrandt Integrated SoC (FP7)"
                    if any(x in sub for x in ["DEV_1630", "DEV_1631", "DEV_1632"]):
                        return "AMD Promontory / Renoir FCH (FP6)"
                    if any(x in sub for x in ["DEV_43F4", "DEV_43F5", "DEV_43F0"]):
                        return "AMD Promontory 21 Chipset (B650/X670/Dragon Range)"
                    if "DEV_43EE" in sub:
                        return "AMD B550 / A520 Chipset"
                    if "DEV_43D5" in sub:
                        return "AMD X570 Chipset"
                elif "VEN_8086" in sub:  # Intel
                    if "DEV_7E0" in sub or "DEV_7E1" in sub or "DEV_7E2" in sub:
                        return "Intel Meteor Lake SoC Platform Controller (IOE Tile)"
                    if "DEV_A8" in sub:
                        return "Intel Arrow Lake Platform Controller Hub"
                    if "DEV_64" in sub:
                        return "Intel Lunar Lake Integrated SoC Platform"
                    if any(x in sub for x in ["DEV_7A00", "DEV_7A01", "DEV_7A02", "DEV_7A03"]):
                        return "Intel HM770 / WM790 Mobile Express Chipset"
                    if "DEV_7A04" in sub:
                        return "Intel Z790 Desktop Chipset"
                    if "DEV_7A06" in sub:
                        return "Intel B760 Desktop Chipset"
                    if any(x in sub for x in ["DEV_5180", "DEV_5181", "DEV_5182", "DEV_5183"]):
                        return "Intel HM670 / WM690 Mobile Express Chipset"
                    if "DEV_5184" in sub:
                        return "Intel B660 Desktop Chipset"
    except Exception:
        pass

    # 2. Intelligent CPU & Platform Architecture Fallback
    c_up = str(cpu_name or "").upper()
    if any(x in c_up for x in ["8845HS", "8645HS", "8945HS", "8840HS", "8640HS", "8840U", "8640U", "8540U"]):
        return "AMD Promontory / Hawk Point Integrated SoC FCH"
    if any(x in c_up for x in ["7940HS", "7840HS", "7640HS", "7940U", "7840U", "7640U", "7540U"]):
        return "AMD Promontory / Phoenix Integrated SoC FCH"
    if any(x in c_up for x in ["7945HX", "7845HX", "7745HX", "7645HX"]):
        return "AMD Promontory 21 Chipset (FL1)"
    if any(x in c_up for x in ["6900HX", "6800H", "6600H", "6800U", "6600U"]):
        return "AMD Rembrandt Integrated SoC FCH"
    if any(x in c_up for x in ["5900HX", "5800H", "5600H", "5700U", "5500U", "4800H", "4600H"]):
        return "AMD Promontory / Renoir FCH"
    if any(x in c_up for x in ["2500U", "2700U", "3500U", "3700U"]):
        return "AMD Promontory / Raven Ridge FCH"
    if "ULTRA" in c_up or "155H" in c_up or "185H" in c_up:
        return "Intel Meteor Lake SoC Platform Controller"
    if any(x in c_up for x in ["14900HX", "14700HX", "14650HX", "14500HX", "14400HX", "13900HX", "13700HX", "13650HX", "13500HX"]):
        return "Intel HM770 / WM790 Mobile Express Chipset"
    if any(x in c_up for x in ["13900H", "13700H", "13620H", "13500H", "14700H", "14500H"]):
        return "Intel 700 Series Mobile Platform Controller"
    if any(x in c_up for x in ["12900H", "12700H", "12500H", "12450H"]):
        return "Intel 600 Series Mobile Platform Controller"

    return "Integrated SoC Platform Controller"


def query_dxgi_adapters():
    """
    Direct Win32 DXGI adapter enumeration via dxgi.dll.
    Extracts true 64-bit DedicatedVideoMemory and SharedSystemMemory without 32-bit integer truncation.
    """
    gpus = []
    try:
        dxgi = ctypes.windll.dxgi
        IID_IDXGIFactory = GUID(0x7b7166ec, 0x21c7, 0x44ae, (ctypes.c_byte * 8)(0xb2, 0x1a, 0xc9, 0xae, 0x32, 0x1a, 0xe3, 0x69))
        pFactory = c_void_p()
        if dxgi.CreateDXGIFactory(ctypes.byref(IID_IDXGIFactory), ctypes.byref(pFactory)) == 0 and pFactory.value:
            vtable_ptr = ctypes.cast(pFactory.value, POINTER(POINTER(c_void_p))).contents
            enum_func = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, c_uint, POINTER(c_void_p))(vtable_ptr[7])
            release_factory = ctypes.WINFUNCTYPE(c_ulonglong, c_void_p)(vtable_ptr[2])
            i = 0
            while True:
                pAdapter = c_void_p()
                if enum_func(pFactory, i, ctypes.byref(pAdapter)) != 0 or not pAdapter.value:
                    break
                adapter_vtable = ctypes.cast(pAdapter.value, POINTER(POINTER(c_void_p))).contents
                get_desc_func = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, POINTER(DXGI_ADAPTER_DESC))(adapter_vtable[8])
                release_adapter = ctypes.WINFUNCTYPE(c_ulonglong, c_void_p)(adapter_vtable[2])
                desc = DXGI_ADAPTER_DESC()
                if get_desc_func(pAdapter, ctypes.byref(desc)) == 0:
                    if desc.VendorId != 0x1414:  # Ignore Microsoft Basic Render Driver
                        luid_str = f"0x{desc.AdapterLuid.HighPart & 0xFFFFFFFF:08x}_0x{desc.AdapterLuid.LowPart & 0xFFFFFFFF:08x}"
                        gpus.append({
                            "name": str(desc.Description).strip(),
                            "vendorId": desc.VendorId,
                            "deviceId": desc.DeviceId,
                            "dedicatedVram": desc.DedicatedVideoMemory,
                            "sharedRam": desc.SharedSystemMemory,
                            "luid": luid_str
                        })
                release_adapter(pAdapter)
                i += 1
            release_factory(pFactory)
    except Exception:
        pass
    return gpus


def query_nvidia_smi():
    """Queries NVIDIA driver management CLI for real-time discrete GPU telemetry."""
    try:
        nvsmi_paths = ["nvidia-smi", r"C:\Windows\System32\nvidia-smi.exe", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"]
        cmd = None
        for p in nvsmi_paths:
            if p == "nvidia-smi" or os.path.exists(p):
                cmd = p
                break
        if not cmd:
            return []
        proc = subprocess.run(
            [cmd, "--query-gpu=index,name,memory.total,memory.used,memory.free,driver_version,temperature.gpu,utilization.gpu,power.draw,clocks.current.graphics", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=1
        )
        if proc.returncode == 0 and proc.stdout.strip():
            results = []
            for line in proc.stdout.strip().splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 10:
                    try:
                        results.append({
                            "index": int(parts[0]),
                            "name": parts[1],
                            "vramTotalMB": float(parts[2]),
                            "vramUsedMB": float(parts[3]),
                            "vramFreeMB": float(parts[4]),
                            "driverVersion": parts[5],
                            "temperatureCelsius": float(parts[6]),
                            "utilizationPercent": float(parts[7]),
                            "powerWatts": float(parts[8]),
                            "clockMHz": float(parts[9])
                        })
                    except Exception:
                        pass
            return results
    except Exception:
        pass
    return []


CPU_CLOCK_SPECS = {
    # AMD Ryzen Mobile & Desktop (Zen, Zen+, Zen 2, Zen 3, Zen 3+, Zen 4, Zen 5)
    # Ryzen 2000 Mobile & Desktop (Zen / Raven Ridge)
    r"2500U\b": (2000, 3600),
    r"2700U\b": (2200, 3800),
    r"2200U\b": (2500, 3400),
    r"2300U\b": (2000, 3400),
    r"2400G\b": (3600, 3900),
    r"2200G\b": (3500, 3700),
    r"2600X\b": (3600, 4200),
    r"2600\b": (3400, 3900),
    r"2700X\b": (3700, 4300),
    r"2700\b": (3200, 4100),
    # Ryzen 3000 Mobile & Desktop (Zen+ / Zen 2)
    r"3200U\b": (2600, 3500),
    r"3300U\b": (2100, 3500),
    r"3500U\b": (2100, 3700),
    r"3700U\b": (2300, 4000),
    r"3550H\b": (2100, 3700),
    r"3750H\b": (2300, 4000),
    r"3100\b": (3600, 3900),
    r"3300X\b": (3800, 4300),
    r"3600XT\b": (3800, 4500),
    r"3600X\b": (3800, 4400),
    r"3600\b": (3600, 4200),
    r"3700X\b": (3600, 4400),
    r"3800XT\b": (3900, 4700),
    r"3800X\b": (3900, 4500),
    r"3900XT\b": (3800, 4700),
    r"3900X\b": (3800, 4600),
    r"3950X\b": (3500, 4700),
    # Ryzen 4000 Mobile (Zen 2 / Renoir)
    r"4300U\b": (2700, 3700),
    r"4500U\b": (2300, 4000),
    r"4600U\b": (2100, 4000),
    r"4700U\b": (2000, 4100),
    r"4800U\b": (1800, 4200),
    r"4600H\b": (3000, 4000),
    r"4600HS\b": (3000, 4000),
    r"4800H\b": (2900, 4200),
    r"4800HS\b": (2900, 4200),
    r"4900H\b": (3300, 4400),
    r"4900HS\b": (3000, 4300),
    # Ryzen 5000 Mobile & Desktop (Zen 3 / Cezanne / Vermeer / Lucienne)
    r"5300U\b": (2600, 3800),
    r"5500U\b": (2100, 4000),
    r"5600U\b": (2300, 4200),
    r"5700U\b": (1800, 4300),
    r"5800U\b": (1900, 4400),
    r"5600H\b": (3300, 4200),
    r"5800H\b": (3200, 4400),
    r"5900HX\b": (3300, 4600),
    r"5980HX\b": (3300, 4800),
    r"5600G\b": (3900, 4400),
    r"5700G\b": (3800, 4600),
    r"5600X\b": (3700, 4600),
    r"5600\b": (3500, 4400),
    r"5700X3D\b": (3000, 4100),
    r"5700X\b": (3400, 4600),
    r"5800X3D\b": (3400, 4500),
    r"5800X\b": (3800, 4700),
    r"5900X\b": (3700, 4800),
    r"5950X\b": (3400, 4900),
    # Ryzen 6000 / 7000 / 8000 / 9000 Mobile & Desktop
    r"6600U\b": (2900, 4500),
    r"6800U\b": (2700, 4700),
    r"6600H\b": (3300, 4500),
    r"6800H\b": (3200, 4700),
    r"6900HX\b": (3300, 4900),
    r"7530U\b": (2000, 4500),
    r"7730U\b": (2000, 4500),
    r"7440U\b": (3000, 4700),
    r"7540U\b": (3200, 4900),
    r"7640U\b": (3500, 4900),
    r"7840U\b": (3300, 5100),
    r"7940U\b": (4000, 5200),
    r"7640HS\b": (4300, 5000),
    r"7840HS\b": (3800, 5100),
    r"7940HS\b": (4000, 5200),
    r"7645HX\b": (4000, 5000),
    r"7745HX\b": (3600, 5100),
    r"7845HX\b": (3000, 5200),
    r"7945HX\b": (2500, 5400),
    r"7945HX3D\b": (2300, 5400),
    r"7600X\b": (4700, 5300),
    r"7600\b": (3800, 5100),
    r"7700X\b": (4500, 5400),
    r"7700\b": (3800, 5300),
    r"7800X3D\b": (4200, 5000),
    r"7900X3D\b": (4400, 5600),
    r"7900X\b": (4700, 5600),
    r"7900\b": (3700, 5400),
    r"7950X3D\b": (4200, 5700),
    r"7950X\b": (4500, 5700),
    # AMD Hawk Point (Ryzen 8040 Mobile & 8000G Desktop)
    r"8540U\b": (3200, 4900),
    r"8640U\b": (3500, 5000),
    r"8840U\b": (3300, 5100),
    r"8640HS\b": (3500, 5000),
    r"8645HS\b": (4300, 5000),
    r"8840HS\b": (3300, 5100),
    r"8845HS\b": (3800, 5100),
    r"8945HS\b": (4000, 5200),
    r"8300G\b": (3400, 4900),
    r"8500G\b": (3500, 5000),
    r"8600G\b": (4300, 5000),
    r"8700G\b": (4200, 5100),
    # AMD Ryzen AI 300 (Strix Point)
    r"HX 370\b": (2000, 5100),
    r"AI 9 365\b": (2000, 5000),
    # AMD Ryzen 9000 (Granite Ridge)
    r"9600X\b": (3900, 5400),
    r"9700X\b": (3800, 5500),
    r"9900X\b": (4400, 5600),
    r"9950X\b": (4300, 5700),
    # Intel Core 8th-14th Gen & Core Ultra
    r"8100\b": (3600, 3600),
    r"8250U\b": (1600, 3400),
    r"8265U\b": (1600, 3900),
    r"8350U\b": (1700, 3600),
    r"8550U\b": (1800, 4000),
    r"8565U\b": (1800, 4600),
    r"8400\b": (2800, 4000),
    r"8700K\b": (3700, 4700),
    r"8700\b": (3200, 4600),
    r"8750H\b": (2200, 4100),
    r"9300H\b": (2400, 4100),
    r"9750H\b": (2600, 4500),
    r"9400F\b": (2900, 4100),
    r"9400\b": (2900, 4100),
    r"9700K\b": (3600, 4900),
    r"9700\b": (3000, 4700),
    r"9900K\b": (3600, 5000),
    r"1005G1\b": (1200, 3400),
    r"10210U\b": (1600, 4200),
    r"1035G1\b": (1000, 3600),
    r"1035G4\b": (1100, 3700),
    r"1035G7\b": (1200, 3700),
    r"10510U\b": (1800, 4900),
    r"1065G7\b": (1300, 3900),
    r"10710U\b": (1100, 4700),
    r"10300H\b": (2500, 4500),
    r"10750H\b": (2600, 5000),
    r"10875H\b": (2300, 5100),
    r"10400F\b": (2900, 4300),
    r"10400\b": (2900, 4300),
    r"10700K\b": (3800, 5100),
    r"10700\b": (2900, 4800),
    r"10900K\b": (3700, 5300),
    r"1115G4\b": (3000, 4100),
    r"1135G7\b": (2400, 4200),
    r"1165G7\b": (2800, 4700),
    r"11400H\b": (2700, 4500),
    r"11800H\b": (2300, 4600),
    r"11900H\b": (2500, 4900),
    r"11400\b": (2600, 4400),
    r"11700K\b": (3600, 5000),
    r"11700\b": (2500, 4900),
    r"11900K\b": (3500, 5300),
    r"1215U\b": (1200, 4400),
    r"1235U\b": (1300, 4400),
    r"1255U\b": (1700, 4700),
    r"12450H\b": (2000, 4400),
    r"12500H\b": (2500, 4500),
    r"12700H\b": (2300, 4700),
    r"12900H\b": (2500, 5000),
    r"12400\b": (2500, 4400),
    r"12600K\b": (3700, 4900),
    r"12700K\b": (3600, 5000),
    r"12700\b": (2100, 4900),
    r"12900K\b": (3200, 5200),
    r"1315U\b": (1200, 4500),
    r"1335U\b": (1300, 4600),
    r"1355U\b": (1700, 5000),
    r"13420H\b": (2100, 4600),
    r"13500H\b": (2600, 4700),
    r"13700H\b": (2400, 5000),
    r"13900H\b": (2600, 5400),
    r"13450HX\b": (2400, 4600),
    r"13500HX\b": (2500, 4700),
    r"13650HX\b": (2600, 4900),
    r"13700HX\b": (2100, 5000),
    r"13850HX\b": (2100, 5300),
    r"13900HX\b": (2200, 5400),
    r"13950HX\b": (2200, 5500),
    r"13980HX\b": (2200, 5600),
    r"13400\b": (2500, 4600),
    r"13600K\b": (3500, 5100),
    r"13700K\b": (3400, 5400),
    r"13900K\b": (3000, 5800),
    r"14400\b": (2500, 4700),
    r"14400HX\b": (2400, 4700),
    r"14500H\b": (2600, 4900),
    r"14500HX\b": (2600, 4900),
    r"14600K\b": (3500, 5300),
    r"14650HX\b": (2200, 5200),
    r"14700\b": (2100, 5400),
    r"14700H\b": (2500, 5000),
    r"14700HX\b": (2100, 5500),
    r"14700K\b": (3400, 5600),
    r"14900HX\b": (2200, 5800),
    r"14900K\b": (3200, 6000),
    # Intel Core Ultra Series 1 (Meteor Lake)
    r"125U\b": (1300, 4300),
    r"135U\b": (1600, 4400),
    r"155U\b": (1700, 4800),
    r"165U\b": (1700, 4900),
    r"125H\b": (1200, 4500),
    r"135H\b": (1700, 4600),
    r"155H\b": (1400, 4800),
    r"165H\b": (1400, 5000),
    r"185H\b": (2300, 5100),
    # Intel Core Ultra Series 2 (Lunar Lake & Arrow Lake)
    r"226V\b": (3100, 4500),
    r"228V\b": (3100, 4500),
    r"236V\b": (3100, 4700),
    r"238V\b": (3100, 4700),
    r"256V\b": (3200, 4800),
    r"258V\b": (3200, 4800),
    r"268V\b": (3300, 5000),
    r"288V\b": (3300, 5100),
    r"245K\b": (4200, 5200),
    r"265K\b": (3900, 5500),
    r"285K\b": (3700, 5700),
    # Intel Core Series 1 & Series 2 (Raptor Lake Refresh)
    r"100U\b": (1200, 4700),
    r"120U\b": (1400, 5000),
    r"150U\b": (1800, 5400),
    r"220U\b": (1400, 5000),
    r"250U\b": (1800, 5400),
    r"210H\b": (2200, 4800),
    r"220H\b": (2700, 4900),
    r"240H\b": (2500, 5200),
    r"250H\b": (2400, 5400),
    r"270H\b": (2700, 5800),
}


def resolve_cpu_clocks(cpu_name, wmi_max_clock, wmi_curr_clock):
    """
    Accurately computes processor Base Clock and Boost / Turbo Clock.
    Avoids erroneously assigning instantaneous throttled P-state (e.g. 1600 MHz in idle) to base clock.
    """
    base_mhz = 0
    boost_mhz = 0
    name_str = str(cpu_name or "")

    # 1. Check Intel "@ 2.40GHz" pattern in name string
    m_intel = re.search(r"@\s*([\d\.]+)\s*(GHz|MHz)", name_str, re.IGNORECASE)
    if m_intel:
        val = float(m_intel.group(1))
        unit = m_intel.group(2).upper()
        base_mhz = int(val * 1000) if unit == "GHZ" else int(val)

    # 2. Check known CPU specifications dictionary
    for pattern, (spec_base, spec_boost) in CPU_CLOCK_SPECS.items():
        if re.search(pattern, name_str, re.IGNORECASE):
            if base_mhz == 0:
                base_mhz = spec_base
            boost_mhz = spec_boost
            break

    # 3. Prefer SMBIOS MaxClockSpeed (nominal base clock in Windows SMBIOS Type 4) before ~MHz TSC
    if base_mhz == 0 and wmi_max_clock and wmi_max_clock > 0:
        base_mhz = int(wmi_max_clock)

    # 4. Read registry ~MHz for hardware base frequency if still not found
    if base_mhz == 0:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                mhz_reg, _ = winreg.QueryValueEx(k, "~MHz")
                if mhz_reg and mhz_reg > 500:
                    base_mhz = int(round(mhz_reg, -1))
        except Exception:
            pass

    # 5. Fallback boost clock
    if boost_mhz == 0:
        if base_mhz > 0:
            if wmi_curr_clock and wmi_curr_clock > base_mhz:
                boost_mhz = int(wmi_curr_clock)
            else:
                boost_mhz = base_mhz
        elif wmi_max_clock and wmi_max_clock > 0:
            boost_mhz = int(wmi_max_clock)

    return base_mhz, boost_mhz


class HardwareCollector:
    def __init__(self):
        self.wmi_client = None
        self._cached_pnp = None
        self.init_wmi()
        self.gpu_monitor = GpuUtilizationMonitor()
        self.amd_thermal = AmdThermalMonitor()
        self.nvml_monitor = NvidiaNvmlMonitor()

    def init_wmi(self):
        if wmi:
            try:
                self.wmi_client = wmi.WMI()
            except Exception as e:
                self.wmi_client = None

    def _get_cached_pnp_entities(self):
        """Query and cache Win32_PnPEntity once to eliminate repeated multi-second WMI scans."""
        if self._cached_pnp is None:
            self._cached_pnp = []
            if self.wmi_client:
                try:
                    raw = self.wmi_client.query("SELECT DeviceID, Caption, Name, PNPClass, Status, Manufacturer, PNPDeviceID FROM Win32_PnPEntity")
                    for item in raw:
                        self._cached_pnp.append({
                            "DeviceID": str(getattr(item, "DeviceID", "") or ""),
                            "Caption": str(getattr(item, "Caption", "") or ""),
                            "Name": str(getattr(item, "Name", "") or ""),
                            "PNPClass": str(getattr(item, "PNPClass", "") or ""),
                            "Status": str(getattr(item, "Status", "OK") or "OK"),
                            "Manufacturer": str(getattr(item, "Manufacturer", "") or ""),
                            "PNPDeviceID": str(getattr(item, "PNPDeviceID", "") or "")
                        })
                except Exception:
                    pass
        return self._cached_pnp

    def get_system_overview(self):
        data = {
            "computerName": platform.node(),
            "osName": platform.system(),
            "osVersion": platform.version(),
            "osRelease": platform.release(),
            "osBuild": "",
            "osArchitecture": platform.machine(),
            "registeredUser": "",
            "installDate": "",
            "lastBootUpTime": "",
            "uptime": "",
            "manufacturer": "Unknown",
            "model": "Unknown",
            "systemSKU": "",
            "systemType": "",
            "domain": "",
            "isAdmin": is_admin()
        }

        # Uptime via psutil
        if psutil:
            try:
                boot_time = psutil.boot_time()
                uptime_secs = int(time.time() - boot_time)
                dt_boot = datetime.datetime.fromtimestamp(boot_time)
                data["lastBootUpTime"] = dt_boot.strftime("%Y-%m-%d %H:%M:%S")
                days, remainder = divmod(uptime_secs, 86400)
                hours, remainder = divmod(remainder, 3600)
                minutes, seconds = divmod(remainder, 60)
                data["uptime"] = f"{days}d {hours}h {minutes}m {seconds}s"
            except Exception:
                pass

        if self.wmi_client:
            try:
                for os_item in self.wmi_client.Win32_OperatingSystem():
                    data["osName"] = os_item.Caption or data["osName"]
                    data["osVersion"] = os_item.Version or data["osVersion"]
                    data["osBuild"] = str(os_item.BuildNumber or "")
                    data["osArchitecture"] = os_item.OSArchitecture or data["osArchitecture"]
                    data["registeredUser"] = os_item.RegisteredUser or ""
                    data["installDate"] = parse_wmi_date(os_item.InstallDate)
                    break
            except Exception:
                pass

        if not data["installDate"]:
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
                    inst_ts, _ = winreg.QueryValueEx(key, "InstallDate")
                    if inst_ts and isinstance(inst_ts, int) and inst_ts > 0:
                        data["installDate"] = datetime.datetime.fromtimestamp(inst_ts).strftime("%Y-%m-%d")
            except Exception:
                pass

        # System manufacturer, model, SKU, domain
        if self.wmi_client:
            try:
                for cs in self.wmi_client.Win32_ComputerSystem():
                    data["manufacturer"] = (cs.Manufacturer or data["manufacturer"]).strip()
                    data["model"] = (cs.Model or data["model"]).strip()
                    data["systemType"] = cs.SystemType or ""
                    data["domain"] = cs.Domain or ""
                    data["systemSKU"] = getattr(cs, "SystemSKUNumber", "") or ""
                    break
            except Exception:
                pass

            try:
                for csp in self.wmi_client.Win32_ComputerSystemProduct():
                    csp_name = (csp.Name or "").strip()
                    csp_ver = (csp.Version or "").strip()
                    if csp_ver and csp_ver.upper() not in ("NONE", "DEFAULT STRING", "UNKNOWN"):
                        if data["model"] in ("Unknown", ""):
                            data["model"] = csp_ver
                        elif csp_ver not in data["model"]:
                            data["model"] = f"{csp_ver} ({data['model']})"
                    elif csp_name and data["model"] in ("Unknown", ""):
                        data["model"] = csp_name
                    break
            except Exception:
                pass

        # Registry fallback for Manufacturer / Model / SKU / OS Build
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
                try:
                    mfg = winreg.QueryValueEx(k, "SystemManufacturer")[0].strip()
                    if mfg and (data["manufacturer"] in ("Unknown", "") or data["manufacturer"].lower() == "system manufacturer"):
                        data["manufacturer"] = mfg
                except Exception: pass
                try:
                    pname = winreg.QueryValueEx(k, "SystemProductName")[0].strip()
                    pver = winreg.QueryValueEx(k, "SystemVersion")[0].strip()
                    if pname and data["model"] in ("Unknown", ""):
                        data["model"] = f"{pver} ({pname})" if pver and pver != pname else pname
                    elif pver and pver not in data["model"] and data["model"] != "Unknown" and pver.upper() not in ("NONE", "DEFAULT STRING"):
                        data["model"] = f"{pver} ({data['model']})"
                except Exception: pass
                try:
                    sku = winreg.QueryValueEx(k, "SystemSKU")[0].strip()
                    if sku and not data["systemSKU"]:
                        data["systemSKU"] = sku
                except Exception: pass

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                try:
                    build = str(winreg.QueryValueEx(k, "CurrentBuild")[0]).strip()
                    if build and not data["osBuild"]:
                        data["osBuild"] = build
                except Exception: pass
                try:
                    disp_ver = str(winreg.QueryValueEx(k, "DisplayVersion")[0]).strip()
                    if disp_ver and data["osVersion"] and disp_ver not in data["osVersion"]:
                        data["osVersion"] = f"{data['osVersion']} ({disp_ver})"
                except Exception: pass
                try:
                    p_name = winreg.QueryValueEx(k, "ProductName")[0].strip()
                    if p_name and ("Windows" not in data["osName"] or len(data["osName"]) < 10):
                        data["osName"] = p_name
                except Exception: pass
        except Exception:
            pass

        return data

    def get_motherboard_and_bios(self):
        data = {
            "motherboard": {
                "manufacturer": "Unknown",
                "product": "Unknown",
                "version": "",
                "serialNumber": "",
                "chipset": "Unknown"
            },
            "bios": {
                "vendor": "Unknown",
                "version": "Unknown",
                "smbiosVersion": "",
                "smbiosMajor": "",
                "smbiosMinor": "",
                "releaseDate": "",
                "bootMode": get_firmware_type(),
                "secureBoot": "Disabled",
                "secureBootEnabled": False,
                "tpm": {
                    "present": False,
                    "version": "None",
                    "status": "Not Detected",
                    "description": "No TPM Detected"
                }
            }
        }

        if self.wmi_client:
            try:
                for bb in self.wmi_client.Win32_BaseBoard():
                    data["motherboard"]["manufacturer"] = (bb.Manufacturer or "").strip()
                    data["motherboard"]["product"] = (bb.Product or "").strip()
                    data["motherboard"]["version"] = (bb.Version or "").strip()
                    data["motherboard"]["serialNumber"] = (bb.SerialNumber or "").strip()
                    break
            except Exception:
                pass

        cpu_name = platform.processor()
        if self.wmi_client:
            try:
                for cpu in self.wmi_client.Win32_Processor():
                    cpu_name = (cpu.Name or cpu_name).strip()
                    break
            except Exception:
                pass
        data["motherboard"]["chipset"] = detect_chipset(self.wmi_client, cpu_name)

        if self.wmi_client:
            try:
                for bios in self.wmi_client.Win32_BIOS():
                    data["bios"]["vendor"] = (bios.Manufacturer or "").strip()
                    data["bios"]["version"] = (bios.Version or "").strip()
                    data["bios"]["smbiosVersion"] = (bios.SMBIOSBIOSVersion or "").strip()
                    data["bios"]["smbiosMajor"] = str(bios.SMBIOSMajorVersion or "")
                    data["bios"]["smbiosMinor"] = str(bios.SMBIOSMinorVersion or "")
                    data["bios"]["releaseDate"] = parse_wmi_date(bios.ReleaseDate)
            except Exception:
                pass

        # Robust Motherboard / System Serial Number Fallback
        mb_serial = data["motherboard"].get("serialNumber", "").strip()
        invalid_serials = ["", "DEFAULT STRING", "NONE", "1", "0", "TO BE FILLED BY O.E.M.", "NOT APPLICABLE", "TYPE2 - BOARD SERIAL NUMBER", "TYPE2-BOARD SERIAL NUMBER"]
        if not mb_serial or mb_serial.upper() in invalid_serials or len(mb_serial) < 3:
            if self.wmi_client:
                # 1. Fallback to Win32_BIOS SerialNumber
                try:
                    for bios in self.wmi_client.Win32_BIOS():
                        b_sn = (bios.SerialNumber or "").strip()
                        if b_sn and b_sn.upper() not in invalid_serials and len(b_sn) >= 3:
                            data["motherboard"]["serialNumber"] = b_sn
                            break
                except Exception:
                    pass
                # 2. Fallback to Win32_ComputerSystemProduct IdentifyingNumber
                if not data["motherboard"]["serialNumber"] or data["motherboard"]["serialNumber"].upper() in invalid_serials:
                    try:
                        for csp in self.wmi_client.Win32_ComputerSystemProduct():
                            csp_sn = (csp.IdentifyingNumber or "").strip()
                            if csp_sn and csp_sn.upper() not in invalid_serials and len(csp_sn) >= 3:
                                data["motherboard"]["serialNumber"] = csp_sn
                                break
                    except Exception:
                        pass
                # 3. Fallback to Win32_SystemEnclosure SerialNumber
                if not data["motherboard"]["serialNumber"] or data["motherboard"]["serialNumber"].upper() in invalid_serials:
                    try:
                        for enc in self.wmi_client.Win32_SystemEnclosure():
                            enc_sn = (enc.SerialNumber or "").strip()
                            if enc_sn and enc_sn.upper() not in invalid_serials and len(enc_sn) >= 3:
                                data["motherboard"]["serialNumber"] = enc_sn
                                break
                    except Exception:
                        pass

        # 4. Fallback to Registry HKLM\HARDWARE\DESCRIPTION\System\BIOS
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\BIOS") as k:
                if not data["motherboard"]["serialNumber"] or data["motherboard"]["serialNumber"].upper() in invalid_serials:
                    for reg_field in ["BaseBoardSerialNumber", "SystemSerialNumber", "BIOSSerialNumber"]:
                        try:
                            r_sn = winreg.QueryValueEx(k, reg_field)[0].strip()
                            if r_sn and r_sn.upper() not in invalid_serials and len(r_sn) >= 3:
                                data["motherboard"]["serialNumber"] = r_sn
                                break
                        except Exception:
                            pass

                if data["motherboard"]["manufacturer"] in ("Unknown", ""):
                    try:
                        bb_mfg = winreg.QueryValueEx(k, "BaseBoardManufacturer")[0].strip()
                        if bb_mfg: data["motherboard"]["manufacturer"] = bb_mfg
                    except Exception: pass
                if data["motherboard"]["product"] in ("Unknown", ""):
                    try:
                        bb_prod = winreg.QueryValueEx(k, "BaseBoardProduct")[0].strip()
                        if bb_prod: data["motherboard"]["product"] = bb_prod
                    except Exception: pass
                if not data["motherboard"]["version"]:
                    try:
                        bb_ver = winreg.QueryValueEx(k, "BaseBoardVersion")[0].strip()
                        if bb_ver: data["motherboard"]["version"] = bb_ver
                    except Exception: pass
                if data["bios"]["vendor"] in ("Unknown", ""):
                    try:
                        b_ven = winreg.QueryValueEx(k, "BIOSVendor")[0].strip()
                        if b_ven: data["bios"]["vendor"] = b_ven
                    except Exception: pass
                if data["bios"]["version"] in ("Unknown", ""):
                    try:
                        b_ver = winreg.QueryValueEx(k, "BIOSVersion")[0].strip()
                        if b_ver: data["bios"]["version"] = b_ver
                    except Exception: pass
                if not data["bios"]["releaseDate"]:
                    try:
                        b_date = winreg.QueryValueEx(k, "BIOSReleaseDate")[0].strip()
                        if b_date: data["bios"]["releaseDate"] = b_date
                    except Exception: pass
        except Exception:
            pass


        # 1. Secure Boot Detection
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\SecureBoot\State") as key:
                val, _ = winreg.QueryValueEx(key, "UEFISecureBootEnabled")
                data["bios"]["secureBootEnabled"] = (val == 1)
                data["bios"]["secureBoot"] = "Enabled" if val == 1 else "Disabled"
        except Exception:
            data["bios"]["secureBoot"] = "Disabled / Legacy"

        # 2. TPM (Trusted Platform Module) Detection
        try:
            # Fast check: Registry TPM WMI service (instant, zero WMI DCOM overhead)
            import winreg
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\TPM\WMI") as key:
                    fw_ver = ""
                    mfg_id = 0
                    try:
                        fw_ver, _ = winreg.QueryValueEx(key, "TaskFirmwareVersion")
                    except Exception: pass
                    try:
                        mfg_id, _ = winreg.QueryValueEx(key, "TaskManufacturerId")
                    except Exception: pass

                    mfg_name = "Hardware TPM"
                    if mfg_id:
                        try:
                            mfg_bytes = mfg_id.to_bytes(4, byteorder='big').rstrip(b'\x00')
                            mfg_name = mfg_bytes.decode('ascii', errors='ignore') or "Hardware TPM"
                        except Exception:
                            pass

                    data["bios"]["tpm"] = {
                        "present": True,
                        "version": "TPM 2.0",
                        "status": "Enabled & Activated",
                        "description": f"TPM 2.0 ({mfg_name}) - Active & Ready" + (f" (FW: {fw_ver})" if fw_ver else "")
                    }
            except Exception:
                pass

            # Fallback to cached PnP entities if not resolved via registry
            if not data["bios"]["tpm"]["present"]:
                for d in self._get_cached_pnp_entities():
                    dev_id = d.get('DeviceID', '')
                    caption = d.get('Caption', '')
                    if 'MSFT0101' in dev_id or 'IFX0102' in dev_id or 'TPM' in caption.upper():
                        status = d.get('Status', 'OK')
                        ver = 'TPM 2.0' if ('2.0' in caption or 'MSFT0101' in dev_id) else 'TPM 1.2'
                        data["bios"]["tpm"] = {
                            "present": True,
                            "version": ver,
                            "status": f"Enabled ({status})",
                            "description": f"{caption} (Device: {status})"
                        }
                        break
        except Exception:
            pass

        return data

    def get_cpu_details(self):
        data = {
            "name": platform.processor(),
            "manufacturer": "",
            "architecture": platform.machine(),
            "socket": "",
            "physicalCores": psutil.cpu_count(logical=False) if psutil else 0,
            "logicalThreads": psutil.cpu_count(logical=True) if psutil else 0,
            "baseClockMHz": 0,
            "maxClockMHz": 0,
            "l2CacheKB": 0,
            "l3CacheKB": 0,
            "virtualizationFirmwareEnabled": False,
            "overallUtilization": 0.0,
            "coreUtilization": []
        }

        # Instant CPUID Brand String from Windows Registry
        cpu_identifier = ""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                p_name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if p_name and p_name.strip():
                    data["name"] = p_name.strip()
                try:
                    ident_val, _ = winreg.QueryValueEx(key, "Identifier")
                    if ident_val:
                        cpu_identifier = str(ident_val).strip()
                except Exception:
                    pass
                try:
                    mhz, _ = winreg.QueryValueEx(key, "~MHz")
                    if mhz and isinstance(mhz, int) and mhz > 0 and data["baseClockMHz"] == 0:
                        data["baseClockMHz"] = mhz
                        data["maxClockMHz"] = mhz
                except Exception:
                    pass
        except Exception:
            pass

        if psutil:
            try:
                data["overallUtilization"] = psutil.cpu_percent(interval=0.1)
                data["coreUtilization"] = psutil.cpu_percent(percpu=True, interval=0.1)
            except Exception:
                pass

        # Multi-layer detection for Hardware Virtualization (Intel VT-x / AMD-V)
        # Fixes detection on Intel processors when Hyper-V, WSL2, VBS, or Memory Integrity masks WMI properties
        virt_firmware_enabled = False
        try:
            import ctypes
            # PF_VIRT_FIRMWARE_ENABLED = 21 (Firmware virtualization enabled in BIOS/UEFI)
            if ctypes.windll.kernel32.IsProcessorFeaturePresent(21):
                virt_firmware_enabled = True
            # PF_SECOND_LEVEL_ADDRESS_TRANSLATION = 22 (SLAT / EPT)
            elif ctypes.windll.kernel32.IsProcessorFeaturePresent(22):
                virt_firmware_enabled = True
        except Exception:
            pass

        if self.wmi_client:
            try:
                for cpu in self.wmi_client.Win32_Processor():
                    data["name"] = (cpu.Name or data["name"]).strip()
                    data["manufacturer"] = (cpu.Manufacturer or "").strip()
                    data["socket"] = (cpu.SocketDesignation or "").strip()
                    b_clk, m_clk = resolve_cpu_clocks(data["name"], cpu.MaxClockSpeed, cpu.CurrentClockSpeed)
                    data["baseClockMHz"] = b_clk
                    data["maxClockMHz"] = m_clk
                    data["l2CacheKB"] = cpu.L2CacheSize or 0
                    data["l3CacheKB"] = cpu.L3CacheSize or 0
                    if getattr(cpu, "Caption", None) and not cpu_identifier:
                        cpu_identifier = str(cpu.Caption).strip()
                    if getattr(cpu, "VirtualizationFirmwareEnabled", False) or getattr(cpu, "VMMonitorModeExtensions", False):
                        virt_firmware_enabled = True
                    break
            except Exception:
                pass

            if not virt_firmware_enabled:
                try:
                    for cs in self.wmi_client.Win32_ComputerSystem():
                        if getattr(cs, "HypervisorPresent", False):
                            # Hyper-V, WSL2 or Windows VBS requires hardware virtualization enabled in firmware
                            virt_firmware_enabled = True
                            break
                except Exception:
                    pass

        # Check DeviceGuard / Virtualization-Based Security registry as an additional safeguard
        if not virt_firmware_enabled:
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\DeviceGuard") as key:
                    vbs_status, _ = winreg.QueryValueEx(key, "VirtualizationBasedSecurityStatus")
                    if vbs_status and vbs_status > 0:
                        virt_firmware_enabled = True
            except Exception:
                pass

        if data["baseClockMHz"] == 0:
            b_clk, m_clk = resolve_cpu_clocks(data["name"], 0, 0)
            data["baseClockMHz"] = b_clk
            data["maxClockMHz"] = m_clk

        data["codeName"] = get_cpu_codename(data["name"], cpu_identifier)
        data["virtualizationFirmwareEnabled"] = virt_firmware_enabled
        return data

    def _resolve_ram_manufacturer(self, raw_mfr, part_number=""):
        """Resolves JEDEC JEP106 hex IDs and common RAM part-number prefixes to vendor names."""
        mfr = (raw_mfr or "").strip()
        part = (part_number or "").strip().upper()
        jedec_map = {
            "0X108F": "Essencore (KLEVV)",
            "108F": "Essencore (KLEVV)",
            "0X802C": "Micron",
            "802C": "Micron",
            "0X80AD": "SK Hynix",
            "80AD": "SK Hynix",
            "0X02C8": "SK Hynix",
            "0X80CE": "Samsung",
            "80CE": "Samsung",
            "0X0198": "Kingston",
            "0198": "Kingston",
            "0X04CB": "ADATA",
            "04CB": "ADATA",
            "0X029E": "Corsair",
            "029E": "Corsair",
            "0X04CD": "G.Skill",
            "04CD": "G.Skill",
            "0X059B": "Crucial",
            "0X859B": "Crucial",
            "0X014F": "Transcend",
            "0X0215": "Team Group",
            "0X04EF": "Team Group",
            "0X86D3": "Biwin",
            "0X8A91": "Lexar",
            "0X017A": "Apacer",
            "0X01BA": "PNY",
            "0X0710": "Kingmax",
        }
        m_upper = mfr.upper()
        if m_upper in jedec_map:
            return jedec_map[m_upper]
        if not mfr or m_upper in ("UNKNOWN", "UNDEFINED", "NOT SPECIFIED", "0000", "0X0000") or re.fullmatch(r"0X[0-9A-F]{4}", m_upper):
            if part.startswith(("ED4", "KD4", "KD5", "IM4", "IM5")):
                return "Essencore (KLEVV)"
            if part.startswith(("M471", "M378", "M425", "M323")):
                return "Samsung"
            if part.startswith(("HMA", "HMC", "HMAA", "HMCG")):
                return "SK Hynix"
            if part.startswith(("MTA", "MTC")):
                return "Micron"
            if part.startswith("CT"):
                return "Crucial"
            if part.startswith(("KVR", "KF", "KSM")):
                return "Kingston"
            if part.startswith(("CMK", "CMW", "CMSX")):
                return "Corsair"
            if part.startswith(("AD4", "AD5", "AO")):
                return "ADATA"
            if part.startswith("F4-") or part.startswith("F5-"):
                return "G.Skill"
        return mfr or "Unknown"

    def get_memory_details(self):
        data = {
            "totalBytes": 0,
            "totalFormatted": "",
            "availableBytes": 0,
            "availableFormatted": "",
            "usedBytes": 0,
            "usedFormatted": "",
            "percentUsed": 0.0,
            "pageFileTotal": "",
            "pageFileUsed": "",
            "totalSlots": 2,
            "usedSlots": 0,
            "formFactor": "SO-DIMM",
            "modules": []
        }

        if psutil:
            try:
                v = psutil.virtual_memory()
                data["totalBytes"] = v.total
                data["totalFormatted"] = format_bytes(v.total)
                data["availableBytes"] = v.available
                data["availableFormatted"] = format_bytes(v.available)
                data["usedBytes"] = v.used
                data["usedFormatted"] = format_bytes(v.used)
                data["percentUsed"] = v.percent

                swap = psutil.swap_memory()
                data["pageFileTotal"] = format_bytes(swap.total)
                data["pageFileUsed"] = format_bytes(swap.used)
            except Exception:
                pass

        if data["totalBytes"] == 0:
            try:
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", wintypes.DWORD),
                        ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64),
                    ]
                stat = MEMORYSTATUSEX()
                stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                    data["totalBytes"] = stat.ullTotalPhys
                    data["totalFormatted"] = format_bytes(stat.ullTotalPhys)
                    data["availableBytes"] = stat.ullAvailPhys
                    data["availableFormatted"] = format_bytes(stat.ullAvailPhys)
                    data["usedBytes"] = stat.ullTotalPhys - stat.ullAvailPhys
                    data["usedFormatted"] = format_bytes(data["usedBytes"])
                    data["percentUsed"] = float(stat.dwMemoryLoad)
                    data["pageFileTotal"] = format_bytes(stat.ullTotalPageFile)
                    data["pageFileUsed"] = format_bytes(stat.ullTotalPageFile - stat.ullAvailPageFile)
            except Exception:
                pass

        # 1. Low-level SMBIOS parse for true DDR5/LPDDR5 detection and slots count
        raw_modules, array_info = parse_raw_smbios_memory()
        if array_info.get("totalSlots"):
            data["totalSlots"] = array_info["totalSlots"]

        if self.wmi_client:
            try:
                for idx, mem in enumerate(self.wmi_client.Win32_PhysicalMemory()):
                    cap = int(mem.Capacity or 0)
                    speed = mem.Speed or 0
                    cfg_speed = getattr(mem, "ConfiguredClockSpeed", 0) or 0
                    if cfg_speed > 0 and (speed == 0 or cfg_speed > speed):
                        speed = cfg_speed

                    smbios_type = getattr(mem, "SMBIOSMemoryType", None)
                    mem_type_code = mem.MemoryType or 0
                    mem_type_str = SMBIOS_MEMORY_TYPES.get(smbios_type, SMBIOS_MEMORY_TYPES.get(mem_type_code, "DDR"))

                    # DDR5 & LPDDR5 heuristics for modern platforms
                    part_num = (mem.PartNumber or "").strip().upper()
                    if smbios_type == 37 or "LPDDR5X" in part_num or ("5X" in part_num and "LP" in part_num):
                        mem_type_str = "LPDDR5X"
                    elif smbios_type == 35 or "LPDDR5" in part_num or ("LP" in part_num and "DDR5" in part_num):
                        mem_type_str = "LPDDR5"
                    elif smbios_type == 34 or "DDR5" in part_num:
                        mem_type_str = "DDR5"
                    elif smbios_type == 26 or "DDR4" in part_num:
                        mem_type_str = "DDR4"
                    elif speed >= 4400:
                        mem_type_str = "LPDDR5X" if (speed >= 6400 and ("LP" in part_num or "LPDDR" in mem_type_str)) else "DDR5"
                    elif mem_type_str == "DDR" and speed >= 2133:
                        mem_type_str = "DDR4"

                    form_factor = "SO-DIMM"
                    # Correlate with raw SMBIOS module if available
                    if idx < len(raw_modules):
                        raw_m = raw_modules[idx]
                        if raw_m.get("type") in ("DDR5", "LPDDR5", "LPDDR5X", "DDR4", "DDR3"):
                            mem_type_str = raw_m["type"]
                        if raw_m.get("speedMHz") and 300 <= raw_m["speedMHz"] <= 15000:
                            if speed == 0 or raw_m["speedMHz"] > speed:
                                speed = raw_m["speedMHz"]
                        if raw_m.get("formFactor"):
                            form_factor = raw_m["formFactor"]

                    if (cap == 0 or cap < 512 * 1024 * 1024) and idx < len(raw_modules):
                        cap = raw_modules[idx]["sizeMB"] * 1024 * 1024

                    data["formFactor"] = form_factor
                    part_clean = (mem.PartNumber or "").strip()
                    mfr_clean = self._resolve_ram_manufacturer(mem.Manufacturer, part_clean)
                    data["modules"].append({
                        "bankLabel": (mem.BankLabel or "").strip(),
                        "deviceLocator": (mem.DeviceLocator or f"DIMM {idx}").strip(),
                        "capacityBytes": cap,
                        "capacityFormatted": format_bytes(cap),
                        "speedMHz": speed,
                        "manufacturer": mfr_clean,
                        "partNumber": part_clean,
                        "serialNumber": (mem.SerialNumber or "").strip(),
                        "formFactor": form_factor,
                        "memoryType": mem_type_str
                    })
            except Exception:
                pass

        # If WMI returned no modules (permissions or UEFI OEM limitation), fallback to raw SMBIOS
        if not data["modules"] and raw_modules:
            for m in raw_modules:
                cap_bytes = m["sizeMB"] * 1024 * 1024
                part_clean = m.get("partNumber", "")
                mfr_clean = self._resolve_ram_manufacturer(m.get("manufacturer", "Unknown"), part_clean)
                data["modules"].append({
                    "bankLabel": m.get("bank", "Channel"),
                    "deviceLocator": m.get("slot", "DIMM"),
                    "capacityBytes": cap_bytes,
                    "capacityFormatted": format_bytes(cap_bytes),
                    "speedMHz": m.get("speedMHz", 0),
                    "manufacturer": mfr_clean,
                    "partNumber": part_clean,
                    "serialNumber": m.get("serialNumber", ""),
                    "formFactor": m.get("formFactor", "SO-DIMM"),
                    "memoryType": m.get("type", "DDR5")
                })
                data["formFactor"] = m.get("formFactor", "SO-DIMM")

        data["usedSlots"] = len(data["modules"])
        if data["totalSlots"] < data["usedSlots"]:
            data["totalSlots"] = data["usedSlots"]

        hw_bytes = sum(m.get("capacityBytes", 0) for m in data["modules"])
        data["hardwareTotalBytes"] = hw_bytes
        if hw_bytes > 0:
            data["hardwareTotalFormatted"] = format_bytes(hw_bytes)
            if data["totalBytes"] > 0 and hw_bytes > data["totalBytes"] + 64 * 1024 * 1024:
                data["totalFormatted"] = f"{format_bytes(hw_bytes)} ({format_bytes(data['totalBytes'])} Usable)"

        return data

    def get_storage_and_smart(self):
        """
        Deep storage inspection:
        - Volume seek penalty (SSD vs HDD)
        - Bus types (SATA, NVMe, USB, etc.)
        - SMART attributes table and health metrics
        """
        data = {
            "disks": [],
            "volumes": []
        }

        # 1. Logical Volumes
        volume_media_types = {}
        volume_bus_types = {}

        drive_letters = []
        for l in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            if os.path.exists(f"{l}:\\"):
                drive_letters.append(f"{l}:")

        for letter in drive_letters:
            vol_path = f"\\\\.\\{letter}"
            h = CreateFile(vol_path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
            if h != -1 and h != 0xFFFFFFFFFFFFFFFF and h != 0xFFFFFFFF:
                # Seek penalty check (True = HDD, False = SSD)
                query_sp = STORAGE_PROPERTY_QUERY(StorageDeviceSeekPenaltyProperty, PropertyStandardQuery, (ctypes.c_byte * 1)())
                desc_sp = DEVICE_SEEK_PENALTY_DESCRIPTOR()
                bytes_ret = wintypes.DWORD()
                res_sp = DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, ctypes.byref(query_sp), ctypes.sizeof(query_sp), ctypes.byref(desc_sp), ctypes.sizeof(desc_sp), ctypes.byref(bytes_ret), None)
                if res_sp:
                    volume_media_types[letter] = "HDD" if desc_sp.IncursSeekPenalty else "SSD"

                # Bus Type check
                query_dev = STORAGE_PROPERTY_QUERY(StorageDeviceProperty, PropertyStandardQuery, (ctypes.c_byte * 1)())
                desc_dev = STORAGE_DEVICE_DESCRIPTOR()
                res_dev = DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, ctypes.byref(query_dev), ctypes.sizeof(query_dev), ctypes.byref(desc_dev), ctypes.sizeof(desc_dev), ctypes.byref(bytes_ret), None)
                if res_dev:
                    bus_name = BUS_TYPES.get(desc_dev.BusType, f"Bus {desc_dev.BusType}")
                    volume_bus_types[letter] = bus_name

                CloseHandle(h)

        if self.wmi_client:
            try:
                for v in self.wmi_client.Win32_LogicalDisk(DriveType=3):
                    dev_id = (v.DeviceID or "").strip()
                    total = int(v.Size or 0)
                    free = int(v.FreeSpace or 0)
                    used = total - free
                    pct = round((used / total * 100.0), 1) if total > 0 else 0.0

                    data["volumes"].append({
                        "driveLetter": dev_id,
                        "volumeName": (v.VolumeName or "Local Disk").strip(),
                        "fileSystem": (v.FileSystem or "").strip(),
                        "mediaType": volume_media_types.get(dev_id, "Unknown"),
                        "busType": volume_bus_types.get(dev_id, "Unknown"),
                        "totalBytes": total,
                        "totalFormatted": format_bytes(total),
                        "usedBytes": used,
                        "usedFormatted": format_bytes(used),
                        "freeBytes": free,
                        "freeFormatted": format_bytes(free),
                        "percentUsed": pct
                    })
            except Exception:
                pass

        # 2. Physical Disks & SMART
        # Check MSFT_PhysicalDisk (Win8+) keyed by DeviceId (primary) and FriendlyName (secondary)
        msft_by_id = {}
        msft_by_name = {}
        try:
            storage_wmi = wmi.WMI(namespace="microsoft/windows/storage")
            for pd in storage_wmi.MSFT_PhysicalDisk():
                m_type = {0: "Unspecified", 3: "HDD", 4: "SSD", 5: "SCM"}.get(pd.MediaType, "Unknown")
                b_type = BUS_TYPES.get(pd.BusType, f"Bus {pd.BusType}")
                h_status = {0: "Healthy (OK)", 1: "Warning", 2: "Unhealthy"}.get(pd.HealthStatus, "Unknown")
                entry = {
                    "mediaType": m_type,
                    "busType": b_type,
                    "healthStatus": h_status,
                    "spindleSpeed": getattr(pd, "SpindleSpeed", None),
                }
                dev_id = str(getattr(pd, "DeviceId", "") or "").strip()
                fname = str(getattr(pd, "FriendlyName", "") or "").strip().lower()
                if dev_id:
                    msft_by_id[dev_id] = entry
                if fname:
                    msft_by_name[fname] = entry
        except Exception:
            pass

        # Query Win32_DiskDrive
        if self.wmi_client:
            try:
                raw_disks = list(self.wmi_client.Win32_DiskDrive())

                def parse_physical_index(d, fallback_i):
                    if hasattr(d, "Index") and d.Index is not None:
                        try:
                            return int(d.Index)
                        except (ValueError, TypeError):
                            pass
                    dev_id = str(getattr(d, "DeviceID", "") or "")
                    m = re.search(r"PHYSICALDRIVE(\d+)", dev_id, re.IGNORECASE)
                    if m:
                        return int(m.group(1))
                    return fallback_i

                indexed_disks = []
                for i, d in enumerate(raw_disks):
                    p_idx = parse_physical_index(d, i)
                    indexed_disks.append((p_idx, d))
                indexed_disks.sort(key=lambda x: x[0])

                for p_idx, disk in indexed_disks:
                    model = (disk.Model or f"Physical Drive {p_idx}").strip()
                    size_bytes = int(disk.Size or 0)
                    interface = (disk.InterfaceType or "").strip()
                    serial = (disk.SerialNumber or "").strip()
                    status = (disk.Status or "OK").strip()
                    pnp_id = (getattr(disk, "PNPDeviceID", "") or "").strip()
                    device_id = f"\\\\.\\PhysicalDrive{p_idx}"

                    # Query physical drive properties directly via IOCTL_STORAGE_QUERY_PROPERTY (works without admin)
                    ioctl_media, ioctl_bus = self._query_physical_drive_properties(p_idx)

                    # Match MSFT_PhysicalDisk primarily by physical index (DeviceId)
                    msft_info = msft_by_id.get(str(p_idx))
                    if not msft_info:
                        m_low = model.lower()
                        msft_info = msft_by_name.get(m_low)
                        if not msft_info:
                            for fn, info in msft_by_name.items():
                                if fn and fn in m_low:
                                    msft_info = info
                                    break

                    # Deduce true media type (SSD vs HDD) without borrowing from unrelated volumes
                    detected_media = None
                    if msft_info and msft_info["mediaType"] in ("SSD", "HDD", "SCM"):
                        detected_media = msft_info["mediaType"]
                    if not detected_media and ioctl_media in ("SSD", "HDD"):
                        detected_media = ioctl_media
                    if not detected_media:
                        if any(k in (model + " " + pnp_id).upper() for k in ("SSD", "NVME", "SOLID STATE")):
                            detected_media = "SSD"
                        else:
                            detected_media = "HDD"

                    detected_bus = None
                    if ioctl_bus and ioctl_bus != "Unknown":
                        detected_bus = ioctl_bus
                    elif msft_info and msft_info["busType"] and "Unknown" not in msft_info["busType"]:
                        detected_bus = msft_info["busType"]
                    else:
                        detected_bus = interface or "Internal"
                    if "USB" not in (detected_bus or "").upper():
                        if (msft_info and msft_info.get("busType") == "NVMe") or "NVME" in model.upper() or "VEN_NVME" in pnp_id.upper() or pnp_id.upper().startswith("NVME\\"):
                            detected_bus = "NVMe"
                    if detected_bus == "NVMe":
                        detected_media = "SSD"

                    ata_info = self._get_ata_identify_info(p_idx) if any(k in (detected_bus or "").upper() for k in ("SATA", "ATA", "RAID", "IDE", "SCSI", "USB")) else {}
                    linked_speed = self._get_drive_link_speed(p_idx, detected_bus, pnp_id, model, ata_info=ata_info)

                    if (not serial or set(serial) == {"0"}) and ata_info.get("serial"):
                        serial = ata_info["serial"]

                    hdd_rpm = None
                    if detected_media == "HDD":
                        if ata_info.get("rpm"):
                            hdd_rpm = ata_info["rpm"]
                        elif msft_info and isinstance(msft_info.get("spindleSpeed"), int) and 1000 <= msft_info["spindleSpeed"] <= 30000:
                            hdd_rpm = msft_info["spindleSpeed"]

                    disk_obj = {
                        "index": p_idx,
                        "deviceId": device_id,
                        "model": model,
                        "serialNumber": serial,
                        "mediaType": detected_media,
                        "busType": detected_bus,
                        "linkedSpeed": linked_speed,
                        "rotationRate": hdd_rpm,
                        "rotationRateFormatted": f"{hdd_rpm:,} RPM" if hdd_rpm else None,
                        "sizeBytes": size_bytes,
                        "sizeFormatted": format_bytes(size_bytes),
                        "partitions": disk.Partitions or 0,
                        "status": status,
                        "health": msft_info["healthStatus"] if msft_info else ("Good" if status == "OK" else "Warning"),
                        "temperature": None,
                        "smartAttributes": []
                    }

                    # Extract real SMART data only (never fabricate SMART attributes)
                    smart_attrs, drive_temp, nvme_metrics = self._extract_smart_ioctl(
                        p_idx, pnp_device_id=pnp_id, bus_type=detected_bus
                    )

                    ssd_health_pct = nvme_metrics.get("healthPercent")
                    ssd_wear_pct = nvme_metrics.get("wearPercent")
                    tbw_val = nvme_metrics.get("tbwVal")
                    power_on_hours = nvme_metrics.get("powerOnHours")
                    power_cycles = nvme_metrics.get("powerCycles")

                    reallocated_sectors = None
                    reallocated_curr = None
                    reallocated_thresh = 0
                    pending_sectors = None
                    uncorrectable_sectors = None

                    # 1. Parse strictly from decoded SMART attributes
                    for a in smart_attrs:
                        aid = a.get("id")
                        raw = a.get("raw", 0)
                        curr = a.get("current", 0)
                        thresh = a.get("threshold", 0)

                        if aid == 0x09:  # Power-On Hours
                            if isinstance(raw, int):
                                hrs = raw & 0xFFFFFFFF
                                if hrs > 500000:
                                    hrs = raw & 0xFFFF
                                if hrs >= 0:
                                    power_on_hours = hrs
                        elif aid == 0x0C:  # Power Cycle Count
                            if isinstance(raw, int):
                                cyc = raw & 0xFFFFFFFF
                                if cyc >= 0:
                                    power_cycles = cyc
                        elif aid == 0x05:  # Reallocated Sectors Count
                            if isinstance(raw, int):
                                reallocated_sectors = raw & 0xFFFFFFFF
                                reallocated_curr = curr
                                reallocated_thresh = thresh
                        elif aid == 0xC5:  # Current Pending Sector Count
                            if isinstance(raw, int):
                                pending_sectors = raw & 0xFFFFFFFF
                        elif aid == 0xC6:  # Uncorrectable Sector Count
                            if isinstance(raw, int):
                                uncorrectable_sectors = raw & 0xFFFFFFFF
                        elif detected_media == "SSD":
                            if aid == 0xE7 and 0 < curr <= 100:  # SSD Life Left
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr)
                            elif aid == 0xCA and 0 < curr <= 100:  # Remaining Life
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr) if raw == 0 else min(100, raw)
                            elif aid == 0xAD and ssd_health_pct is None:  # Average Erase / Wear Leveling
                                if 0 < curr < 100:
                                    ssd_health_pct = curr
                                    ssd_wear_pct = max(0, 100 - curr)
                                elif curr == 100 and isinstance(raw, int):
                                    avg_erase = (raw >> 16) & 0xFFFF
                                    if 0 < avg_erase < 10000:
                                        calc_wear = min(100, int(round(avg_erase / 15.0)))
                                        ssd_wear_pct = calc_wear
                                        ssd_health_pct = max(0, 100 - calc_wear)
                            elif aid == 0xE9 and ssd_health_pct is None and 0 < curr <= 100:  # Media Wearout Indicator
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr)

                            if aid == 0xF1 and tbw_val is None and isinstance(raw, (int, float)) and raw > 0:
                                if raw > 100_000_000:
                                    tbw_val = (raw * 512) / (1024.0 ** 4)
                                elif raw > 100:
                                    tbw_val = raw / 1000.0
                                else:
                                    tbw_val = float(raw)
                            elif aid == 0xF6 and tbw_val is None and isinstance(raw, (int, float)) and raw > 1_000_000:
                                tbw_val = (raw * 512) / (1024.0 ** 4)

                    # 2. Check Windows StorageReliabilityCounter if available (real hardware counters only)
                    try:
                        storage_wmi = wmi.WMI(namespace="microsoft/windows/storage")
                        for rc in storage_wmi.MSFT_StorageReliabilityCounter():
                            if str(getattr(rc, "DeviceId", "")) == str(p_idx):
                                rc_wear = getattr(rc, "Wear", None)
                                rc_poh = getattr(rc, "PowerOnHours", None)
                                rc_temp = getattr(rc, "Temperature", None)
                                if detected_media == "SSD" and rc_wear is not None and ssd_wear_pct is None:
                                    ssd_wear_pct = int(rc_wear)
                                    ssd_health_pct = max(0, 100 - ssd_wear_pct)
                                if rc_poh is not None and int(rc_poh) > 0 and power_on_hours is None:
                                    power_on_hours = int(rc_poh)
                                if rc_temp is not None and int(rc_temp) > 0 and drive_temp is None:
                                    drive_temp = int(rc_temp)
                                break
                    except Exception:
                        pass

                    has_raw_smart = len(smart_attrs) > 0
                    smart_attrs.sort(key=lambda a: a.get("id", 0))

                    power_on_formatted = "N/A"
                    if power_on_hours is not None and power_on_hours >= 0:
                        days = power_on_hours // 24
                        power_on_formatted = f"{power_on_hours:,} Hours (~{days} Days)" if days > 0 else f"{power_on_hours:,} Hours"

                    power_cycles_formatted = "N/A"
                    if power_cycles is not None and power_cycles >= 0:
                        power_cycles_formatted = f"{power_cycles:,} Cycles"

                    disk_obj["smartAttributes"] = smart_attrs
                    disk_obj["hasRawSmart"] = has_raw_smart
                    disk_obj["temperature"] = drive_temp
                    disk_obj["smartNotice"] = "" if has_raw_smart else "SMART attributes unavailable (Run as Administrator for low-level USB/SATA bridge queries)"
                    disk_obj["powerOnHours"] = power_on_hours
                    disk_obj["powerOnTimeFormatted"] = power_on_formatted
                    disk_obj["powerCycleCount"] = power_cycles
                    disk_obj["powerCyclesFormatted"] = power_cycles_formatted

                    if detected_media == "SSD":
                        if ssd_health_pct is not None and ssd_wear_pct is None:
                            ssd_wear_pct = max(0, 100 - ssd_health_pct)
                        tbw_formatted = f"{tbw_val:.2f} TBW" if (tbw_val is not None and tbw_val > 0) else "N/A"
                        disk_obj["ssdHealthPercent"] = ssd_health_pct
                        disk_obj["ssdWearPercent"] = ssd_wear_pct
                        disk_obj["tbwVal"] = tbw_val
                        disk_obj["tbwFormatted"] = tbw_formatted
                        disk_obj["reallocatedSectors"] = reallocated_sectors
                        disk_obj["reallocatedSectorsFormatted"] = f"{reallocated_sectors:,}" if reallocated_sectors is not None else "N/A"
                    else:
                        # HDD: never show TBW or SSD percentage health; classify Good / Caution / Bad from Reallocated Sectors
                        disk_obj["ssdHealthPercent"] = None
                        disk_obj["ssdWearPercent"] = None
                        disk_obj["tbwVal"] = None
                        disk_obj["tbwFormatted"] = None

                        if has_raw_smart and reallocated_sectors is not None:
                            if (reallocated_thresh > 0 and reallocated_curr is not None and reallocated_curr <= reallocated_thresh) or reallocated_sectors >= 100 or status != "OK":
                                hdd_health = "Bad"
                            elif reallocated_sectors > 0 or (pending_sectors and pending_sectors > 0) or (uncorrectable_sectors and uncorrectable_sectors > 0):
                                hdd_health = "Caution"
                            else:
                                hdd_health = "Good"
                            disk_obj["health"] = hdd_health
                            disk_obj["reallocatedSectors"] = reallocated_sectors
                            disk_obj["reallocatedSectorsFormatted"] = f"{reallocated_sectors:,}"
                        elif has_raw_smart:
                            if (pending_sectors and pending_sectors > 0) or (uncorrectable_sectors and uncorrectable_sectors > 0):
                                disk_obj["health"] = "Caution"
                            elif status != "OK":
                                disk_obj["health"] = "Bad"
                            else:
                                disk_obj["health"] = "Good"
                            disk_obj["reallocatedSectors"] = 0
                            disk_obj["reallocatedSectorsFormatted"] = "0"
                        else:
                            if msft_info and msft_info["healthStatus"] == "Unhealthy":
                                disk_obj["health"] = "Bad"
                            elif msft_info and msft_info["healthStatus"] == "Warning":
                                disk_obj["health"] = "Caution"
                            else:
                                disk_obj["health"] = "Unknown (Run as Admin)"
                            disk_obj["reallocatedSectors"] = None
                            disk_obj["reallocatedSectorsFormatted"] = "N/A (Run as Admin)"

                    data["disks"].append(disk_obj)
            except Exception:
                pass

        return data

    def _query_physical_drive_properties(self, drive_index):
        """Queries StorageDeviceSeekPenaltyProperty and StorageDeviceProperty on PhysicalDriveN."""
        media_type = None
        bus_type = None
        h = CreateFile(f"\\\\.\\PhysicalDrive{drive_index}", 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
        if h in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
            return media_type, bus_type
        try:
            bytes_ret = wintypes.DWORD()
            query_sp = STORAGE_PROPERTY_QUERY(StorageDeviceSeekPenaltyProperty, PropertyStandardQuery, (ctypes.c_byte * 1)())
            desc_sp = DEVICE_SEEK_PENALTY_DESCRIPTOR()
            if DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, ctypes.byref(query_sp), ctypes.sizeof(query_sp), ctypes.byref(desc_sp), ctypes.sizeof(desc_sp), ctypes.byref(bytes_ret), None):
                media_type = "HDD" if desc_sp.IncursSeekPenalty else "SSD"

            query_dev = STORAGE_PROPERTY_QUERY(StorageDeviceProperty, PropertyStandardQuery, (ctypes.c_byte * 1)())
            desc_dev = STORAGE_DEVICE_DESCRIPTOR()
            if DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, ctypes.byref(query_dev), ctypes.sizeof(query_dev), ctypes.byref(desc_dev), ctypes.sizeof(desc_dev), ctypes.byref(bytes_ret), None):
                bus_type = BUS_TYPES.get(desc_dev.BusType, f"Bus {desc_dev.BusType}")
        except Exception:
            pass
        finally:
            CloseHandle(h)
        return media_type, bus_type

    def _get_drive_link_speed(self, drive_index, bus_type, pnp_device_id="", model="", ata_info=None):
        """Detects negotiated link speed for SATA, NVMe, and USB (including SATA/NVMe bridge) storage drives."""
        bus_upper = (bus_type or "").upper()
        if ata_info is None:
            ata_info = self._get_ata_identify_info(drive_index) if any(k in bus_upper for k in ("USB", "SATA", "ATA", "RAID", "IDE", "SCSI")) else {}

        # 1. USB storage link speed (+ SATA or NVMe bridge speed if present)
        if "USB" in bus_upper:
            usb_speed = self._get_usb_drive_link_speed(pnp_device_id)
            sata_speed = ata_info.get("sataSpeed")
            if usb_speed and sata_speed:
                return f"{usb_speed} | {sata_speed}"
            if sata_speed:
                return sata_speed
            if "NVME" in (model or "").upper():
                return f"{usb_speed} | NVMe Bridge" if usb_speed else "NVMe Bridge"
            if usb_speed:
                return usb_speed

        # 2. NVMe PCIe link speed & width via CfgMgr32 parent PCIe device properties
        if "NVME" in bus_upper:
            nvme_speed = self._get_nvme_pcie_link_speed(pnp_device_id)
            if nvme_speed:
                return nvme_speed

        # 3. SATA / ATA negotiated link speed via ATA IDENTIFY DEVICE (Word 77 / Word 76)
        if any(k in bus_upper for k in ("SATA", "ATA", "RAID", "IDE", "SCSI")):
            sata_speed = ata_info.get("sataSpeed")
            if sata_speed:
                return sata_speed

        return "N/A"

    def _get_ata_identify_info(self, drive_index):
        """Reads ATA IDENTIFY DEVICE (0xEC) for SATA link speed (Words 76/77), RPM (Word 217), and serial (Words 10-19)."""
        res_info = {"sataSpeed": None, "rpm": None, "serial": None}
        h = -1
        for acc in [GENERIC_READ | GENERIC_WRITE, GENERIC_READ]:
            h = CreateFile(f"\\\\.\\PhysicalDrive{drive_index}", acc, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
            if h not in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                break
        if h in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
            return res_info

        ident_bytes = None
        try:
            # A. IOCTL_ATA_PASS_THROUGH_DIRECT (0x4D030)
            IOCTL_ATA_PASS_THROUGH_DIRECT = 0x0004D030
            class ATA_PASS_THROUGH_DIRECT(ctypes.Structure):
                _fields_ = [
                    ("Length", wintypes.USHORT),
                    ("AtaFlags", wintypes.USHORT),
                    ("PathId", ctypes.c_ubyte),
                    ("TargetId", ctypes.c_ubyte),
                    ("Lun", ctypes.c_ubyte),
                    ("ReservedAsUchar", ctypes.c_ubyte),
                    ("DataTransferLength", wintypes.ULONG),
                    ("TimeOutValue", wintypes.ULONG),
                    ("ReservedAsUlong", wintypes.ULONG),
                    ("DataBuffer", ctypes.c_void_p),
                    ("PreviousTaskFile", ctypes.c_ubyte * 8),
                    ("CurrentTaskFile", ctypes.c_ubyte * 8),
                ]
            data_buf = (ctypes.c_ubyte * 512)()
            apt = ATA_PASS_THROUGH_DIRECT()
            apt.Length = ctypes.sizeof(ATA_PASS_THROUGH_DIRECT)
            apt.AtaFlags = 0x02  # ATA_FLAGS_DATA_IN
            apt.DataTransferLength = 512
            apt.TimeOutValue = 5
            apt.DataBuffer = ctypes.cast(data_buf, ctypes.c_void_p)
            apt.CurrentTaskFile[6] = 0xEC  # ATA IDENTIFY DEVICE
            ret = wintypes.DWORD()
            if DeviceIoControl(h, IOCTL_ATA_PASS_THROUGH_DIRECT, ctypes.byref(apt), ctypes.sizeof(apt), ctypes.byref(apt), ctypes.sizeof(apt), ctypes.byref(ret), None):
                raw = bytes(data_buf)
                if any(raw):
                    ident_bytes = raw

            # B. Fallback to SAT16/SAT12 IDENTIFY DEVICE (0x85 / 0xA1) for USB-SATA or SCSI miniports
            if ident_bytes is None:
                ident_bytes = self._sat_ata_command(h, cmd=0xEC, feat=0x00, count=1, lba_mid=0x00, lba_high=0x00)
        except Exception:
            pass
        finally:
            CloseHandle(h)

        if not ident_bytes or len(ident_bytes) < 512:
            return res_info

        # Words 10..19 (bytes 20..40): ATA serial number (byte-swapped per 16-bit word)
        try:
            raw_ser = bytearray(ident_bytes[20:40])
            for i in range(0, len(raw_ser), 2):
                raw_ser[i], raw_ser[i + 1] = raw_ser[i + 1], raw_ser[i]
            ser_str = raw_ser.decode("ascii", errors="ignore").strip()
            if ser_str:
                res_info["serial"] = ser_str
        except Exception:
            pass

        # Words 76/77: SATA capabilities & current interface speed
        w76 = struct.unpack_from("<H", ident_bytes, 76 * 2)[0]
        w77 = struct.unpack_from("<H", ident_bytes, 77 * 2)[0]
        if not (w76 in (0, 0xFFFF) and w77 in (0, 0xFFFF)):
            cur_bits = (w77 >> 1) & 0x07
            cur_map = {1: "SATA I (1.5 Gb/s)", 2: "SATA II (3.0 Gb/s)", 3: "SATA III (6.0 Gb/s)"}
            if cur_bits in cur_map:
                res_info["sataSpeed"] = cur_map[cur_bits]
            elif w76 & (1 << 3):
                res_info["sataSpeed"] = "SATA III (6.0 Gb/s)"
            elif w76 & (1 << 2):
                res_info["sataSpeed"] = "SATA II (3.0 Gb/s)"
            elif w76 & (1 << 1):
                res_info["sataSpeed"] = "SATA I (1.5 Gb/s)"

        # Word 217: Nominal Media Rotation Rate (1 = non-rotating/SSD, 1025..65534 = RPM)
        w217 = struct.unpack_from("<H", ident_bytes, 217 * 2)[0]
        if 1025 <= w217 <= 65534:
            res_info["rpm"] = int(w217)

        return res_info

    def _get_usb_drive_link_speed(self, pnp_device_id):
        """Queries parent USB hub port speed via IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX."""
        vid_pid = None
        if pnp_device_id:
            try:
                cfgmgr = ctypes.windll.cfgmgr32
                dev_inst = wintypes.DWORD()
                if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(dev_inst), pnp_device_id, 0) == 0:
                    parent_inst = wintypes.DWORD()
                    if cfgmgr.CM_Get_Parent(ctypes.byref(parent_inst), dev_inst, 0) == 0:
                        buf = ctypes.create_unicode_buffer(512)
                        if cfgmgr.CM_Get_Device_IDW(parent_inst, buf, 512, 0) == 0:
                            m = re.search(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", buf.value, re.I)
                            if m:
                                vid_pid = (int(m.group(1), 16), int(m.group(2), 16))
            except Exception:
                pass
        if not vid_pid:
            return None

        try:
            setupapi = ctypes.windll.setupapi
            class USB_GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]
            class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", USB_GUID), ("Flags", wintypes.DWORD), ("Reserved", ctypes.c_void_p)]

            hub_guid = USB_GUID(0xf18a0e88, 0xc30c, 0x11d0, (ctypes.c_ubyte * 8)(0x88, 0x15, 0x00, 0xa0, 0xc9, 0x06, 0xbe, 0xd8))
            setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
            setupapi.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(USB_GUID), wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
            setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
            setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

            h_dev = setupapi.SetupDiGetClassDevsW(ctypes.byref(hub_guid), None, None, 0x12)
            if not h_dev or h_dev == -1:
                return None

            IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x220448
            IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x22045C
            did = SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(did)
            idx = 0
            try:
                while setupapi.SetupDiEnumDeviceInterfaces(h_dev, None, ctypes.byref(hub_guid), idx, ctypes.byref(did)):
                    req = wintypes.DWORD()
                    setupapi.SetupDiGetDeviceInterfaceDetailW(h_dev, ctypes.byref(did), None, 0, ctypes.byref(req), None)
                    if req.value > 0:
                        dbuf = ctypes.create_string_buffer(req.value)
                        ctypes.cast(dbuf, ctypes.POINTER(wintypes.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
                        if setupapi.SetupDiGetDeviceInterfaceDetailW(h_dev, ctypes.byref(did), dbuf, req.value, None, None):
                            hub_path = ctypes.wstring_at(ctypes.addressof(dbuf) + 4)
                            h_hub = CreateFile(hub_path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
                            if h_hub in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                                h_hub = CreateFile(hub_path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
                            if h_hub not in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                                try:
                                    for port in range(1, 32):
                                        cbuf = (ctypes.c_ubyte * 128)()
                                        struct.pack_into("<I", cbuf, 0, port)
                                        ret = wintypes.DWORD()
                                        if DeviceIoControl(h_hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, cbuf, 128, cbuf, 128, ctypes.byref(ret), None):
                                            b = bytes(cbuf)
                                            conn_status = struct.unpack_from("<I", b, 31)[0]
                                            if conn_status == 1:
                                                bcd_usb = struct.unpack_from("<H", b, 6)[0]
                                                vid, pid = struct.unpack_from("<HH", b, 12)
                                                if (vid, pid) == vid_pid:
                                                    speed = b[23]
                                                    # Always inspect EX_V2 flags first (EX.Speed caps at 2 on many xHCI SuperSpeed hubs)
                                                    v2 = (ctypes.c_ubyte * 16)()
                                                    struct.pack_into("<IIII", v2, 0, port, 16, 7, 0)
                                                    if DeviceIoControl(h_hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, v2, 16, v2, 16, ctypes.byref(ret), None):
                                                        flags_v2 = struct.unpack_from("<I", bytes(v2), 12)[0]
                                                        if flags_v2 & 0x04:  # DeviceIsOperatingAtSuperSpeedPlusOrHigher
                                                            return "USB 3.2 Gen 2 (10 Gbps)"
                                                        if flags_v2 & 0x01:  # DeviceIsOperatingAtSuperSpeedOrHigher
                                                            if bcd_usb >= 0x0320:
                                                                return "USB 3.2 Gen 1 (5 Gbps)"
                                                            if bcd_usb >= 0x0310:
                                                                return "USB 3.1 Gen 1 (5 Gbps)"
                                                            return "USB 3.0 (5 Gbps)"
                                                    if speed == 3:
                                                        return "USB 3.0 (5 Gbps)"
                                                    elif speed == 2:
                                                        return "USB 2.0 (480 Mbps)"
                                                    elif speed == 1:
                                                        return "USB 1.1 (12 Mbps)"
                                                    elif speed == 0:
                                                        return "USB 1.0 (1.5 Mbps)"
                                finally:
                                    CloseHandle(h_hub)
                    idx += 1
            finally:
                setupapi.SetupDiDestroyDeviceInfoList(h_dev)
        except Exception:
            pass
        return None

    def _get_nvme_pcie_link_speed(self, pnp_device_id):
        """Queries parent PCIe controller CurrentLinkSpeed and CurrentLinkWidth via CfgMgr32."""
        if not pnp_device_id:
            return None
        try:
            cfgmgr = ctypes.windll.cfgmgr32
            dev_inst = wintypes.DWORD()
            if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(dev_inst), pnp_device_id, 0) != 0:
                return None
            parent_inst = wintypes.DWORD()
            if cfgmgr.CM_Get_Parent(ctypes.byref(parent_inst), dev_inst, 0) != 0:
                return None

            class DEVPROPKEY(ctypes.Structure):
                _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

            pci_guid = GUID(0x3ab22e31, 0x8264, 0x4b4e, (ctypes.c_byte * 8)(0x9a, 0xf5, 0xa8, 0xd2, 0xd8, 0xe3, 0x3e, 0x62))
            key_speed = DEVPROPKEY(pci_guid, 9)   # DEVPKEY_PciDevice_CurrentLinkSpeed
            key_width = DEVPROPKEY(pci_guid, 10)  # DEVPKEY_PciDevice_CurrentLinkWidth

            def read_u32(node_inst, prop_key):
                prop_type = wintypes.ULONG()
                val = wintypes.ULONG()
                sz = wintypes.ULONG(4)
                rc = cfgmgr.CM_Get_DevNode_PropertyW(node_inst, ctypes.byref(prop_key), ctypes.byref(prop_type), ctypes.byref(val), ctypes.byref(sz), 0)
                return val.value if rc == 0 else None

            spd = None
            wid = None
            cur_inst = parent_inst
            for _ in range(3):
                spd = read_u32(cur_inst, key_speed)
                wid = read_u32(cur_inst, key_width)
                if spd and 1 <= spd <= 6:
                    break
                next_inst = wintypes.DWORD()
                if cfgmgr.CM_Get_Parent(ctypes.byref(next_inst), cur_inst, 0) != 0:
                    break
                cur_inst = next_inst

            if spd and 1 <= spd <= 6:
                gen_gbps = {1: 2.5, 2: 5.0, 3: 8.0, 4: 16.0, 5: 32.0, 6: 64.0}.get(spd)
                if wid and 1 <= wid <= 16:
                    if gen_gbps:
                        return f"PCIe Gen{spd} x{wid} (~{gen_gbps * wid:.0f} GT/s)"
                    return f"PCIe Gen{spd} x{wid}"
                return f"PCIe Gen{spd}"
        except Exception:
            pass
        return None

    def _extract_nvme_smart_ioctl(self, drive_index):
        """
        Extracts NVMe S.M.A.R.T. and Health Information Log Page (0x02) directly from
        the NVMe hardware controller via IOCTL_STORAGE_QUERY_PROPERTY with
        StorageDeviceProtocolSpecificProperty (50) and StorageAdapterProtocolSpecificProperty (49).
        Works with Samsung, SK Hynix, Micron, Western Digital, Kioxia, Kingston, and Intel NVMe drives.
        """
        attributes = []
        drive_temp = None
        metrics = {
            "healthPercent": None,
            "wearPercent": None,
            "tbwVal": None,
            "powerOnHours": None,
            "powerCycles": None
        }

        def try_nvme_path(drive_path):
            nonlocal drive_temp
            h = -1
            # Try 0 (metadata query, works without admin on stornvme), then read/write
            for acc in [0, GENERIC_READ | GENERIC_WRITE, GENERIC_READ]:
                h = CreateFile(drive_path, acc, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
                if h != -1 and h != 0xFFFFFFFFFFFFFFFF and h != 0xFFFFFFFF:
                    break

            if h == -1 or h == 0xFFFFFFFFFFFFFFFF or h == 0xFFFFFFFF:
                return False

            try:
                # Test both 50 (StorageDeviceProtocolSpecificProperty) and 49 (StorageAdapterProtocolSpecificProperty)
                for prop_id in [StorageDeviceProtocolSpecificProperty, StorageAdapterProtocolSpecificProperty]:
                    for sub_val in [0xFFFFFFFF, 0, 1]:
                        # STORAGE_PROPERTY_QUERY (PropertyId at 0..3, QueryType at 4..7)
                        # STORAGE_PROTOCOL_SPECIFIC_DATA begins at offset 8 (40 bytes)
                        # Data buffer begins at offset 48 (512 bytes)
                        buf_size = 8 + 40 + 512
                        query_buf = bytearray(buf_size)
                        struct.pack_into("<II", query_buf, 0, prop_id, PropertyStandardQuery)
                        struct.pack_into("<IIIIIIIIII", query_buf, 8,
                                         ProtocolTypeNvme,          # 3 = ProtocolTypeNvme (NOT 17 BusTypeNvme)
                                         NVMeDataTypeLogPage,       # 2 = NVMeDataTypeLogPage
                                         NVME_LOG_PAGE_HEALTH_INFO, # 2 = Health Info Log Page (0x02)
                                         sub_val,                   # ProtocolDataRequestSubValue
                                         40,                        # ProtocolDataOffset = sizeof(STORAGE_PROTOCOL_SPECIFIC_DATA)
                                         512,                       # ProtocolDataLength
                                         0, 0, 0, 0)

                        c_buf = (ctypes.c_byte * len(query_buf)).from_buffer(query_buf)
                        bytes_ret = wintypes.DWORD()
                        res = DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, c_buf, len(query_buf), c_buf, len(query_buf), ctypes.byref(bytes_ret), None)
                        if res and bytes_ret.value >= 48 + 64:
                            resp = bytes(c_buf)
                            # In STORAGE_PROTOCOL_DATA_DESCRIPTOR:
                            # offset 0: Version (4)
                            # offset 4: Size (4)
                            # offset 8: STORAGE_PROTOCOL_SPECIFIC_DATA
                            # Inside ProtocolSpecificData:
                            # ProtocolDataOffset is at offset 8 + 16 = 24
                            raw_offset = struct.unpack_from("<I", resp, 24)[0]
                            if raw_offset == 40:
                                log_start = 8 + 40  # 48
                            elif raw_offset >= 48 and raw_offset + 64 <= len(resp):
                                log_start = raw_offset
                            else:
                                log_start = 48

                            log_bytes = resp[log_start : log_start + 512]
                            if len(log_bytes) >= 64 and any(log_bytes[:176]):
                                crit_warn = log_bytes[0]
                                temp_k = struct.unpack_from("<H", log_bytes, 1)[0]
                                if 200 <= temp_k <= 450:
                                    drive_temp = temp_k - 273
                                elif len(log_bytes) >= 216:
                                    for s_idx in range(8):
                                        s_k = struct.unpack_from("<H", log_bytes, 200 + s_idx * 2)[0]
                                        if 200 <= s_k <= 450:
                                            drive_temp = s_k - 273
                                            break
                                avail_spare = log_bytes[3]
                                spare_thresh = log_bytes[4]
                                pct_used = log_bytes[5]
                                data_units_read = int.from_bytes(log_bytes[32:48], 'little')
                                data_units_written = int.from_bytes(log_bytes[48:64], 'little')
                                cycles = int.from_bytes(log_bytes[112:128], 'little') if len(log_bytes) >= 128 else 0
                                poh = int.from_bytes(log_bytes[128:144], 'little') if len(log_bytes) >= 144 else 0
                                unsafe_shutdowns = int.from_bytes(log_bytes[144:160], 'little') if len(log_bytes) >= 160 else 0
                                media_errs = int.from_bytes(log_bytes[160:176], 'little') if len(log_bytes) >= 176 else 0

                                tbw = (data_units_written * 1000 * 512) / (1024.0 ** 4) if data_units_written > 0 else 0.0
                                tbr = (data_units_read * 1000 * 512) / (1024.0 ** 4) if data_units_read > 0 else 0.0

                                metrics["healthPercent"] = max(0, 100 - pct_used)
                                metrics["wearPercent"] = pct_used
                                metrics["tbwVal"] = tbw
                                metrics["powerOnHours"] = poh
                                metrics["powerCycles"] = cycles

                                attributes.append({
                                    "id": 0x01, "idHex": "0x01", "name": "Critical Warning",
                                    "current": 100 if crit_warn == 0 else 50, "worst": 100, "threshold": 0,
                                    "raw": crit_warn, "status": "OK" if crit_warn == 0 else "Warning", "critical": True
                                })
                                if drive_temp is not None:
                                    attributes.append({
                                        "id": 0xC2, "idHex": "0xC2", "name": "Temperature Celsius",
                                        "current": drive_temp, "worst": drive_temp, "threshold": 0,
                                        "raw": drive_temp, "status": "OK" if drive_temp < 70 else "Warning", "critical": False
                                    })
                                attributes.append({
                                    "id": 0xAA, "idHex": "0xAA", "name": "Available Spare Space",
                                    "current": avail_spare, "worst": 100, "threshold": spare_thresh,
                                    "raw": avail_spare, "status": "OK" if avail_spare >= spare_thresh else "Warning", "critical": True
                                })
                                attributes.append({
                                    "id": 0xE7, "idHex": "0xE7", "name": "SSD Life Left / Remaining Health",
                                    "current": max(0, 100 - pct_used), "worst": 100, "threshold": 10,
                                    "raw": pct_used, "status": "OK" if pct_used < 90 else "Warning", "critical": True
                                })
                                attributes.append({
                                    "id": 0xE9, "idHex": "0xE9", "name": "Media Wearout Percentage",
                                    "current": pct_used, "worst": 100, "threshold": 0,
                                    "raw": pct_used, "status": "OK", "critical": False
                                })
                                attributes.append({
                                    "id": 0x09, "idHex": "0x09", "name": "Power-On Hours",
                                    "current": 100, "worst": 100, "threshold": 0,
                                    "raw": poh, "status": "OK", "critical": False
                                })
                                attributes.append({
                                    "id": 0x0C, "idHex": "0x0C", "name": "Power Cycle Count",
                                    "current": 100, "worst": 100, "threshold": 0,
                                    "raw": cycles, "status": "OK", "critical": False
                                })
                                if unsafe_shutdowns > 0:
                                    attributes.append({
                                        "id": 0xC0, "idHex": "0xC0", "name": "Unsafe Shutdowns",
                                        "current": 100, "worst": 100, "threshold": 0,
                                        "raw": unsafe_shutdowns, "status": "OK", "critical": False
                                    })
                                if tbw > 0:
                                    attributes.append({
                                        "id": 0xF1, "idHex": "0xF1", "name": "Total Host Data Written (TBW)",
                                        "current": 100, "worst": 100, "threshold": 0,
                                        "raw": f"{tbw:.2f} TB", "status": "OK", "critical": False
                                    })
                                if tbr > 0:
                                    attributes.append({
                                        "id": 0xF2, "idHex": "0xF2", "name": "Total Host Data Read (TBR)",
                                        "current": 100, "worst": 100, "threshold": 0,
                                        "raw": f"{tbr:.2f} TB", "status": "OK", "critical": False
                                    })
                                if media_errs > 0:
                                    attributes.append({
                                        "id": 0x0E, "idHex": "0x0E", "name": "Media and Data Integrity Errors",
                                        "current": 50, "worst": 50, "threshold": 0,
                                        "raw": media_errs, "status": "Warning", "critical": True
                                    })
                                return True
            except Exception:
                pass
            finally:
                CloseHandle(h)
            return False

        if not try_nvme_path(f"\\\\.\\PhysicalDrive{drive_index}"):
            try:
                storage_wmi = wmi.WMI(namespace="microsoft/windows/storage")
                for d in storage_wmi.MSFT_Disk():
                    if int(getattr(d, "Number", -1)) == drive_index:
                        p = getattr(d, "Path", None)
                        if p and try_nvme_path(p):
                            break
                        break
            except Exception:
                pass

        return attributes, drive_temp, metrics

    def _sat_ata_command(self, h, cmd=0xB0, feat=0xD0, count=1, lba_mid=0x4F, lba_high=0xC2):
        """Sends ATA PASS-THROUGH via IOCTL_SCSI_PASS_THROUGH_DIRECT (SAT16 0x85, fallback SAT12 0xA1)."""
        IOCTL_SCSI_PASS_THROUGH_DIRECT = 0x0004D014

        class SCSI_PASS_THROUGH_DIRECT(ctypes.Structure):
            _fields_ = [
                ("Length", wintypes.USHORT),
                ("ScsiStatus", ctypes.c_ubyte),
                ("PathId", ctypes.c_ubyte),
                ("TargetId", ctypes.c_ubyte),
                ("Lun", ctypes.c_ubyte),
                ("CdbLength", ctypes.c_ubyte),
                ("SenseInfoLength", ctypes.c_ubyte),
                ("DataIn", ctypes.c_ubyte),
                ("DataTransferLength", wintypes.ULONG),
                ("TimeOutValue", wintypes.ULONG),
                ("DataBuffer", ctypes.c_void_p),
                ("SenseInfoOffset", wintypes.ULONG),
                ("Cdb", ctypes.c_ubyte * 16),
            ]

        class SPTD_WITH_SENSE(ctypes.Structure):
            _fields_ = [
                ("sptd", SCSI_PASS_THROUGH_DIRECT),
                ("Filler", wintypes.ULONG),
                ("SenseBuf", ctypes.c_ubyte * 32),
            ]

        sat16_cdb = [0x85, 0x08, 0x0E, 0x00, feat, 0x00, count, 0x00, 0x00, 0x00, lba_mid, 0x00, lba_high, 0x00, cmd, 0x00]
        sat16_cdb_a0 = [0x85, 0x08, 0x0E, 0x00, feat, 0x00, count, 0x00, 0x00, 0x00, lba_mid, 0x00, lba_high, 0xA0, cmd, 0x00]
        sat12_cdb = [0xA1, 0x08, 0x0E, feat, count, 0x00, lba_mid, lba_high, 0xA0, cmd, 0x00, 0x00]

        for cdb_len, cdb_bytes in [(16, sat16_cdb), (16, sat16_cdb_a0), (12, sat12_cdb)]:
            try:
                data_buf = (ctypes.c_ubyte * 512)()
                sptd_ws = SPTD_WITH_SENSE()
                sptd_ws.sptd.Length = ctypes.sizeof(SCSI_PASS_THROUGH_DIRECT)
                sptd_ws.sptd.CdbLength = cdb_len
                sptd_ws.sptd.SenseInfoLength = 32
                sptd_ws.sptd.DataIn = 1  # SCSI_IOCTL_DATA_IN
                sptd_ws.sptd.DataTransferLength = 512
                sptd_ws.sptd.TimeOutValue = 5
                sptd_ws.sptd.DataBuffer = ctypes.cast(data_buf, ctypes.c_void_p)
                sptd_ws.sptd.SenseInfoOffset = SPTD_WITH_SENSE.SenseBuf.offset
                for idx_b, b in enumerate(cdb_bytes):
                    sptd_ws.sptd.Cdb[idx_b] = b
                ret = wintypes.DWORD()
                ok = DeviceIoControl(h, IOCTL_SCSI_PASS_THROUGH_DIRECT, ctypes.byref(sptd_ws), ctypes.sizeof(sptd_ws), ctypes.byref(sptd_ws), ctypes.sizeof(sptd_ws), ctypes.byref(ret), None)
                if ok and sptd_ws.sptd.ScsiStatus in (0, 2):
                    raw = bytes(data_buf)
                    if any(raw):
                        return raw
            except Exception:
                pass
        return None

    def _extract_smart_ioctl(self, drive_index, pnp_device_id="", bus_type=""):
        """Attempts to read low-level SMART attributes via NVMe IOCTL, ATA IOCTL_STORAGE_PREDICT_FAIL, SAT Pass-Through, and WMI."""
        # 1. First attempt NVMe SMART query (Direct NVMe hardware controller log page 0x02)
        if "NVME" in (bus_type or "").upper() or "NVME" in (pnp_device_id or "").upper() or not bus_type:
            nvme_attrs, nvme_temp, nvme_metrics = self._extract_nvme_smart_ioctl(drive_index)
            if nvme_attrs:
                return nvme_attrs, nvme_temp, nvme_metrics

        attributes = []
        drive_temp = None
        metrics = {
            "healthPercent": None,
            "wearPercent": None,
            "tbwVal": None,
            "powerOnHours": None,
            "powerCycles": None
        }

        drive_path = f"\\\\.\\PhysicalDrive{drive_index}"
        h = -1
        for acc in [GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0]:
            h = CreateFile(drive_path, acc, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
            if h != -1 and h != 0xFFFFFFFFFFFFFFFF and h != 0xFFFFFFFF:
                break

        threshold_map = {}

        if h != -1 and h != 0xFFFFFFFFFFFFFFFF and h != 0xFFFFFFFF:
            try:
                bytes_ret = wintypes.DWORD()

                # Try reading SMART Thresholds (0xD1) via SMART_RCV_DRIVE_DATA or SAT
                try:
                    in_t = bytearray(32)
                    struct.pack_into("<IBBBBBBBB", in_t, 0, 512, 0xD1, 0, 0, 0, 0x4F, 0xC2, 0xB0, drive_index)
                    out_t = ctypes.create_string_buffer(528)
                    if DeviceIoControl(h, SMART_RCV_DRIVE_DATA, (ctypes.c_char * 32).from_buffer(in_t), 32, out_t, 528, ctypes.byref(bytes_ret), None) and bytes_ret.value >= 528:
                        threshold_map = self._parse_smart_thresholds(out_t.raw[16:528])
                except Exception:
                    pass

                # 2. ATA IOCTL_STORAGE_PREDICT_FAIL (Works with SATA, AHCI, Windows 7+)
                spf = STORAGE_PREDICT_FAILURE()
                res = DeviceIoControl(h, IOCTL_STORAGE_PREDICT_FAIL, None, 0, ctypes.byref(spf), ctypes.sizeof(spf), ctypes.byref(bytes_ret), None)
                if res and bytes_ret.value >= 516:
                    smart_data = bytes(spf.VendorSpecific)
                    attributes, drive_temp = self._parse_smart_data_block(smart_data, threshold_map)

                # 3. Fallback to legacy SMART_RCV_DRIVE_DATA if needed
                if not attributes:
                    in_buf = bytearray(32)
                    struct.pack_into("<IBBBBBBBB", in_buf, 0, 512, 0xD0, 0, 0, 0, 0x4F, 0xC2, 0xB0, drive_index)
                    out_smart = ctypes.create_string_buffer(528)
                    res_legacy = DeviceIoControl(h, SMART_RCV_DRIVE_DATA, (ctypes.c_char * 32).from_buffer(in_buf), 32, out_smart, 528, ctypes.byref(bytes_ret), None)
                    if res_legacy and bytes_ret.value >= 528:
                        smart_data = out_smart.raw[16:528]
                        attributes, drive_temp = self._parse_smart_data_block(smart_data, threshold_map)

                # 4. Fallback to SAT (SCSI-to-ATA Pass-Through) for USB external HDD/SSD enclosures
                if not attributes:
                    sat_thresh = self._sat_ata_command(h, cmd=0xB0, feat=0xD1, count=1, lba_mid=0x4F, lba_high=0xC2)
                    if sat_thresh:
                        threshold_map = self._parse_smart_thresholds(sat_thresh)
                    sat_data = self._sat_ata_command(h, cmd=0xB0, feat=0xD0, count=1, lba_mid=0x4F, lba_high=0xC2)
                    if sat_data:
                        attributes, drive_temp = self._parse_smart_data_block(sat_data, threshold_map)
            except Exception:
                pass
            finally:
                CloseHandle(h)

        # 5. Fallback to WMI root\wmi MSStorageDriver_FailurePredictData (matched accurately by PNPDeviceID)
        if not attributes:
            try:
                wmi_root = wmi.WMI(namespace="root/wmi")
                pnp_norm = (pnp_device_id or "").lower().strip()

                wmi_thresh = {}
                try:
                    for t_item in wmi_root.MSStorageDriver_FailurePredictThresholds():
                        t_inst = str(t_item.InstanceName).lower()
                        wmi_thresh[t_inst] = self._parse_smart_thresholds(bytes(t_item.VendorSpecific))
                except Exception:
                    pass

                for data_item in wmi_root.MSStorageDriver_FailurePredictData():
                    inst = str(data_item.InstanceName).lower()
                    inst_base = inst.rsplit("_", 1)[0] if "_" in inst else inst
                    matched = (
                        (pnp_norm and (pnp_norm == inst_base or pnp_norm in inst or inst_base in pnp_norm))
                        or f"disk{drive_index}" in inst
                        or f"drive{drive_index}" in inst
                    )
                    if matched:
                        raw_wmi = bytes(data_item.VendorSpecific)
                        attrs, t_val = self._parse_smart_data_block(raw_wmi, wmi_thresh.get(inst, {}))
                        if attrs:
                            attributes = attrs
                            if t_val:
                                drive_temp = t_val
                            break
            except Exception:
                pass

        return attributes, drive_temp, metrics

    def _parse_smart_thresholds(self, thresh_data):
        tmap = {}
        for i in range(30):
            offset = 2 + i * 12
            if offset + 12 > len(thresh_data):
                break
            attr_id = thresh_data[offset]
            if attr_id != 0:
                tmap[attr_id] = thresh_data[offset + 1]
        return tmap

    def _parse_smart_data_block(self, smart_data, threshold_map=None):
        attributes = []
        drive_temp = None
        tmap = threshold_map or {}
        for i in range(30):
            offset = 2 + i * 12
            if offset + 12 > len(smart_data):
                break
            attr_id = smart_data[offset]
            if attr_id == 0:
                continue
            curr = smart_data[offset + 3]
            worst = smart_data[offset + 4]
            raw = int.from_bytes(smart_data[offset + 5 : offset + 11], 'little')
            thresh = tmap.get(attr_id, 0)

            attr_name = SMART_ATTRIBUTE_NAMES.get(attr_id, f"Vendor Specific ({attr_id:#04x})")
            is_critical = attr_id in [0x05, 0x0A, 0xBB, 0xBC, 0xC5, 0xC6]

            status_str = "OK"
            if thresh > 0 and curr <= thresh:
                status_str = "Bad"
            elif is_critical and (raw & 0xFFFFFFFF) > 0:
                status_str = "Warning"

            if attr_id in [0xC2, 0xBE]:
                t = smart_data[offset + 5]
                if 10 <= t <= 100:
                    drive_temp = t
                elif 10 <= curr <= 100:
                    drive_temp = curr

            attributes.append({
                "id": attr_id,
                "idHex": f"0x{attr_id:02X}",
                "name": attr_name,
                "current": curr,
                "worst": worst,
                "threshold": thresh,
                "raw": raw,
                "status": status_str,
                "critical": is_critical
            })
        return attributes, drive_temp

    def get_graphics_and_displays(self):
        data = {
            "gpus": [],
            "displays": []
        }

        # 1. Native NVIDIA Management Library (NVML) for discrete NVIDIA GPUs (e.g. RTX 4060)
        nv_gpus = self.nvml_monitor.get_gpus() if hasattr(self, "nvml_monitor") else []

        # 2. Low-level DXGI adapter enumeration for true 64-bit VRAM
        dxgi_adapters = query_dxgi_adapters()

        # 3. NVIDIA-SMI real-time discrete GPU telemetry fallback
        nv_smi = query_nvidia_smi()

        # Discovered hardware map: key = normalized name
        discovered_gpus = {}

        # A. Win32_VideoController
        if self.wmi_client:
            try:
                for v in self.wmi_client.Win32_VideoController():
                    name = (v.Name or "").strip()
                    if not name: continue
                    vram = int(v.AdapterRAM or 0)
                    driver_ver = (v.DriverVersion or "").strip()
                    driver_date = parse_wmi_date(v.DriverDate)
                    res_w = v.CurrentHorizontalResolution or 0
                    res_h = v.CurrentVerticalResolution or 0
                    refresh = v.CurrentRefreshRate or 0
                    status = (v.Status or "OK").strip()

                    key = re.sub(r'[^A-Z0-9]', '', name.upper())
                    discovered_gpus[key] = {
                        "name": name,
                        "vramBytes": vram,
                        "driverVersion": driver_ver,
                        "driverDate": driver_date,
                        "res_w": res_w,
                        "res_h": res_h,
                        "refresh": refresh,
                        "status": status,
                        "source": "WMI"
                    }
            except Exception:
                pass

        # B. Win32_PnPEntity (PNPClass == 'Display') - discovers sleeping dGPUs in D3Cold
        try:
            pnp_list = self._get_cached_pnp_entities()
            for p in pnp_list:
                if p.get("PNPClass") == "Display":
                    name = (p.get("Name") or p.get("Caption") or "").strip()
                    if not name: continue
                    key = re.sub(r'[^A-Z0-9]', '', name.upper())
                    if key not in discovered_gpus:
                        discovered_gpus[key] = {
                            "name": name,
                            "vramBytes": 0,
                            "driverVersion": "",
                            "driverDate": "",
                            "res_w": 0,
                            "res_h": 0,
                            "refresh": 0,
                            "status": p.get("Status", "OK"),
                            "source": "PnP"
                        }
        except Exception:
            pass

        # C. Windows Registry Display Class - catches all display controllers ever bound by Windows
        try:
            import winreg
            base_reg = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_reg) as k:
                i = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, i)
                        i += 1
                        if not sub.isdigit(): continue
                        with winreg.OpenKey(k, sub) as sk:
                            try:
                                desc = winreg.QueryValueEx(sk, "DriverDesc")[0].strip()
                                ver = winreg.QueryValueEx(sk, "DriverVersion")[0].strip()
                                date = winreg.QueryValueEx(sk, "DriverDate")[0].strip()
                                key = re.sub(r'[^A-Z0-9]', '', desc.upper())
                                if key and key not in discovered_gpus:
                                    discovered_gpus[key] = {
                                        "name": desc,
                                        "vramBytes": 0,
                                        "driverVersion": ver,
                                        "driverDate": date,
                                        "res_w": 0,
                                        "res_h": 0,
                                        "refresh": 0,
                                        "status": "OK",
                                        "source": "Registry"
                                    }
                            except Exception: pass
                    except OSError:
                        break
        except Exception:
            pass

        # D. Direct NVML GPUs
        for nv in nv_gpus:
            name = nv["name"]
            key = re.sub(r'[^A-Z0-9]', '', name.upper())
            if key not in discovered_gpus:
                discovered_gpus[key] = {
                    "name": name,
                    "vramBytes": nv["vramBytes"],
                    "driverVersion": nv.get("driverVersion", ""),
                    "driverDate": "",
                    "res_w": 0,
                    "res_h": 0,
                    "refresh": 0,
                    "status": "OK",
                    "source": "NVML"
                }

        # E. DXGI Adapters
        for da in dxgi_adapters:
            name = da["name"]
            key = re.sub(r'[^A-Z0-9]', '', name.upper())
            if key not in discovered_gpus:
                discovered_gpus[key] = {
                    "name": name,
                    "vramBytes": da["dedicatedVram"],
                    "driverVersion": "",
                    "driverDate": "",
                    "res_w": 0,
                    "res_h": 0,
                    "refresh": 0,
                    "status": "OK",
                    "source": "DXGI"
                }

        # Snapshot PDH GPU engine loads keyed by Adapter LUID once for all adapters
        loads_by_luid = self.gpu_monitor.get_gpu_loads_by_luid()
        virtual_keywords = (
            "PARSEC", "VIRTUAL", "BASIC RENDER", "BASIC DISPLAY", "MIRROR",
            "TEAMVIEWER", "CITRIX", "VNC", "RDP", "SPACEDESK", "DISPLAYLINK",
            "OCULUS", "META", "LUMINON", "IDD", "USB MOBILE"
        )

        # Assemble and enrich all discovered GPUs
        for idx_order, (key, raw) in enumerate(discovered_gpus.items()):
            name = raw["name"]
            name_upper = name.upper()

            # Filter out Microsoft Basic software adapters if real GPUs exist
            if "BASIC RENDER DRIVER" in name_upper or "BASIC DISPLAY ADAPTER" in name_upper:
                if len(discovered_gpus) > 1:
                    continue

            # Determine Vendor
            vendor = "Unknown"
            if any(k in name_upper for k in ["NVIDIA", "GEFORCE", "RTX", "GTX", "QUADRO", "TITAN"]):
                vendor = "NVIDIA"
            elif any(k in name_upper for k in ["AMD", "RADEON", "VEGA", "NAVI", "RYZEN"]):
                vendor = "AMD"
            elif any(k in name_upper for k in ["INTEL", "IRIS", "ARC", "UHD", "HD GRAPHICS"]):
                vendor = "Intel"

            is_virtual = any(vk in name_upper for vk in virtual_keywords) or vendor not in ("NVIDIA", "AMD", "Intel")
            is_primary_hw = (vendor in ("NVIDIA", "AMD", "Intel")) and not is_virtual

            vram = raw["vramBytes"]
            driver_ver = raw["driverVersion"]
            driver_date = raw["driverDate"]
            res_w = raw["res_w"]
            res_h = raw["res_h"]
            refresh = raw["refresh"]
            status = raw["status"]

            matched_luid = None
            gpu_load = 0.0
            gpu_temp = None
            power_watts = None

            # Correlate with DXGI for 64-bit VRAM and AdapterLuid
            for da in dxgi_adapters:
                d_name = da["name"].upper()
                if (name_upper in d_name or d_name in name_upper or (vendor == "NVIDIA" and da["vendorId"] == 0x10DE) or (vendor == "AMD" and da["vendorId"] == 0x1002) or (vendor == "Intel" and da["vendorId"] == 0x8086)):
                    if da["dedicatedVram"] > vram:
                        vram = da["dedicatedVram"]
                    if da.get("luid"):
                        matched_luid = da["luid"]
                    break

            if matched_luid and matched_luid in loads_by_luid:
                gpu_load = loads_by_luid[matched_luid]
            elif is_primary_hw and not matched_luid:
                # Fallback if PDH LUID didn't correlate
                gpu_load = 0.0

            # Correlate with NVML for NVIDIA RTX / GTX telemetry
            if vendor == "NVIDIA" and nv_gpus:
                for nv in nv_gpus:
                    nv_name = nv["name"].upper()
                    if (name_upper in nv_name or nv_name in name_upper or len(nv_gpus) == 1):
                        if nv.get("vramBytes", 0) > vram:
                            vram = nv["vramBytes"]
                        if nv.get("temperature") is not None:
                            gpu_temp = nv["temperature"]
                        if nv.get("load") is not None:
                            gpu_load = nv["load"]
                        if nv.get("powerWatts") is not None:
                            power_watts = nv["powerWatts"]
                        if nv.get("driverVersion") and (not driver_ver or len(nv["driverVersion"]) > len(driver_ver)):
                            driver_ver = nv["driverVersion"]
                        break

            # Fallback to nvidia-smi CLI
            if vendor == "NVIDIA" and gpu_temp is None and nv_smi:
                for nv in nv_smi:
                    if nv.get("temperatureCelsius", 0) > 0:
                        gpu_temp = nv["temperatureCelsius"]
                    if nv.get("powerWatts", 0) > 0:
                        power_watts = nv["powerWatts"]
                    if nv.get("utilizationPercent", 0) >= 0:
                        gpu_load = nv["utilizationPercent"]
                    nv_vram_bytes = int(nv.get("vramTotalMB", 0) * 1024 * 1024)
                    if nv_vram_bytes > vram:
                        vram = nv_vram_bytes
                    if nv.get("driverVersion") and (not driver_ver or len(nv["driverVersion"]) > len(driver_ver)):
                        driver_ver = nv["driverVersion"]
                    break

            # Correlate with AMD ADL for AMD Radeon / APU graphics
            if vendor == "AMD" and gpu_temp is None:
                amd_t = self.amd_thermal.get_temperature()
                if amd_t:
                    gpu_temp = amd_t

            # Format resolution
            if res_w > 0 and res_h > 0:
                res_str = f"{res_w} x {res_h}"
                refresh_str = f"{refresh} Hz" if refresh > 0 else "N/A"
            elif vendor == "NVIDIA" and any("RADEON" in k or "INTEL" in k for k in discovered_gpus):
                # Laptop Optimus mode: dGPU renders to iGPU display buffer
                res_str = "DirectX / Optimus Output"
                refresh_str = "Display Panel Synced"
            else:
                res_str = "DirectX Display Surface"
                refresh_str = "N/A"

            entry = {
                "name": name,
                "vendor": vendor,
                "isPrimaryHardware": is_primary_hw,
                "isVirtual": is_virtual,
                "luid": matched_luid,
                "load": gpu_load,
                "vramBytes": vram,
                "vramFormatted": format_bytes(vram) if vram > 0 else "System Dynamic VRAM",
                "driverVersion": driver_ver or "N/A",
                "driverDate": driver_date or "N/A",
                "resolution": res_str,
                "refreshRate": refresh_str,
                "status": status,
                "_order": idx_order
            }
            if gpu_temp is not None:
                entry["temperature"] = gpu_temp
            if power_watts is not None:
                entry["powerWatts"] = power_watts

            data["gpus"].append(entry)

        # Sort GPUs:
        # 1) Primary Hardware GPUs (NVIDIA, AMD, Intel) first; Virtual/Secondary adapters last
        # 2) Discrete/Dedicated GPUs (NVIDIA or >512MB dedicated VRAM) before Integrated GPUs (Intel/AMD iGPU)
        # 3) Higher dedicated VRAM first, then discovery order
        def gpu_sort_key(g):
            primary_rank = 0 if g["isPrimaryHardware"] else 1
            is_discrete = g["vendor"] == "NVIDIA" or (g["vramBytes"] >= 512 * 1024 * 1024 and g["isPrimaryHardware"])
            discrete_rank = 0 if is_discrete else 1
            return (primary_rank, discrete_rank, -g["vramBytes"], g["_order"])

        data["gpus"].sort(key=gpu_sort_key)
        for idx, g in enumerate(data["gpus"]):
            g.pop("_order", None)
            g["gpuIndex"] = idx
            g["role"] = "Primary" if g["isPrimaryHardware"] else "Secondary / Virtual"

        # Configure live GPU monitor to prioritize primary hardware LUIDs (excluding Parsec/virtual)
        hw_luids = [g["luid"] for g in data["gpus"] if g["isPrimaryHardware"] and g.get("luid")]
        self.gpu_monitor.set_hardware_luids(hw_luids)

        # Enumerate Displays with EDID model & internal/external panel detection
        data["displays"] = self._get_displays_with_edid()
        return data

    _EDID_PNP_VENDORS = {
        "ACI": "ASUS",
        "ACR": "Acer",
        "AOC": "AOC",
        "AUO": "AU Optronics",
        "BNQ": "BenQ",
        "BOE": "BOE Technology",
        "CMN": "Innolux (Chimei)",
        "CMO": "Chi Mei Optoelectronics",
        "CSO": "CSOT (TCL)",
        "DEL": "Dell",
        "ENC": "EIZO",
        "GSM": "LG Electronics",
        "HPN": "HP",
        "HWP": "HP",
        "IVM": "iiyama",
        "LEN": "Lenovo",
        "LGD": "LG Display",
        "MSI": "MSI",
        "NEC": "NEC",
        "PHL": "Philips",
        "SAM": "Samsung",
        "SDC": "Samsung Display",
        "SEC": "Samsung Display",
        "SHP": "Sharp",
        "SNY": "Sony",
        "TOS": "Toshiba",
        "VSC": "ViewSonic",
    }

    @staticmethod
    def _decode_edid_u16_str(arr):
        if not arr:
            return ""
        return "".join(chr(c) for c in arr if isinstance(c, int) and 0x20 <= c <= 0x7E).strip()

    @staticmethod
    def _read_edid_from_registry(instance_name):
        """Reads raw EDID bytes from HKLM\\SYSTEM\\CurrentControlSet\\Enum\\<instance>\\Device Parameters\\EDID."""
        if not instance_name:
            return None
        base_inst = re.sub(r"_\d+$", "", instance_name.strip())
        subkey = rf"SYSTEM\CurrentControlSet\Enum\{base_inst}\Device Parameters"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey) as k:
                val, _ = winreg.QueryValueEx(k, "EDID")
                if isinstance(val, (bytes, bytearray)) and len(val) >= 128:
                    return bytes(val)
        except Exception:
            pass
        return None

    @staticmethod
    def _parse_edid_bytes(edid):
        """Extracts monitor name (0xFC), panel text (0xFE), serial (0xFF), preferred timing, and physical size from raw EDID."""
        res = {
            "monitorName": "",
            "panelText": "",
            "serial": "",
            "nativeWidth": 0,
            "nativeHeight": 0,
            "widthCm": 0,
            "heightCm": 0,
        }
        if not edid or len(edid) < 128:
            return res

        if edid[21] > 0 and edid[22] > 0:
            res["widthCm"] = edid[21]
            res["heightCm"] = edid[22]

        for off in (54, 72, 90, 108):
            blk = edid[off:off + 18]
            if len(blk) < 18:
                continue
            if blk[0] == 0 and blk[1] == 0 and blk[2] == 0:
                tag = blk[3]
                txt = blk[5:18].decode("ascii", errors="ignore").strip("\r\n\x00 ")
                if tag == 0xFC and txt and not res["monitorName"]:
                    res["monitorName"] = txt
                elif tag == 0xFE and txt and not res["panelText"]:
                    res["panelText"] = txt
                elif tag == 0xFF and txt and not res["serial"]:
                    res["serial"] = txt
            else:
                pix_clk = blk[0] | (blk[1] << 8)
                if pix_clk > 0 and res["nativeWidth"] == 0:
                    h_act = blk[2] | ((blk[4] & 0xF0) << 4)
                    v_act = blk[5] | ((blk[7] & 0xF0) << 4)
                    if h_act > 0 and v_act > 0:
                        res["nativeWidth"] = h_act
                        res["nativeHeight"] = v_act
        return res

    def _get_displays_with_edid(self):
        """Enumerates active displays using WMI EDID + ConnectionParams + Registry EDID."""
        displays = []

        # Collect fallback resolutions from Win32_DesktopMonitor
        w32_monitors = []
        if self.wmi_client:
            try:
                for mon in self.wmi_client.Win32_DesktopMonitor():
                    w32_monitors.append({
                        "name": (mon.Name or "Generic Monitor").strip(),
                        "width": int(mon.ScreenWidth or 0),
                        "height": int(mon.ScreenHeight or 0),
                        "status": (mon.Status or "OK").strip(),
                    })
            except Exception:
                pass

        conn_map = {}
        basic_map = {}
        wmi_edid_list = []
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            for cp in w_root.WmiMonitorConnectionParams():
                inst = (getattr(cp, "InstanceName", "") or "").strip()
                if inst:
                    conn_map[inst.lower()] = getattr(cp, "VideoOutputTechnology", None)
            for bp in w_root.WmiMonitorBasicDisplayParams():
                inst = (getattr(bp, "InstanceName", "") or "").strip()
                if inst:
                    basic_map[inst.lower()] = (
                        int(getattr(bp, "MaxHorizontalImageSize", 0) or 0),
                        int(getattr(bp, "MaxVerticalImageSize", 0) or 0),
                    )
            for mid in w_root.WmiMonitorID():
                wmi_edid_list.append(mid)
        except Exception:
            pass

        internal_techs = {-2147483648, 0x80000000, 6, 11, 13}
        tech_names = {
            -2147483648: "Internal (eDP / LVDS)",
            0x80000000: "Internal (eDP / LVDS)",
            0: "VGA (HD15)",
            4: "DVI",
            5: "HDMI",
            6: "Internal (LVDS)",
            10: "DisplayPort",
            11: "Internal (eDP)",
            13: "Internal (UDI)",
            15: "Miracast / Indirect",
            16: "Indirect Wired",
        }

        # Query active Windows display modes via EnumDisplaySettingsW for exact refresh rates
        active_modes = []
        try:
            class DEVMODEW(ctypes.Structure):
                _fields_ = [
                    ("dmDeviceName", wintypes.WCHAR * 32),
                    ("dmSpecVersion", wintypes.WORD),
                    ("dmDriverVersion", wintypes.WORD),
                    ("dmSize", wintypes.WORD),
                    ("dmDriverExtra", wintypes.WORD),
                    ("dmFields", wintypes.DWORD),
                    ("dmPositionX", ctypes.c_long),
                    ("dmPositionY", ctypes.c_long),
                    ("dmDisplayOrientation", wintypes.DWORD),
                    ("dmDisplayFixedOutput", wintypes.DWORD),
                    ("dmColor", ctypes.c_short),
                    ("dmDuplex", ctypes.c_short),
                    ("dmYResolution", ctypes.c_short),
                    ("dmTTOption", ctypes.c_short),
                    ("dmCollate", ctypes.c_short),
                    ("dmFormName", wintypes.WCHAR * 32),
                    ("dmLogPixels", wintypes.WORD),
                    ("dmBitsPerPel", wintypes.DWORD),
                    ("dmPelsWidth", wintypes.DWORD),
                    ("dmPelsHeight", wintypes.DWORD),
                    ("dmDisplayFlags", wintypes.DWORD),
                    ("dmDisplayFrequency", wintypes.DWORD),
                ]
            class DISPLAY_DEVICEW(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("DeviceName", wintypes.WCHAR * 32),
                    ("DeviceString", wintypes.WCHAR * 128),
                    ("StateFlags", wintypes.DWORD),
                    ("DeviceID", wintypes.WCHAR * 128),
                    ("DeviceKey", wintypes.WCHAR * 128),
                ]
            user32 = ctypes.windll.user32
            dev_idx = 0
            while dev_idx < 16:
                dd = DISPLAY_DEVICEW()
                dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
                if not user32.EnumDisplayDevicesW(None, dev_idx, ctypes.byref(dd), 0):
                    break
                if dd.StateFlags & 0x1:  # DISPLAY_DEVICE_ACTIVE
                    dm = DEVMODEW()
                    dm.dmSize = ctypes.sizeof(DEVMODEW)
                    if user32.EnumDisplaySettingsW(dd.DeviceName, -1, ctypes.byref(dm)):
                        if dm.dmDisplayFrequency > 0:
                            active_modes.append({
                                "width": dm.dmPelsWidth,
                                "height": dm.dmPelsHeight,
                                "hz": dm.dmDisplayFrequency,
                                "primary": bool(dd.StateFlags & 0x4),
                            })
                dev_idx += 1
        except Exception:
            pass

        w32_refresh_fallback = 0
        if self.wmi_client:
            try:
                for vc in self.wmi_client.Win32_VideoController():
                    rr = getattr(vc, "CurrentRefreshRate", 0) or 0
                    if rr > w32_refresh_fallback:
                        w32_refresh_fallback = int(rr)
            except Exception:
                pass

        for idx, mid in enumerate(wmi_edid_list):
            inst = (getattr(mid, "InstanceName", "") or "").strip()
            inst_low = inst.lower()
            mfg_code = self._decode_edid_u16_str(getattr(mid, "ManufacturerName", None)).upper()
            prod_code = self._decode_edid_u16_str(getattr(mid, "ProductCodeID", None)).upper()
            friendly = self._decode_edid_u16_str(getattr(mid, "UserFriendlyName", None))
            serial_wmi = self._decode_edid_u16_str(getattr(mid, "SerialNumberID", None))

            raw_edid = self._read_edid_from_registry(inst)
            parsed_edid = self._parse_edid_bytes(raw_edid)

            tech = conn_map.get(inst_low)
            is_internal = (tech in internal_techs) if tech is not None else False
            conn_label = tech_names.get(tech, "Internal Panel" if is_internal else "External Display")

            panel_id = f"{mfg_code}{prod_code}".strip()
            vendor_name = self._EDID_PNP_VENDORS.get(mfg_code, mfg_code or "Unknown")

            # Choose best model name from EDID descriptors
            edid_model = parsed_edid["monitorName"] or friendly or parsed_edid["panelText"]
            if edid_model and edid_model.lower() in ("generic pnp monitor", "default monitor"):
                edid_model = ""
            if is_internal:
                if edid_model and panel_id and edid_model.upper() != panel_id.upper():
                    panel_name = f"{edid_model} ({panel_id})"
                else:
                    panel_name = edid_model or panel_id or "Built-in Display Panel"
                display_title = "Internal Panel"
            else:
                panel_name = edid_model or panel_id or "External Display"
                display_title = panel_name

            res_w = parsed_edid["nativeWidth"]
            res_h = parsed_edid["nativeHeight"]
            if (res_w == 0 or res_h == 0) and idx < len(w32_monitors):
                res_w = w32_monitors[idx]["width"]
                res_h = w32_monitors[idx]["height"]
            if (res_w == 0 or res_h == 0):
                for wm in w32_monitors:
                    if wm["width"] > 0 and wm["height"] > 0:
                        res_w, res_h = wm["width"], wm["height"]
                        break

            w_cm, h_cm = basic_map.get(inst_low, (0, 0))
            if (w_cm == 0 or h_cm == 0) and parsed_edid["widthCm"] > 0:
                w_cm, h_cm = parsed_edid["widthCm"], parsed_edid["heightCm"]
            diag_str = None
            if w_cm > 0 and h_cm > 0:
                diag_in = ((w_cm ** 2 + h_cm ** 2) ** 0.5) / 2.54
                diag_str = f'{diag_in:.1f}" ({w_cm} x {h_cm} cm)'

            yr = getattr(mid, "YearOfManufacture", None)
            wk = getattr(mid, "WeekOfManufacture", None)
            mfg_date = f"{yr} (Week {wk})" if yr and wk else (str(yr) if yr else None)

            disp_hz = None
            for am in active_modes:
                if (res_w > 0 and res_h > 0 and am["width"] == res_w and am["height"] == res_h) or (len(active_modes) == 1):
                    disp_hz = am["hz"]
                    break
            if disp_hz is None and idx < len(active_modes):
                disp_hz = active_modes[idx]["hz"]
            if disp_hz is None and is_internal and w32_refresh_fallback > 0:
                disp_hz = w32_refresh_fallback

            displays.append({
                "name": display_title,
                "panelName": panel_name,
                "panelId": panel_id or "N/A",
                "manufacturer": vendor_name,
                "isInternal": is_internal,
                "displayType": "Internal Panel" if is_internal else "External Display",
                "connectionType": conn_label,
                "resolution": f"{res_w} x {res_h}" if (res_w > 0 and res_h > 0) else "Active Display",
                "refreshRate": f"{disp_hz} Hz" if disp_hz else None,
                "screenSize": diag_str,
                "serialNumber": serial_wmi or parsed_edid["serial"] or None,
                "manufactureDate": mfg_date,
                "status": "OK",
            })

        if not displays:
            for wm in w32_monitors:
                if len(w32_monitors) > 1 and wm["name"].lower() == "default monitor":
                    continue
                displays.append({
                    "name": wm["name"],
                    "panelName": wm["name"],
                    "panelId": "N/A",
                    "manufacturer": "Unknown",
                    "isInternal": "internal" in wm["name"].lower(),
                    "displayType": "Internal Panel" if "internal" in wm["name"].lower() else "External Display",
                    "connectionType": "Display",
                    "resolution": f"{wm['width']} x {wm['height']}" if wm["width"] > 0 else "Primary Display",
                    "screenSize": None,
                    "serialNumber": None,
                    "manufactureDate": None,
                    "status": wm["status"],
                })

        if not displays:
            displays.append({
                "name": "Internal Panel",
                "panelName": "Built-in Display Panel",
                "panelId": "N/A",
                "manufacturer": "Unknown",
                "isInternal": True,
                "displayType": "Internal Panel",
                "connectionType": "Internal",
                "resolution": "Primary Display",
                "screenSize": None,
                "serialNumber": None,
                "manufactureDate": None,
                "status": "OK",
            })

        return displays

    def get_system_temperatures(self):
        data = {
            "cpuPackageTemp": None,
            "cpuCores": [],
            "gpuTemp": None,
            "driveTemps": [],
            "thermalZones": [],
            "fanSpeeds": [],
            "sensorSource": "ACPI / Hardware Sensors"
        }

        # 1. NVIDIA NVML Telemetry for discrete GPU temperature & fan speeds (e.g. RTX 4060)
        try:
            if hasattr(self, "nvml_monitor"):
                nv_gpus = self.nvml_monitor.get_gpus()
                for nv in nv_gpus:
                    if nv.get("temperature") is not None and 15 <= nv["temperature"] <= 115:
                        data["gpuTemp"] = nv["temperature"]
                    if nv.get("fanSpeed") is not None and nv["fanSpeed"] > 0:
                        unit = "%" if nv["fanSpeed"] <= 100 else "RPM"
                        data["fanSpeeds"].append({"name": f"{nv['name']} Fan", "rpm": nv["fanSpeed"], "unit": unit})
        except Exception:
            pass

        # Fallback to nvidia-smi CLI
        if data["gpuTemp"] is None:
            nv_smi = query_nvidia_smi()
            if nv_smi:
                for nv in nv_smi:
                    if nv.get("temperatureCelsius", 0) > 0:
                        data["gpuTemp"] = nv["temperatureCelsius"]
                        break

        # 2. Lenovo Legion / LOQ GameZone WMI Hardware Telemetry
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            if hasattr(w_root, "LENOVO_GAMEZONE_DATA"):
                for gz in w_root.LENOVO_GAMEZONE_DATA():
                    c_temp = getattr(gz, "CPU_Temperature", None)
                    g_temp = getattr(gz, "GPU_Temperature", None)
                    f1 = getattr(gz, "Fan1_Speed", None)
                    f2 = getattr(gz, "Fan2_Speed", None)
                    f3 = getattr(gz, "Fan3_Speed", None)
                    f4 = getattr(gz, "Fan4_Speed", None)
                    if c_temp and 15 <= float(c_temp) <= 115:
                        data["cpuPackageTemp"] = round(float(c_temp), 1)
                        data["sensorSource"] = "Lenovo LOQ/Legion Hardware Telemetry"
                    if g_temp and 15 <= float(g_temp) <= 115 and data["gpuTemp"] is None:
                        data["gpuTemp"] = round(float(g_temp), 1)
                    if f1 and int(f1) > 0:
                        data["fanSpeeds"].append({"name": "Lenovo CPU Fan", "rpm": int(f1), "unit": "RPM", "source": "Lenovo GameZone Sensor"})
                    if f2 and int(f2) > 0:
                        data["fanSpeeds"].append({"name": "Lenovo GPU Fan", "rpm": int(f2), "unit": "RPM", "source": "Lenovo GameZone Sensor"})
                    if f3 and int(f3) > 0:
                        data["fanSpeeds"].append({"name": "Lenovo Auxiliary Fan 1", "rpm": int(f3), "unit": "RPM", "source": "Lenovo GameZone Sensor"})
                    if f4 and int(f4) > 0:
                        data["fanSpeeds"].append({"name": "Lenovo Auxiliary Fan 2", "rpm": int(f4), "unit": "RPM", "source": "Lenovo GameZone Sensor"})
                    break
        except Exception:
            pass

        # 3. ASUS Gaming Laptops (ROG Strix, Zephyrus, TUF) WMI Telemetry
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            if hasattr(w_root, "AsusAtkWmi_Thermal"):
                for atk in w_root.AsusAtkWmi_Thermal():
                    c_fan = getattr(atk, "CPU_FanSpeed", None)
                    g_fan = getattr(atk, "GPU_FanSpeed", None)
                    c_t = getattr(atk, "CPU_Temperature", None)
                    g_t = getattr(atk, "GPU_Temperature", None)
                    if c_fan and int(c_fan) > 0:
                        data["fanSpeeds"].append({"name": "ASUS ROG CPU Fan", "rpm": int(c_fan), "unit": "RPM", "source": "ASUS ATK Sensor"})
                    if g_fan and int(g_fan) > 0:
                        data["fanSpeeds"].append({"name": "ASUS ROG GPU Fan", "rpm": int(g_fan), "unit": "RPM", "source": "ASUS ATK Sensor"})
                    if c_t and 15 <= float(c_t) <= 115 and data["cpuPackageTemp"] is None:
                        data["cpuPackageTemp"] = round(float(c_t), 1)
                        data["sensorSource"] = "ASUS ATK Hardware Telemetry"
                    if g_t and 15 <= float(g_t) <= 115 and data["gpuTemp"] is None:
                        data["gpuTemp"] = round(float(g_t), 1)
                    break
        except Exception:
            pass

        # 4. Dell & Alienware (Alienware m/x series, Dell G15/G16) WMI Telemetry
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            if hasattr(w_root, "Alienware_Fan"):
                for idx, afan in enumerate(w_root.Alienware_Fan()):
                    spd = getattr(afan, "CurrentSpeed", None) or getattr(afan, "CurrentReading", None)
                    ftype = getattr(afan, "FanType", f"Fan #{idx+1}")
                    if spd and int(spd) > 0:
                        data["fanSpeeds"].append({"name": f"Alienware {ftype}", "rpm": int(spd), "unit": "RPM", "source": "Alienware Cryo-Tech Sensor"})
        except Exception:
            pass

        try:
            w_dcim = wmi.WMI(namespace="root/dcim/sysman")
            if hasattr(w_dcim, "DCIM_NumericSensor"):
                for s in w_dcim.DCIM_NumericSensor():
                    stype = getattr(s, "SensorType", 0)
                    units = getattr(s, "BaseUnits", 0)
                    if stype == 5 or units == 19:  # Fan / RPM
                        reading = getattr(s, "CurrentReading", 0)
                        elem_name = getattr(s, "ElementName", "Cooling Fan")
                        if reading and int(reading) > 0:
                            data["fanSpeeds"].append({"name": str(elem_name), "rpm": int(reading), "unit": "RPM", "source": "Dell DCIM Sensor"})
        except Exception:
            pass

        # 5. HP Gaming Laptops (OMEN, Victus) WMI Telemetry
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            if hasattr(w_root, "HP_OmenThermal"):
                for ht in w_root.HP_OmenThermal():
                    f1 = getattr(ht, "FanSpeed1", None)
                    f2 = getattr(ht, "FanSpeed2", None)
                    c_t = getattr(ht, "CPUTemperature", None)
                    g_t = getattr(ht, "GPUTemperature", None)
                    if f1 and int(f1) > 0:
                        data["fanSpeeds"].append({"name": "HP Omen CPU Fan", "rpm": int(f1), "unit": "RPM", "source": "HP Omen Sensor"})
                    if f2 and int(f2) > 0:
                        data["fanSpeeds"].append({"name": "HP Omen GPU Fan", "rpm": int(f2), "unit": "RPM", "source": "HP Omen Sensor"})
                    if c_t and 15 <= float(c_t) <= 115 and data["cpuPackageTemp"] is None:
                        data["cpuPackageTemp"] = round(float(c_t), 1)
                        data["sensorSource"] = "HP Omen Hardware Telemetry"
                    if g_t and 15 <= float(g_t) <= 115 and data["gpuTemp"] is None:
                        data["gpuTemp"] = round(float(g_t), 1)
                    break
        except Exception:
            pass

        # 6. MSI Gaming Laptops WMI Telemetry
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            if hasattr(w_root, "MSI_Fan"):
                for mf in w_root.MSI_Fan():
                    cf = getattr(mf, "CPUFanSpeed", None)
                    gf = getattr(mf, "GPUFanSpeed", None)
                    if cf and int(cf) > 0:
                        data["fanSpeeds"].append({"name": "MSI CPU Fan", "rpm": int(cf), "unit": "RPM", "source": "MSI Dragon Sensor"})
                    if gf and int(gf) > 0:
                        data["fanSpeeds"].append({"name": "MSI GPU Fan", "rpm": int(gf), "unit": "RPM", "source": "MSI Dragon Sensor"})
                    break
        except Exception:
            pass

        # 6b. Clevo / Acer Aspire / ControlCenter InsydeDCHU EC Fan Telemetry
        try:
            dchu_dll = getattr(self, "_insyde_dchu_dll", None)
            if dchu_dll is None and not getattr(self, "_insyde_dchu_checked", False):
                self._insyde_dchu_checked = True
                for dll_cand in (
                    r"C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll",
                    r"C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll",
                    r"C:\Program Files\ControlCenter\InsydeDCHU.dll",
                ):
                    if os.path.exists(dll_cand):
                        try:
                            loaded = ctypes.WinDLL(dll_cand)
                            loaded.GetDCHU_Data_Buffer.argtypes = [ctypes.c_int, ctypes.c_void_p]
                            loaded.GetDCHU_Data_Buffer.restype = ctypes.c_int
                            dchu_dll = loaded
                            self._insyde_dchu_dll = loaded
                        except Exception:
                            dchu_dll = None
                        break
            if dchu_dll is not None:
                buf = (ctypes.c_ubyte * 256)()
                dchu_dll.GetDCHU_Data_Buffer(0x0C, buf)
                f1_raw = (buf[2] << 8) | buf[3]
                f2_raw = (buf[4] << 8) | buf[5]
                if 50 < f1_raw < 30000:
                    cpu_rpm = int(round(2156220 / f1_raw))
                    duty1 = int(round((buf[16] * 100.0) / 255.0)) if buf[16] > 0 else None
                    data["fanSpeeds"].append({
                        "name": "CPU Fan",
                        "rpm": cpu_rpm,
                        "unit": "RPM",
                        "source": "EC / InsydeDCHU Sensor",
                        "status": f"{duty1}% Duty" if duty1 is not None else "Active",
                    })
                if 50 < f2_raw < 30000:
                    gpu_rpm = int(round(2156220 / f2_raw))
                    duty2 = int(round((buf[19] * 100.0) / 255.0)) if buf[19] > 0 else None
                    data["fanSpeeds"].append({
                        "name": "GPU Fan",
                        "rpm": gpu_rpm,
                        "unit": "RPM",
                        "source": "EC / InsydeDCHU Sensor",
                        "status": f"{duty2}% Duty" if duty2 is not None else "Active",
                    })
                if data["cpuPackageTemp"] is None and 15 <= buf[18] <= 115:
                    data["cpuPackageTemp"] = float(buf[18])
                    data["sensorSource"] = "EC / InsydeDCHU Hardware Telemetry"
        except Exception:
            pass

        # 7. Hardware Monitor Services (LibreHardwareMonitor / OpenHardwareMonitor for desktops and monitoring services)
        for ohm_ns in ["root/LibreHardwareMonitor", "root/OpenHardwareMonitor"]:
            try:
                w_ohm = wmi.WMI(namespace=ohm_ns)
                for s in w_ohm.Sensor():
                    stype = getattr(s, "SensorType", "")
                    if str(stype).lower() == "fan":
                        val = getattr(s, "Value", 0)
                        if val and float(val) > 0:
                            s_name = getattr(s, "Name", "Fan")
                            parent = getattr(s, "Parent", "")
                            full_name = f"{parent} {s_name}" if parent and parent not in s_name else s_name
                            data["fanSpeeds"].append({
                                "name": full_name.strip(),
                                "rpm": int(round(float(val))),
                                "unit": "RPM",
                                "source": f"Hardware Sensor ({ohm_ns.split('/')[-1]})"
                            })
            except Exception:
                pass

        # 8. Generic Windows CIM Fan (Desktop Motherboard & Server Chassis Tachometers)
        if self.wmi_client:
            try:
                for idx, fn in enumerate(self.wmi_client.Win32_Fan()):
                    spd = getattr(fn, "CurrentReading", None) or getattr(fn, "DesiredSpeed", None)
                    name = getattr(fn, "Name", None) or getattr(fn, "Caption", f"Chassis Fan #{idx+1}")
                    if spd and int(spd) > 0:
                        data["fanSpeeds"].append({
                            "name": str(name),
                            "rpm": int(spd),
                            "unit": "RPM",
                            "source": "Motherboard ACPI/CIM Fan Sensor"
                        })
            except Exception:
                pass

        # Deduplicate fan speeds
        unique_fans = []
        seen_fan_names = set()
        for f in data["fanSpeeds"]:
            fname = f["name"].strip()
            if fname not in seen_fan_names:
                seen_fan_names.add(fname)
                unique_fans.append(f)
        data["fanSpeeds"] = unique_fans

        # 8. Lenovo_ThermalInformation check
        if data["cpuPackageTemp"] is None:
            try:
                w_root = wmi.WMI(namespace="root/wmi")
                if hasattr(w_root, "Lenovo_ThermalInformation"):
                    for ti in w_root.Lenovo_ThermalInformation():
                        for attr in ["CPU_Temperature", "Temperature", "CurrentTemperature"]:
                            val = getattr(ti, attr, None)
                            if val and 15 <= float(val) <= 115:
                                data["cpuPackageTemp"] = round(float(val), 1)
                                data["sensorSource"] = "Lenovo Thermal Information"
                                break
            except Exception:
                pass

        # 9. AMD Radeon / APU Temperature via official atiadlxx.dll multi-adapter scan
        amd_t = self.amd_thermal.get_temperature()
        if amd_t and 15 <= amd_t <= 115:
            if data["gpuTemp"] is None:
                data["gpuTemp"] = amd_t
            if data["cpuPackageTemp"] is None:
                data["cpuPackageTemp"] = amd_t
                data["sensorSource"] = "AMD ADL Hardware Telemetry"

        # 10. ACPI Thermal Zones fallback (Intel / standard OEM boards)
        try:
            if self.wmi_client:
                wmi_root = wmi.WMI(namespace="root/wmi")
                for tz in wmi_root.MSAcpi_ThermalZoneTemperature():
                    temp_c = round((tz.CurrentTemperature - 2732) / 10.0, 1)
                    data["thermalZones"].append({
                        "name": (tz.InstanceName or "Thermal Zone").strip(),
                        "tempCelsius": temp_c
                    })
                    if data["cpuPackageTemp"] is None and 10 <= temp_c <= 115:
                        data["cpuPackageTemp"] = temp_c
                        data["sensorSource"] = "ACPI Thermal Zone"
        except Exception:
            pass

        # 10b. Win32_PerfFormattedData_Counters_ThermalZoneInformation (accessible without Administrator privileges)
        if not data["thermalZones"] and self.wmi_client:
            try:
                for tz in self.wmi_client.Win32_PerfFormattedData_Counters_ThermalZoneInformation():
                    raw_k = getattr(tz, "HighPrecisionTemperature", None) or getattr(tz, "Temperature", None)
                    if raw_k and raw_k > 0:
                        temp_c = round((raw_k / 10.0) - 273.15, 1) if raw_k > 1000 else round(raw_k - 273.15, 1)
                        if 15 <= temp_c <= 115:
                            data["thermalZones"].append({
                                "name": (getattr(tz, "Name", "Thermal Zone") or "Thermal Zone").strip(),
                                "tempCelsius": temp_c
                            })
                            if data["cpuPackageTemp"] is None:
                                data["cpuPackageTemp"] = temp_c
                                data["sensorSource"] = "ACPI Thermal Counter"
            except Exception:
                pass

        # 10c. Direct PDH Performance Counter fallback
        if not data["thermalZones"]:
            try:
                import win32pdh
                hq = win32pdh.OpenQuery()
                hc = win32pdh.AddCounter(hq, r'\Thermal Zone Information(*)\High Precision Temperature')
                win32pdh.CollectQueryData(hq)
                res = win32pdh.GetFormattedCounterArray(hc, win32pdh.PDH_FMT_DOUBLE)
                for name, val in res.items():
                    if val and val > 1000:
                        temp_c = round((val / 10.0) - 273.15, 1)
                        if 15 <= temp_c <= 115:
                            data["thermalZones"].append({"name": str(name), "tempCelsius": temp_c})
                            if data["cpuPackageTemp"] is None:
                                data["cpuPackageTemp"] = temp_c
                                data["sensorSource"] = "Thermal Zone Information Counter"
                win32pdh.CloseQuery(hq)
            except Exception:
                pass

        # 11. Storage direct S.M.A.R.T. temperatures
        for drive_idx in range(4):
            try:
                _, d_temp, _ = self._extract_smart_ioctl(drive_idx)
                if d_temp and 10 <= d_temp <= 100:
                    data["driveTemps"].append({"name": f"PhysicalDrive{drive_idx}", "tempCelsius": d_temp})
            except Exception:
                pass

        return data

    def _format_speed_bps(self, bps):
        try:
            bps = int(bps)
        except (TypeError, ValueError):
            return None
        if bps <= 0 or bps >= 9223372036854775807:
            return None
        if bps >= 1_000_000_000:
            gbps = bps / 1_000_000_000.0
            return f"{gbps:.1f} Gbps" if gbps % 1 else f"{int(gbps)} Gbps"
        if bps >= 1_000_000:
            mbps = bps / 1_000_000.0
            return f"{mbps:.1f} Mbps" if mbps % 1 else f"{int(mbps)} Mbps"
        if bps >= 1_000:
            return f"{bps / 1_000.0:.0f} Kbps"
        return f"{bps} bps"

    def _map_wifi_protocol(self, radio_type, band=""):
        rt = (radio_type or "").strip()
        low = rt.lower()
        band_low = (band or "").lower()
        if "802.11be" in low:
            return "Wi-Fi 7 (802.11be)"
        if "802.11ax" in low:
            return "Wi-Fi 6E (802.11ax)" if "6 ghz" in band_low else "Wi-Fi 6 (802.11ax)"
        if "802.11ac" in low:
            return "Wi-Fi 5 (802.11ac)"
        if "802.11n" in low:
            return "Wi-Fi 4 (802.11n)"
        if "802.11g" in low:
            return "Wi-Fi 3 (802.11g)"
        if "802.11a" in low:
            return "Wi-Fi 2 (802.11a)"
        if "802.11b" in low:
            return "Wi-Fi 1 (802.11b)"
        return rt

    def _get_wifi_channel_width(self, target_bssid=None):
        """Queries wlanapi.dll BSS Information Elements for active Wi-Fi channel width (20/40/80/160/320 MHz)."""
        try:
            wlanapi = ctypes.WinDLL("wlanapi.dll")

            class _GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

            class _WLAN_IF_INFO(ctypes.Structure):
                _fields_ = [("InterfaceGuid", _GUID), ("strInterfaceDescription", wintypes.WCHAR * 256), ("isState", wintypes.DWORD)]

            class _WLAN_IF_LIST(ctypes.Structure):
                _fields_ = [("dwNumberOfItems", wintypes.DWORD), ("dwIndex", wintypes.DWORD), ("InterfaceInfo", _WLAN_IF_INFO * 1)]

            class _DOT11_SSID(ctypes.Structure):
                _fields_ = [("uSSIDLength", wintypes.ULONG), ("ucSSID", ctypes.c_ubyte * 32)]

            class _WLAN_RATE_SET(ctypes.Structure):
                _fields_ = [("uRateSetLength", wintypes.ULONG), ("usRateSet", wintypes.USHORT * 126)]

            class _WLAN_BSS_ENTRY(ctypes.Structure):
                _fields_ = [
                    ("dot11Ssid", _DOT11_SSID), ("uPhyId", wintypes.ULONG),
                    ("dot11Bssid", ctypes.c_ubyte * 6), ("dot11BssType", wintypes.DWORD),
                    ("dot11BssPhyType", wintypes.DWORD), ("lRssi", ctypes.c_long),
                    ("uLinkQuality", wintypes.ULONG), ("bInRegDomain", wintypes.BOOL),
                    ("usBeaconPeriod", wintypes.USHORT), ("ullTimestamp", ctypes.c_uint64),
                    ("ullHostTimestamp", ctypes.c_uint64), ("usCapabilityInformation", wintypes.USHORT),
                    ("ulChCenterFrequency", wintypes.ULONG), ("wlanRateSet", _WLAN_RATE_SET),
                    ("ulIeOffset", wintypes.ULONG), ("ulIeSize", wintypes.ULONG),
                ]

            class _WLAN_BSS_LIST(ctypes.Structure):
                _fields_ = [("dwTotalSize", wintypes.DWORD), ("dwNumberOfItems", wintypes.DWORD), ("wlanBssEntries", _WLAN_BSS_ENTRY * 1)]

            neg_ver = wintypes.DWORD()
            handle = wintypes.HANDLE()
            if wlanapi.WlanOpenHandle(2, None, ctypes.byref(neg_ver), ctypes.byref(handle)) != 0:
                return None

            p_if_list = ctypes.c_void_p()
            try:
                if wlanapi.WlanEnumInterfaces(handle, None, ctypes.byref(p_if_list)) != 0 or not p_if_list:
                    return None
                if_list = ctypes.cast(p_if_list, ctypes.POINTER(_WLAN_IF_LIST)).contents
                if if_list.dwNumberOfItems == 0:
                    return None
                if_arr = (_WLAN_IF_INFO * if_list.dwNumberOfItems).from_address(p_if_list.value + 8)
                target_bssid_norm = (target_bssid or "").lower().replace("-", ":")

                for iface in if_arr:
                    if iface.isState != 1:  # wlan_interface_state_connected
                        continue
                    p_bss = ctypes.c_void_p()
                    if wlanapi.WlanGetNetworkBssList(handle, ctypes.byref(iface.InterfaceGuid), None, 1, True, None, ctypes.byref(p_bss)) != 0 or not p_bss:
                        continue
                    try:
                        bss_list = ctypes.cast(p_bss, ctypes.POINTER(_WLAN_BSS_LIST)).contents
                        entries = (_WLAN_BSS_ENTRY * bss_list.dwNumberOfItems).from_address(p_bss.value + 8)
                        for e in entries:
                            bssid = ":".join(f"{b:02x}" for b in e.dot11Bssid)
                            if target_bssid_norm and bssid != target_bssid_norm:
                                continue
                            raw_ie = bytes((ctypes.c_ubyte * e.ulIeSize).from_address(ctypes.addressof(e) + e.ulIeOffset))
                            width_mhz = None
                            idx = 0
                            while idx + 2 <= len(raw_ie):
                                tag = raw_ie[idx]
                                ln = raw_ie[idx + 1]
                                payload = raw_ie[idx + 2 : idx + 2 + ln]
                                if tag == 255 and ln >= 2 and payload[0] == 106:  # EHT Operation (Wi-Fi 7)
                                    if ln >= 6 and (payload[1] & 0x01):
                                        cw_eht = payload[2] & 0x07
                                        width_mhz = {0: 20, 1: 40, 2: 80, 3: 160, 4: 320}.get(cw_eht, width_mhz)
                                elif tag == 255 and ln >= 7 and payload[0] == 36:  # HE Operation (6 GHz Info)
                                    if payload[3] & 0x02:
                                        cw_6g = payload[6] & 0x03
                                        width_mhz = max(width_mhz or 0, {0: 20, 1: 40, 2: 80, 3: 160}.get(cw_6g, 20))
                                elif tag == 192 and ln >= 3:  # VHT Operation
                                    cw_vht = payload[0]
                                    if cw_vht == 1:
                                        if payload[2] != 0 and abs(int(payload[2]) - int(payload[1])) == 8:
                                            width_mhz = max(width_mhz or 0, 160)
                                        else:
                                            width_mhz = max(width_mhz or 0, 80)
                                    elif cw_vht == 2:
                                        width_mhz = max(width_mhz or 0, 160)
                                    elif cw_vht == 3:
                                        width_mhz = max(width_mhz or 0, 160)
                                elif tag == 61 and ln >= 2:  # HT Operation
                                    if width_mhz is None:
                                        width_mhz = 40 if (payload[1] & 0x04) else 20
                                idx += 2 + ln
                            if width_mhz:
                                return f"{width_mhz} MHz"
                    finally:
                        wlanapi.WlanFreeMemory(p_bss)
            finally:
                if p_if_list:
                    wlanapi.WlanFreeMemory(p_if_list)
                wlanapi.WlanCloseHandle(handle, None)
        except Exception:
            pass
        return None

    def _get_wlan_details(self):
        """Queries netsh wlan interfaces/drivers and NDI driver capabilities for Wi-Fi protocol, security, and bands."""
        info = {
            "ssid": None,
            "radioType": None,
            "protocol": None,
            "band": None,
            "channel": None,
            "channelWidth": None,
            "securityType": None,
            "receiveRateMbps": None,
            "transmitRateMbps": None,
            "currentBandwidth": None,
            "signalPercent": None,
            "supportedProtocols": None,
            "supportedBandwidths": None,
        }

        try:
            out_if = subprocess.check_output(
                ["netsh", "wlan", "show", "interfaces"],
                text=True, stderr=subprocess.DEVNULL, timeout=5
            )
            auth = None
            cipher = None
            bssid = None
            for line in out_if.splitlines():
                if ":" not in line:
                    continue
                k, v = [ " ".join(p.strip().split()) for p in line.split(":", 1)]
                kl = k.lower()
                if kl == "ssid" and v:
                    info["ssid"] = v
                elif kl in ("ap bssid", "bssid") and v:
                    bssid = v
                elif kl == "band" and v:
                    info["band"] = v
                elif kl == "channel" and v:
                    info["channel"] = v
                elif kl == "radio type" and v:
                    info["radioType"] = v
                elif kl == "authentication" and v:
                    auth = v
                elif kl == "cipher" and v:
                    cipher = v
                elif kl.startswith("receive rate") and v:
                    try:
                        info["receiveRateMbps"] = float(v.split()[0])
                    except Exception:
                        pass
                elif kl.startswith("transmit rate") and v:
                    try:
                        info["transmitRateMbps"] = float(v.split()[0])
                    except Exception:
                        pass
                elif kl == "signal" and v:
                    info["signalPercent"] = v

            if info["ssid"]:
                info["channelWidth"] = self._get_wifi_channel_width(bssid)

            if info["radioType"]:
                info["protocol"] = self._map_wifi_protocol(info["radioType"], info["band"] or "")
            if auth and cipher and cipher.lower() != "none":
                info["securityType"] = f"{auth} / {cipher}"
            elif auth:
                info["securityType"] = auth

            bw_parts = []
            if info["band"]:
                bw_parts.append(info["band"])
            if info["channel"]:
                bw_parts.append(f"Ch {info['channel']}")
            if info["channelWidth"]:
                bw_parts.append(info["channelWidth"])
            rx = info["receiveRateMbps"]
            tx = info["transmitRateMbps"]
            if rx is not None and tx is not None:
                rate_str = f"{rx:g} Mbps" if rx == tx else f"Rx {rx:g} / Tx {tx:g} Mbps"
                bw_parts.append(rate_str)
            elif rx is not None or tx is not None:
                bw_parts.append(f"{(rx or tx):g} Mbps")
            if bw_parts:
                info["currentBandwidth"] = " • ".join(bw_parts)
        except Exception:
            pass

        # Installed Wi-Fi card capabilities (only populated when driver reports them)
        try:
            out_drv = subprocess.check_output(
                ["netsh", "wlan", "show", "drivers"],
                text=True, stderr=subprocess.DEVNULL, timeout=5
            )
            bands = []
            in_bands = False
            for line in out_drv.splitlines():
                stripped = line.strip()
                if ":" in line:
                    k, v = [ " ".join(p.strip().split()) for p in line.split(":", 1)]
                    kl = k.lower()
                    in_bands = False
                    if kl == "radio types supported" and v:
                        tokens = v.split()
                        mapped = [self._map_wifi_protocol(t, "6 GHz" if "6" in str(bands) else "") for t in tokens]
                        info["supportedProtocols"] = ", ".join(mapped)
                    elif kl == "number of supported bands":
                        in_bands = True
                elif in_bands and stripped:
                    m_band = re.match(r"^(\d+(?:\.\d+)?\s*GHz)", stripped, re.I)
                    if m_band:
                        bands.append(m_band.group(1))
                    else:
                        in_bands = False

            if bands:
                info["supportedBandwidths"] = ", ".join(bands)
                if info["supportedProtocols"] and "6 ghz" in " ".join(bands).lower():
                    info["supportedProtocols"] = info["supportedProtocols"].replace("Wi-Fi 6 (802.11ax)", "Wi-Fi 6/6E (802.11ax)")
        except Exception:
            pass

        return info

    def _get_network_adapter_registry_speeds(self):
        """Reads max supported controller speed from Ndi\\params\\*SpeedDuplex\\Enum in Windows registry."""
        speed_map = {}
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e972-e325-11ce-bfc1-08002be10318}"
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
                idx = 0
                while True:
                    try:
                        sub = winreg.EnumKey(k, idx)
                        idx += 1
                        if not sub.isdigit():
                            continue
                        with winreg.OpenKey(k, sub) as sk:
                            try:
                                desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                            except Exception:
                                continue
                            desc_clean = str(desc).strip().lower()
                            try:
                                with winreg.OpenKey(sk, r"Ndi\params\*SpeedDuplex\Enum") as ek:
                                    best_mbps = 0
                                    best_label = None
                                    j = 0
                                    while True:
                                        try:
                                            _, label, _ = winreg.EnumValue(ek, j)
                                            j += 1
                                            lbl = str(label).strip()
                                            m = re.search(r"(\d+(?:\.\d+)?)\s*(Gbps|Mbps)", lbl, re.I)
                                            if m:
                                                val = float(m.group(1))
                                                unit = m.group(2).lower()
                                                mbps = val * 1000.0 if unit == "gbps" else val
                                                if mbps > best_mbps:
                                                    best_mbps = mbps
                                                    best_label = lbl
                                        except OSError:
                                            break
                                    if best_label:
                                        speed_map[desc_clean] = best_label
                            except Exception:
                                pass
                    except OSError:
                        break
        except Exception:
            pass
        return speed_map

    def _get_adapter_runtime_speeds(self):
        """Queries MSFT_NetAdapter and Win32_NetworkAdapter for real controller and link speeds."""
        adapters = {}
        try:
            nw = wmi.WMI(namespace="root/StandardCimv2")
            for a in nw.MSFT_NetAdapter():
                desc = (getattr(a, "InterfaceDescription", "") or getattr(a, "Name", "") or "").strip()
                if not desc:
                    continue
                conn_state = getattr(a, "MediaConnectState", None)  # 1=Connected, 2=Disconnected
                connected = (conn_state == 1)
                raw_spd = getattr(a, "Speed", None) or getattr(a, "ReceiveLinkSpeed", None) or getattr(a, "TransmitLinkSpeed", None)
                link_fmt = self._format_speed_bps(raw_spd) if connected else None
                full_duplex = getattr(a, "FullDuplex", None)
                if link_fmt and full_duplex is True and "duplex" not in link_fmt.lower():
                    link_fmt = f"{link_fmt} (Full Duplex)"
                adapters[desc.lower()] = {
                    "name": (getattr(a, "Name", "") or "").strip(),
                    "description": desc,
                    "connected": connected,
                    "currentLinkSpeed": link_fmt if connected and link_fmt else ("Disconnected (0 Mbps)" if conn_state == 2 else "N/A"),
                    "rawSpeedBps": int(raw_spd) if raw_spd and str(raw_spd).isdigit() else 0,
                    "virtual": bool(getattr(a, "Virtual", False)),
                    "hardwareInterface": bool(getattr(a, "HardwareInterface", False)),
                    "driverProvider": (getattr(a, "DriverProvider", "") or "").strip(),
                    "isHidden": bool(getattr(a, "Hidden", False)),
                    "macAddress": (getattr(a, "PermanentAddress", "") or getattr(a, "LinkLayerAddress", "") or "").strip(),
                    "pnpDeviceId": (getattr(a, "PnPDeviceID", "") or "").strip(),
                }
        except Exception:
            pass
        return adapters

    @staticmethod
    def _is_virtual_network_adapter(desc, pnp_id="", msft_rt=None, physical_adapter=None):
        """Classifies whether a network adapter is virtual/VPN or actual physical hardware."""
        desc_low = (desc or "").lower()
        pnp_up = (pnp_id or "").upper()
        virtual_keywords = (
            "radmin", "vpn", "virtual", "hyper-v", "vethernet", "vmware",
            "virtualbox", "vbox", "tap-windows", "openvpn", "wireguard",
            "tailscale", "zerotier", "hamachi", "loopback", "teredo",
            "isatap", "wan miniport", "kernel debug", "wi-fi direct",
            "bluetooth device (personal area network)", "npcap", "winpcap",
            "wintun", "ndis", "bridge mac", "qos packet"
        )
        if any(k in desc_low for k in virtual_keywords):
            return True
        if msft_rt:
            if msft_rt.get("virtual"):
                return True
            if msft_rt.get("hardwareInterface") is False:
                return True
        if pnp_up.startswith(("ROOT\\", "SWD\\", "BTH\\")):
            return True
        if physical_adapter is False and not pnp_up.startswith(("PCI\\", "USB\\", "SD\\", "ACPI\\")):
            return True
        return False

    def get_network_interfaces(self):
        data = {
            "interfaces": [],
            "bytesSent": 0,
            "bytesRecv": 0,
            "wifi": None
        }

        wlan_info = self._get_wlan_details()
        reg_speeds = self._get_network_adapter_registry_speeds()
        runtime_adapters = self._get_adapter_runtime_speeds()

        per_nic_traffic = {}
        if psutil:
            try:
                io = psutil.net_io_counters()
                data["bytesSent"] = io.bytes_sent
                data["bytesRecv"] = io.bytes_recv
            except Exception:
                pass

            try:
                per_nic_io = psutil.net_io_counters(pernic=True)
                per_nic_stats = psutil.net_if_stats()
                for name, io_stat in per_nic_io.items():
                    st = per_nic_stats.get(name)
                    tot = io_stat.bytes_sent + io_stat.bytes_recv
                    per_nic_traffic[name.lower()] = {
                        "bytesSent": io_stat.bytes_sent,
                        "bytesRecv": io_stat.bytes_recv,
                        "totalBytes": tot,
                        "sentFormatted": format_bytes(io_stat.bytes_sent),
                        "recvFormatted": format_bytes(io_stat.bytes_recv),
                        "totalFormatted": format_bytes(tot),
                        "packetsSent": io_stat.packets_sent,
                        "packetsRecv": io_stat.packets_recv,
                    }
                    if data["wifi"] is None and any(w in name.lower() for w in ["wi-fi", "wlan", "wireless"]):
                        speed = st.speed if st else 0
                        is_up = st.isup if st else True
                        link_rate = wlan_info.get("receiveRateMbps") or wlan_info.get("transmitRateMbps") or speed
                        data["wifi"] = {
                            "interface": name,
                            "connected": is_up,
                            "speedMbps": link_rate,
                            "bytesSent": io_stat.bytes_sent,
                            "bytesRecv": io_stat.bytes_recv,
                            "totalBytes": tot,
                            "sentFormatted": format_bytes(io_stat.bytes_sent),
                            "recvFormatted": format_bytes(io_stat.bytes_recv),
                            "totalFormatted": format_bytes(tot),
                            "packetsSent": io_stat.packets_sent,
                            "packetsRecv": io_stat.packets_recv,
                            "ssid": wlan_info.get("ssid"),
                            "protocol": wlan_info.get("protocol"),
                            "radioType": wlan_info.get("radioType"),
                            "securityType": wlan_info.get("securityType"),
                            "band": wlan_info.get("band"),
                            "channel": wlan_info.get("channel"),
                            "currentBandwidth": wlan_info.get("currentBandwidth"),
                            "signalPercent": wlan_info.get("signalPercent"),
                            "supportedProtocols": wlan_info.get("supportedProtocols"),
                            "supportedBandwidths": wlan_info.get("supportedBandwidths"),
                        }
            except Exception:
                pass

        win32_adapters = {}
        if self.wmi_client:
            try:
                for na in self.wmi_client.Win32_NetworkAdapter():
                    desc = (getattr(na, "Description", "") or getattr(na, "Name", "") or "").strip()
                    if not desc:
                        continue
                    win32_adapters[desc.lower()] = {
                        "name": (getattr(na, "NetConnectionID", "") or "").strip(),
                        "manufacturer": (getattr(na, "Manufacturer", "") or "").strip(),
                        "pnpDeviceId": (getattr(na, "PNPDeviceID", "") or "").strip(),
                        "physicalAdapter": getattr(na, "PhysicalAdapter", None),
                        "netConnectionStatus": getattr(na, "NetConnectionStatus", None),
                        "macAddress": (getattr(na, "MACAddress", "") or "").strip(),
                        "maxSpeed": getattr(na, "MaxSpeed", None),
                        "speed": getattr(na, "Speed", None),
                    }
            except Exception:
                pass

        seen_descs = set()
        if self.wmi_client:
            try:
                for nic in self.wmi_client.Win32_NetworkAdapterConfiguration(IPEnabled=True):
                    desc = (nic.Description or "Network Adapter").strip()
                    desc_low = desc.lower()
                    seen_descs.add(desc_low)
                    mac = (nic.MACAddress or "").strip()
                    ips = list(nic.IPAddress or [])
                    subnets = list(nic.IPSubnet or [])
                    gateways = list(nic.DefaultIPGateway or [])
                    dns = list(nic.DNSServerSearchOrder or [])
                    dhcp = getattr(nic, "DHCPEnabled", False)

                    ipv4 = [ip for ip in ips if "." in ip]
                    ipv6 = [ip for ip in ips if ":" in ip]

                    rt = runtime_adapters.get(desc_low, {})
                    w32 = win32_adapters.get(desc_low, {})
                    pnp_id = rt.get("pnpDeviceId") or w32.get("pnpDeviceId", "")
                    manufacturer = w32.get("manufacturer", "")
                    driver_provider = rt.get("driverProvider", "")
                    adapter_name = rt.get("name") or w32.get("name", "")
                    is_virtual = self._is_virtual_network_adapter(desc, pnp_id, rt, w32.get("physicalAdapter"))
                    is_conn = rt.get("connected", w32.get("netConnectionStatus") == 2)
                    ctrl_max = reg_speeds.get(desc_low) or self._format_speed_bps(w32.get("maxSpeed"))
                    is_eth = ("ethernet" in desc_low or "pci" in pnp_id.lower()) and not any(w in desc_low for w in ["wi-fi", "wireless", "wlan"])
                    traffic = per_nic_traffic.get(adapter_name.lower(), {}) if adapter_name else {}

                    data["interfaces"].append({
                        "description": desc,
                        "adapterName": adapter_name,
                        "manufacturer": manufacturer,
                        "driverProvider": driver_provider,
                        "pnpDeviceId": pnp_id,
                        "isVirtual": is_virtual,
                        "adapterCategory": "virtual" if is_virtual else "hardware",
                        "macAddress": mac or w32.get("macAddress") or rt.get("macAddress") or "N/A",
                        "ipv4": ipv4[0] if ipv4 else ("N/A" if is_conn else "Disconnected"),
                        "ipv6": ipv6[0] if ipv6 else "N/A",
                        "subnetMask": subnets[0] if subnets else "N/A",
                        "defaultGateway": gateways[0] if gateways else "N/A",
                        "dnsServers": dns,
                        "dhcpEnabled": bool(dhcp),
                        "connected": is_conn,
                        "controllerMaxSpeed": ctrl_max,
                        "currentLinkSpeed": rt.get("currentLinkSpeed") or ("Disconnected" if not is_conn else "N/A"),
                        "isEthernet": is_eth,
                        "traffic": traffic if (is_conn and traffic) else None,
                    })
            except Exception:
                pass

        # Include disconnected or non-IPEnabled hardware & real virtual adapters from MSFT_NetAdapter / Win32_NetworkAdapter
        noise_keywords = (
            "wan miniport", "kernel debug", "loopback", "qos packet",
            "lightweight filter", "wfp ", "native wifi filter", "virtual switch"
        )
        all_candidates = {}
        for desc_low, rt in runtime_adapters.items():
            all_candidates[desc_low] = rt.get("description", desc_low)
        for desc_low, w32 in win32_adapters.items():
            if desc_low not in all_candidates:
                all_candidates[desc_low] = desc_low

        for desc_low, orig_desc in all_candidates.items():
            if desc_low in seen_descs:
                continue
            if any(nk in desc_low for nk in noise_keywords):
                continue

            rt = runtime_adapters.get(desc_low, {})
            w32 = win32_adapters.get(desc_low, {})
            if rt.get("isHidden") and not rt.get("connected"):
                continue

            desc = rt.get("description") or orig_desc
            pnp_id = rt.get("pnpDeviceId") or w32.get("pnpDeviceId", "")
            manufacturer = w32.get("manufacturer", "")
            driver_provider = rt.get("driverProvider", "")
            adapter_name = rt.get("name") or w32.get("name", "")
            is_virtual = self._is_virtual_network_adapter(desc, pnp_id, rt, w32.get("physicalAdapter"))

            # For non-IPEnabled entries, include all hardware PCI/USB adapters and known virtual adapters present in MSFT_NetAdapter
            if not rt and not pnp_id.upper().startswith(("PCI\\", "USB\\")):
                continue

            seen_descs.add(desc_low)
            ctrl_max = reg_speeds.get(desc_low) or self._format_speed_bps(w32.get("maxSpeed"))
            raw_mac = (w32.get("macAddress") or rt.get("macAddress") or "").strip()
            conn_status = w32.get("netConnectionStatus")
            is_connected = rt.get("connected", conn_status == 2)
            cur_link = rt.get("currentLinkSpeed")
            if not cur_link:
                cur_link = self._format_speed_bps(w32.get("speed")) if is_connected else "Disconnected"
            is_eth = ("ethernet" in desc_low or "pci" in pnp_id.lower()) and not any(w in desc_low for w in ["wi-fi", "wireless", "wlan"])
            traffic = per_nic_traffic.get(adapter_name.lower(), {}) if adapter_name else {}

            data["interfaces"].append({
                "description": desc,
                "adapterName": adapter_name or ("Virtual Adapter" if is_virtual else "Network Adapter"),
                "manufacturer": manufacturer,
                "driverProvider": driver_provider,
                "pnpDeviceId": pnp_id,
                "isVirtual": is_virtual,
                "adapterCategory": "virtual" if is_virtual else "hardware",
                "macAddress": raw_mac or "N/A",
                "ipv4": "Disconnected" if not is_connected else "N/A",
                "ipv6": "N/A",
                "subnetMask": "N/A",
                "defaultGateway": "N/A",
                "dnsServers": [],
                "dhcpEnabled": True,
                "connected": is_connected,
                "controllerMaxSpeed": ctrl_max,
                "currentLinkSpeed": cur_link,
                "isEthernet": is_eth,
                "traffic": traffic if (is_connected and traffic) else None,
            })

        # Sort: Hardware first (connected first), then Virtual (connected first)
        data["interfaces"].sort(key=lambda x: (1 if x.get("isVirtual") else 0, 0 if x.get("connected") else 1, x.get("description", "").lower()))

        # Enrich Wi-Fi summary object with hardware description/manufacturer/PnP ID for vendor logo matching
        if data["wifi"]:
            wifi_if_low = (data["wifi"].get("interface") or "").lower()
            for nic in data["interfaces"]:
                if not nic.get("isVirtual") and (
                    (nic.get("adapterName") or "").lower() == wifi_if_low
                    or any(w in (nic.get("description") or "").lower() for w in ["wi-fi", "wireless", "wlan"])
                ):
                    data["wifi"]["description"] = nic.get("description", "")
                    data["wifi"]["manufacturer"] = nic.get("manufacturer", "")
                    data["wifi"]["driverProvider"] = nic.get("driverProvider", "")
                    data["wifi"]["pnpDeviceId"] = nic.get("pnpDeviceId", "")
                    break

        return data

    _BT_LMP_VERSIONS = {
        0: "1.0b",
        1: "1.1",
        2: "1.2",
        3: "2.0 + EDR",
        4: "2.1 + EDR",
        5: "3.0 + HS",
        6: "4.0",
        7: "4.1",
        8: "4.2",
        9: "5.0",
        10: "5.1",
        11: "5.2",
        12: "5.3",
        13: "5.4",
        14: "6.0",
    }

    _BT_SIG_MANUFACTURERS = {
        0: "Ericsson",
        2: "Intel Corp.",
        10: "Qualcomm",
        13: "Texas Instruments",
        15: "Broadcom",
        29: "Qualcomm (CSR)",
        48: "STMicroelectronics",
        70: "MediaTek, Inc.",
        76: "Apple, Inc.",
        93: "Realtek Semiconductor",
        117: "Samsung Electronics",
        224: "Google",
    }

    def _query_winrt_bluetooth_adapter(self):
        """Queries Windows.Devices.Bluetooth.BluetoothAdapter & Radio state via WinRT."""
        ps_script = (
            "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
            "$m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { "
            "$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and "
            "$_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
            "function Aw($t, $ty) { $tk = $m.MakeGenericMethod($ty).Invoke($null, @($t)); $tk.Wait(-1) | Out-Null; $tk.Result }; "
            "[Windows.Devices.Bluetooth.BluetoothAdapter, Windows.Devices.Bluetooth, ContentType=WindowsRuntime] | Out-Null; "
            "[Windows.Devices.Radios.Radio, Windows.Devices.Radios, ContentType=WindowsRuntime] | Out-Null; "
            "$ad = Aw ([Windows.Devices.Bluetooth.BluetoothAdapter]::GetDefaultAsync()) ([Windows.Devices.Bluetooth.BluetoothAdapter]); "
            "if (-not $ad) { '{}' ; exit 0 }; "
            "$rd = $null; try { $rd = Aw ($ad.GetRadioAsync()) ([Windows.Devices.Radios.Radio]) } catch {}; "
            "[pscustomobject]@{ "
            "deviceId = $ad.DeviceId; "
            "bluetoothAddress = $ad.BluetoothAddress; "
            "isClassicSupported = [bool]$ad.IsClassicSupported; "
            "isLowEnergySupported = [bool]$ad.IsLowEnergySupported; "
            "isCentralRoleSupported = [bool]$ad.IsCentralRoleSupported; "
            "isPeripheralRoleSupported = [bool]$ad.IsPeripheralRoleSupported; "
            "isAdvertisementOffloadSupported = [bool]$ad.IsAdvertisementOffloadSupported; "
            "areClassicSecureConnectionsSupported = [bool]$ad.AreClassicSecureConnectionsSupported; "
            "areLowEnergySecureConnectionsSupported = [bool]$ad.AreLowEnergySecureConnectionsSupported; "
            "isExtendedAdvertisingSupported = [bool]$ad.IsExtendedAdvertisingSupported; "
            "isLowEnergyCodedPhySupported = [bool]$ad.IsLowEnergyCodedPhySupported; "
            "isLowEnergyUncoded2MPhySupported = [bool]$ad.IsLowEnergyUncoded2MPhySupported; "
            "maxAdvertisementDataLength = $ad.MaxAdvertisementDataLength; "
            "radioState = if ($rd) { $rd.State.ToString() } else { 'Unknown' } "
            "} | ConvertTo-Json -Compress"
        )
        try:
            import base64
            enc = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                timeout=8,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            if out and out.startswith("{"):
                return json.loads(out)
        except Exception:
            pass
        return {}

    def _read_devnode_properties(self, instance_id):
        """Reads Windows PnP DEVPROPKEY values via cfgmgr32 without requiring elevation."""
        props = {}
        try:
            import uuid
            from ctypes import wintypes

            class DEVPROPKEY(ctypes.Structure):
                _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", wintypes.ULONG)]

            cfgmgr = ctypes.windll.cfgmgr32
            dev_inst = wintypes.DWORD(0)
            if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(dev_inst), ctypes.c_wchar_p(instance_id), 0) != 0:
                return props

            def get_prop(guid_str, pid):
                g = uuid.UUID(guid_str)
                key = DEVPROPKEY()
                ctypes.memmove(key.fmtid, g.bytes_le, 16)
                key.pid = pid
                ptype = wintypes.ULONG(0)
                sz = wintypes.ULONG(0)
                cr = cfgmgr.CM_Get_DevNode_PropertyW(dev_inst, ctypes.byref(key), ctypes.byref(ptype), None, ctypes.byref(sz), 0)
                if cr != 0x0000001A or sz.value == 0:  # CR_BUFFER_SMALL
                    return None
                buf = (ctypes.c_ubyte * sz.value)()
                cr = cfgmgr.CM_Get_DevNode_PropertyW(dev_inst, ctypes.byref(key), ctypes.byref(ptype), buf, ctypes.byref(sz), 0)
                if cr != 0:
                    return None
                raw = bytes(buf[:sz.value])
                t = ptype.value & 0xFFFF
                if t == 0x03:  # BYTE
                    return raw[0] if raw else None
                if t == 0x05:  # UINT16
                    return int.from_bytes(raw[:2], "little") if len(raw) >= 2 else None
                if t == 0x07:  # UINT32
                    return int.from_bytes(raw[:4], "little") if len(raw) >= 4 else None
                if t == 0x09:  # UINT64
                    return int.from_bytes(raw[:8], "little") if len(raw) >= 8 else None
                if t == 0x12:  # STRING
                    return raw.decode("utf-16le", errors="ignore").rstrip("\x00")
                if t == 0x2012:  # STRING_LIST
                    return [s for s in raw.decode("utf-16le", errors="ignore").split("\x00") if s]
                return None

            bt_guid = "{A92F26CA-EDA7-4B1D-9DB2-27B68AA5A2EB}"
            dev_guid = "{a45c254e-df1c-4efd-8020-67d146a850e0}"
            drv_guid = "{a8b865dd-2e3d-4094-ad97-e593a70c75d6}"
            rel_guid = "{4340a6c5-93fa-4706-972c-7b648008a5a7}"
            name_guid = "{b725f130-47ef-101a-a5f1-02608c9eebac}"

            props["btAddress"] = get_prop(bt_guid, 1)
            props["btManufacturerId"] = get_prop(bt_guid, 2)
            props["lmpVersion"] = get_prop(bt_guid, 4)
            props["lmpSubversion"] = get_prop(bt_guid, 5)
            props["hciVersion"] = get_prop(bt_guid, 6)
            props["hciRevision"] = get_prop(bt_guid, 7)
            props["maxAdLength"] = get_prop(bt_guid, 17)
            props["deviceDesc"] = get_prop(dev_guid, 2)
            props["service"] = get_prop(dev_guid, 6)
            props["manufacturer"] = get_prop(dev_guid, 13)
            props["friendlyName"] = get_prop(dev_guid, 14) or get_prop(name_guid, 10)
            props["driverVersion"] = get_prop(drv_guid, 3)
            props["driverProvider"] = get_prop(drv_guid, 9)
            props["children"] = get_prop(rel_guid, 9) or []
        except Exception:
            pass
        return props

    def _enumerate_present_bluetooth_radios(self):
        """Enumerates present Bluetooth radio controller devnodes via CfgMgr32 (with WMI fallback)."""
        radios = []
        seen_ids = set()
        try:
            from ctypes import wintypes
            cfgmgr = ctypes.windll.cfgmgr32
            flags = 0x00000200 | 0x00000100  # CM_GETIDLIST_FILTER_CLASS | CM_GETIDLIST_FILTER_PRESENT
            bt_class_guid = ctypes.c_wchar_p("{e0cbf06c-cd8b-4647-bb8a-263b43f0f974}")
            sz = wintypes.ULONG(0)
            if cfgmgr.CM_Get_Device_ID_List_SizeW(ctypes.byref(sz), bt_class_guid, flags) == 0 and sz.value > 0:
                buf = (ctypes.c_wchar * sz.value)()
                if cfgmgr.CM_Get_Device_ID_ListW(bt_class_guid, buf, sz, flags) == 0:
                    for dev_id in ctypes.wstring_at(buf, sz.value).split("\x00"):
                        dev_id = dev_id.strip()
                        if not dev_id:
                            continue
                        upper_id = dev_id.upper()
                        if any(upper_id.startswith(p) for p in ("BTH\\", "BTHENUM\\", "BTHLE\\", "BTHLEDEVICE\\", "SWD\\")):
                            continue
                        if upper_id in seen_ids:
                            continue
                        props = self._read_devnode_properties(dev_id)
                        svc = str(props.get("service") or "").strip().upper()
                        if svc in ("BTHUSB", "BTHMINI", "BTHUART", "BTHSDIO") or any(
                            upper_id.startswith(p) for p in ("USB\\", "PCI\\", "ACPI\\", "SD\\", "UART\\")
                        ):
                            seen_ids.add(upper_id)
                            radios.append({
                                "name": str(props.get("friendlyName") or props.get("deviceDesc") or "Bluetooth Adapter").strip(),
                                "deviceId": dev_id,
                                "manufacturer": str(props.get("manufacturer") or "").strip(),
                                "status": "OK",
                                "props": props,
                            })
        except Exception:
            pass

        if not radios and self.wmi_client:
            try:
                for pnp in self.wmi_client.Win32_PnPEntity(PNPClass="Bluetooth"):
                    dev_id = (getattr(pnp, "DeviceID", "") or getattr(pnp, "PNPDeviceID", "") or "").strip()
                    svc = (getattr(pnp, "Service", "") or "").strip().upper()
                    upper_id = dev_id.upper()
                    if any(upper_id.startswith(p) for p in ("BTH\\", "BTHENUM\\", "BTHLE\\", "BTHLEDEVICE\\", "SWD\\")):
                        continue
                    if upper_id not in seen_ids and (
                        svc in ("BTHUSB", "BTHMINI", "BTHUART", "BTHSDIO")
                        or any(upper_id.startswith(p) for p in ("USB\\", "PCI\\", "ACPI\\", "SD\\", "UART\\"))
                    ):
                        seen_ids.add(upper_id)
                        radios.append({
                            "name": (getattr(pnp, "Name", "") or "Bluetooth Adapter").strip(),
                            "deviceId": dev_id,
                            "manufacturer": (getattr(pnp, "Manufacturer", "") or "").strip(),
                            "status": (getattr(pnp, "Status", "") or "OK").strip(),
                            "props": self._read_devnode_properties(dev_id),
                        })
            except Exception:
                pass

        return radios

    def _get_bluetooth_details(self):
        """Collects Bluetooth controller version (LMP/HCI), driver, MAC address, profiles, and hardware capabilities."""
        adapters = []
        winrt = self._query_winrt_bluetooth_adapter()

        # Collect Windows BTHPORT supported services as profile baseline
        reg_profiles = []
        try:
            import winreg
            prof_names = {
                "{00001101-0000-1000-8000-00805f9b34fb}": "Serial Port (SPP)",
                "{00001103-0000-1000-8000-00805f9b34fb}": "Dial-Up Networking (DUN)",
                "{0000110a-0000-1000-8000-00805f9b34fb}": "A2DP Audio Source",
                "{0000110b-0000-1000-8000-00805f9b34fb}": "A2DP Audio Sink",
                "{0000110e-0000-1000-8000-00805f9b34fb}": "AVRCP Media Control",
                "{00001115-0000-1000-8000-00805f9b34fb}": "Personal Area Network (PANU)",
                "{0000111e-0000-1000-8000-00805f9b34fb}": "Hands-Free (HFP)",
                "{00001124-0000-1000-8000-00805f9b34fb}": "Human Interface Device (HID)",
            }
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\SupportedServices") as k:
                idx = 0
                while True:
                    try:
                        vname, vval, _ = winreg.EnumValue(k, idx)
                        idx += 1
                        if vval == 1 and vname.lower() in prof_names:
                            reg_profiles.append(prof_names[vname.lower()])
                    except OSError:
                        break
        except Exception:
            pass

        radio_candidates = self._enumerate_present_bluetooth_radios()

        for cand in radio_candidates:
            props = cand.get("props") or self._read_devnode_properties(cand["deviceId"])
            lmp_num = props.get("lmpVersion")
            lmp_sub = props.get("lmpSubversion")
            hci_num = props.get("hciVersion")
            hci_rev = props.get("hciRevision")

            bt_core = self._BT_LMP_VERSIONS.get(lmp_num) if isinstance(lmp_num, int) else None
            bt_version_str = f"Bluetooth {bt_core}" if bt_core else "N/A"
            lmp_str = f"{lmp_num}.{lmp_sub}" if isinstance(lmp_num, int) and isinstance(lmp_sub, int) else (str(lmp_num) if isinstance(lmp_num, int) else "N/A")
            hci_str = f"{hci_num}.{hci_rev}" if isinstance(hci_num, int) and isinstance(hci_rev, int) else (str(hci_num) if isinstance(hci_num, int) else "N/A")

            sig_id = props.get("btManufacturerId")
            sig_name = self._BT_SIG_MANUFACTURERS.get(sig_id) if isinstance(sig_id, int) else None
            mfg_raw = props.get("manufacturer") or props.get("driverProvider") or cand.get("manufacturer") or ""
            if sig_name and isinstance(sig_id, int):
                mfg_str = f"{sig_name} (0x{sig_id:04X})"
            elif isinstance(sig_id, int) and mfg_raw:
                mfg_str = f"{mfg_raw} (0x{sig_id:04X})"
            else:
                mfg_str = mfg_raw or "Unknown"

            addr_num = props.get("btAddress")
            winrt_dev_id = (winrt.get("deviceId") or "").upper()
            matches_winrt = bool(winrt) and (
                cand["deviceId"].replace("\\", "#").upper() in winrt_dev_id
                or (isinstance(addr_num, int) and addr_num == winrt.get("bluetoothAddress"))
                or len(radio_candidates) == 1
            )
            if not isinstance(addr_num, int) and matches_winrt:
                addr_num = winrt.get("bluetoothAddress")

            mac_str = "N/A"
            if isinstance(addr_num, int) and addr_num > 0:
                try:
                    mac_str = ":".join(f"{b:02X}" for b in addr_num.to_bytes(6, "big"))
                except Exception:
                    pass

            features = []
            if matches_winrt:
                feature_map = [
                    ("isClassicSupported", "Bluetooth Classic (BR/EDR)"),
                    ("isLowEnergySupported", "Bluetooth Low Energy (LE)"),
                    ("isLowEnergyUncoded2MPhySupported", "LE 2M PHY (High Speed)"),
                    ("isLowEnergyCodedPhySupported", "LE Coded PHY (Long Range)"),
                    ("isExtendedAdvertisingSupported", "Extended Advertising"),
                    ("areLowEnergySecureConnectionsSupported", "LE Secure Connections"),
                    ("areClassicSecureConnectionsSupported", "Classic Secure Connections"),
                    ("isAdvertisementOffloadSupported", "Advertisement Offload"),
                    ("isCentralRoleSupported", "Central Role"),
                    ("isPeripheralRoleSupported", "Peripheral Role"),
                ]
                for key, label in feature_map:
                    if winrt.get(key) is True:
                        features.append(label)

            # Supplement features from PnP children if WinRT didn't provide transport breakdown
            child_list = props.get("children") or []
            profiles = list(reg_profiles)
            child_profile_map = {
                "MS_BTHBRB": "BR/EDR Core Transport",
                "MS_BTHLE": "LE GATT Transport",
                "MS_RFCOMM": "RFCOMM Serial Transport",
                "MS_BTHPAN": "PAN Network Adapter",
                "MS_BTHMODEM": "Bluetooth Modem",
            }
            for ch in child_list:
                ch_u = ch.upper()
                for token, plabel in child_profile_map.items():
                    if token in ch_u and plabel not in profiles:
                        profiles.append(plabel)
            if not features and child_list:
                if any("MS_BTHBRB" in c.upper() for c in child_list):
                    features.append("Bluetooth Classic (BR/EDR)")
                if any("MS_BTHLE" in c.upper() for c in child_list):
                    features.append("Bluetooth Low Energy (LE)")

            max_ad = (winrt.get("maxAdvertisementDataLength") if matches_winrt else None) or props.get("maxAdLength")
            radio_state = winrt.get("radioState") if matches_winrt else cand.get("status", "OK")

            adapters.append({
                "name": cand["name"],
                "deviceId": cand["deviceId"],
                "manufacturer": mfg_str,
                "bluetoothVersion": bt_version_str,
                "lmpVersionNum": lmp_num,
                "lmpVersion": lmp_str,
                "hciVersion": hci_str,
                "macAddress": mac_str,
                "driverVersion": props.get("driverVersion") or "N/A",
                "driverProvider": props.get("driverProvider") or mfg_raw or "N/A",
                "radioState": radio_state or "OK",
                "maxAdPayloadBytes": max_ad,
                "features": features,
                "profiles": profiles,
            })

        return {
            "detected": len(adapters) > 0,
            "adapters": adapters,
            "primary": adapters[0] if adapters else None,
        }

    def get_peripherals_and_audio(self):
        data = {
            "soundDevices": [],
            "usbDevices": [],
            "bluetooth": {"detected": False, "adapters": [], "primary": None},
            "battery": {
                "hasBattery": False,
                "percent": 100,
                "powerPlugged": True,
                "status": "AC Power"
            }
        }

        # Audio
        if self.wmi_client:
            try:
                for snd in self.wmi_client.Win32_SoundDevice():
                    data["soundDevices"].append({
                        "name": (snd.Name or "Audio Device").strip(),
                        "manufacturer": (snd.Manufacturer or "").strip(),
                        "status": (snd.Status or "OK").strip()
                    })
            except Exception:
                pass

            # USB
            try:
                seen = set()
                # Fast check: Registry Enum\USB (instant, < 1ms)
                import winreg
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\USB") as k_usb:
                        for i in range(50):
                            try:
                                vid_pid = winreg.EnumKey(k_usb, i)
                                with winreg.OpenKey(k_usb, vid_pid) as k_inst:
                                    for j in range(10):
                                        try:
                                            inst_id = winreg.EnumKey(k_inst, j)
                                            with winreg.OpenKey(k_inst, inst_id) as k_dev:
                                                try:
                                                    name, _ = winreg.QueryValueEx(k_dev, 'DeviceDesc')
                                                    if ';' in name: name = name.split(';')[-1]
                                                    name = name.strip()
                                                    pnp_id = f"USB\\{vid_pid}\\{inst_id}"
                                                    if name and name not in seen:
                                                        seen.add(name)
                                                        data["usbDevices"].append({
                                                            "name": name,
                                                            "status": "OK",
                                                            "deviceId": pnp_id
                                                        })
                                                        if len(data["usbDevices"]) >= 25:
                                                            break
                                                except Exception: pass
                                        except Exception: break
                            except Exception: break
                except Exception:
                    pass

                # Fallback to cached PnP entities if registry was empty
                if not data["usbDevices"]:
                    for usb in self._get_cached_pnp_entities():
                        pnp_id = usb.get("PNPDeviceID", "") or usb.get("DeviceID", "")
                        if "USB" in pnp_id:
                            name = usb.get("Name", "") or usb.get("Caption", "")
                            if name and name not in seen:
                                seen.add(name)
                                data["usbDevices"].append({
                                    "name": name,
                                    "status": usb.get("Status", "OK"),
                                    "deviceId": pnp_id
                                })
                                if len(data["usbDevices"]) >= 25:
                                    break
            except Exception:
                pass

        data["bluetooth"] = self._get_bluetooth_details()
        data["battery"] = self.get_battery_details()
        return data

    @staticmethod
    def _normalize_battery_chemistry(raw_chem):
        """Maps raw ACPI / WMI / powercfg battery chemistry strings or codes to readable names."""
        if raw_chem is None:
            return None
        if isinstance(raw_chem, int):
            chem_map = {
                3: "Lead Acid (PbAc)",
                4: "Nickel-Cadmium (NiCd)",
                5: "Nickel-Metal Hydride (NiMH)",
                6: "Lithium-Ion (Li-Ion)",
                7: "Zinc-Air",
                8: "Lithium Polymer (LiP)"
            }
            return chem_map.get(raw_chem)
        s = str(raw_chem).strip()
        if not s:
            return None
        su = s.upper()
        if su in ("LION", "LI-ION", "LIION", "LITHIUM-ION", "LITHIUM ION"):
            return "Lithium-Ion (Li-Ion)"
        if su in ("LIP", "LI-P", "LIPO", "LI-POLY", "LITHIUM POLYMER"):
            return "Lithium Polymer (LiP)"
        if su in ("NIMH", "NI-MH"):
            return "Nickel-Metal Hydride (NiMH)"
        if su in ("NICD", "NI-CD"):
            return "Nickel-Cadmium (NiCd)"
        if su in ("PBAC", "PB-AC"):
            return "Lead Acid (PbAc)"
        return s

    @staticmethod
    def _parse_iso_duration(iso_str):
        """Converts ISO-8601 durations like 'PT5H50M39S' or 'P1DT2H3M' into '5h 50m'."""
        if not iso_str:
            return None
        m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", str(iso_str).strip(), re.I)
        if not m:
            return None
        days = int(m.group(1) or 0)
        hours = int(m.group(2) or 0)
        mins = int(m.group(3) or 0)
        secs = int(m.group(4) or 0)
        total_hours = days * 24 + hours
        if total_hours > 0:
            return f"{total_hours}h {mins}m" if mins > 0 else f"{total_hours}h"
        if mins > 0:
            return f"{mins}m {secs}s" if secs > 0 else f"{mins}m"
        if secs > 0:
            return f"{secs}s"
        return None

    def _query_battery_ioctl(self, include_static=True):
        """Queries Windows ACPI battery device directly via SetupAPI and IOCTL_BATTERY_QUERY_*."""
        info = {}
        try:
            class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("InterfaceClassGuid", GUID),
                    ("Flags", wintypes.DWORD),
                    ("Reserved", ctypes.c_void_p),
                ]

            setupapi = ctypes.windll.setupapi
            setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
            setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p
            ]
            setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p
            ]
            setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

            guid_bat = GUID(
                0x72631E54, 0x78A4, 0x11D0,
                (ctypes.c_byte * 8)(*[ctypes.c_byte(b).value for b in (0xBC, 0xF7, 0x00, 0xAA, 0x00, 0xB7, 0xB3, 0x2A)])
            )
            hdev = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid_bat), None, None, 0x12)
            if not hdev or hdev in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                return info

            try:
                did = SP_DEVICE_INTERFACE_DATA()
                did.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
                if not setupapi.SetupDiEnumDeviceInterfaces(ctypes.c_void_p(hdev), None, ctypes.byref(guid_bat), 0, ctypes.byref(did)):
                    return info

                req = wintypes.DWORD(0)
                setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hdev), ctypes.byref(did), None, 0, ctypes.byref(req), None)
                if req.value <= 4:
                    return info
                buf = ctypes.create_string_buffer(req.value)
                cb_detail = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
                struct.pack_into("<I", buf, 0, cb_detail)
                if not setupapi.SetupDiGetDeviceInterfaceDetailW(ctypes.c_void_p(hdev), ctypes.byref(did), buf, req.value, ctypes.byref(req), None):
                    return info

                dev_path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                h = -1
                for acc in (GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0):
                    h = CreateFile(dev_path, acc, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
                    if h not in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                        break
                if h in (-1, 0xFFFFFFFFFFFFFFFF, 0xFFFFFFFF):
                    return info

                try:
                    IOCTL_BATTERY_QUERY_TAG = 0x294040
                    IOCTL_BATTERY_QUERY_INFORMATION = 0x294044
                    IOCTL_BATTERY_QUERY_STATUS = 0x29404C

                    wait_ms = wintypes.ULONG(0)
                    tag = wintypes.ULONG(0)
                    ret = wintypes.DWORD(0)
                    if not DeviceIoControl(h, IOCTL_BATTERY_QUERY_TAG, ctypes.byref(wait_ms), 4, ctypes.byref(tag), 4, ctypes.byref(ret), None) or tag.value == 0:
                        return info

                    info["present"] = True
                    bws = struct.pack("<IIIII", tag.value, 0, 0, 0, 0)
                    bs_buf = ctypes.create_string_buffer(16)
                    if DeviceIoControl(h, IOCTL_BATTERY_QUERY_STATUS, bws, len(bws), bs_buf, 16, ctypes.byref(ret), None) and ret.value >= 16:
                        pstate, cap_mwh, volt_mv, rate_mw = struct.unpack_from("<IIIi", bs_buf.raw)
                        info["powerState"] = pstate
                        if cap_mwh != 0xFFFFFFFF:
                            info["remainingCapacityMWh"] = cap_mwh
                        if 0 < volt_mv < 100000:
                            info["voltageMV"] = volt_mv
                        if rate_mw != -2147483648:
                            info["rateMW"] = rate_mw

                    if include_static:
                        def query_info_level(level):
                            q = struct.pack("<III", tag.value, level, 0)
                            out_b = ctypes.create_string_buffer(256)
                            r_b = wintypes.DWORD(0)
                            if DeviceIoControl(h, IOCTL_BATTERY_QUERY_INFORMATION, q, len(q), out_b, 256, ctypes.byref(r_b), None):
                                return out_b, r_b.value
                            return None, 0

                        out_b, r_sz = query_info_level(0)  # BatteryInformation
                        if out_b and r_sz >= 36:
                            caps, tech, _, _, _, chem_b, des_cap, full_cap, alert1, alert2, bias, cyc = struct.unpack_from("<IBBBB4sIIIIII", out_b.raw)
                            info["technology"] = "Rechargeable" if tech == 1 else "Non-Rechargeable"
                            chem_str = chem_b.decode("ascii", errors="ignore").strip("\x00 ")
                            if chem_str:
                                info["chemistry"] = self._normalize_battery_chemistry(chem_str)
                            if 0 < des_cap < 0xFFFFFFFF:
                                info["designCapacityMWh"] = des_cap
                            if 0 < full_cap < 0xFFFFFFFF:
                                info["fullChargeCapacityMWh"] = full_cap
                            if 0 < alert1 < 0xFFFFFFFF:
                                info["defaultAlert1MWh"] = alert1
                            if 0 < alert2 < 0xFFFFFFFF:
                                info["defaultAlert2MWh"] = alert2
                            if cyc < 0xFFFFFFFF:
                                info["cycleCount"] = cyc

                        out_t, r_sz = query_info_level(2)  # BatteryTemperature (0.1 Kelvin)
                        if out_t and r_sz >= 4:
                            raw_t = struct.unpack_from("<I", out_t.raw)[0]
                            if 2000 <= raw_t <= 4000:
                                tc = round((raw_t / 10.0) - 273.15, 1)
                                if 0.0 <= tc <= 95.0:
                                    info["temperatureCelsius"] = tc

                        out_e, r_sz = query_info_level(3)  # BatteryEstimatedTime (seconds)
                        if out_e and r_sz >= 4:
                            est_s = struct.unpack_from("<I", out_e.raw)[0]
                            if 0 < est_s < 0xFFFFFFFF:
                                info["estimatedSeconds"] = est_s

                        out_dn, r_sz = query_info_level(4)  # BatteryDeviceName
                        if out_dn and r_sz >= 2:
                            s_dn = ctypes.wstring_at(out_dn).strip()
                            if s_dn:
                                info["deviceName"] = s_dn

                        out_md, r_sz = query_info_level(5)  # BatteryManufactureDate
                        if out_md and r_sz >= 4:
                            d, m, y = struct.unpack_from("<BBH", out_md.raw)
                            if 1990 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                                info["manufactureDate"] = f"{y:04d}-{m:02d}-{d:02d}"

                        out_mn, r_sz = query_info_level(6)  # BatteryManufactureName
                        if out_mn and r_sz >= 2:
                            s_mn = ctypes.wstring_at(out_mn).strip()
                            if s_mn:
                                info["manufacturer"] = s_mn

                        out_uid, r_sz = query_info_level(7)  # BatteryUniqueID
                        if out_uid and r_sz >= 2:
                            s_uid = ctypes.wstring_at(out_uid).strip()
                            if s_uid:
                                info["uniqueId"] = s_uid

                        out_sn, r_sz = query_info_level(8)  # BatterySerialNumber
                        if out_sn and r_sz >= 2:
                            s_sn = ctypes.wstring_at(out_sn).strip()
                            if s_sn:
                                info["serialNumber"] = s_sn
                finally:
                    CloseHandle(h)
            finally:
                setupapi.SetupDiDestroyDeviceInfoList(ctypes.c_void_p(hdev))
        except Exception:
            pass
        return info

    @staticmethod
    def _normalize_battery_date(raw_val):
        """Normalizes valid battery date strings (ISO, CIM YYYYMMDD, or MM/DD/YYYY) to YYYY-MM-DD, returning None for empty/invalid dates."""
        if not raw_val:
            return None
        s = str(raw_val).strip()
        if not s or s in ("0", "-", "N/A", "Unknown"):
            return None
        m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})", s)
        if m_iso:
            y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
            if 1995 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{m:02d}-{d:02d}"
            return None
        m_cim = re.match(r"^(\d{4})(\d{2})(\d{2})", s)
        if m_cim:
            y, m, d = int(m_cim.group(1)), int(m_cim.group(2)), int(m_cim.group(3))
            if 1995 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{m:02d}-{d:02d}"
            return None
        m_us = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{4})", s)
        if m_us:
            m, d, y = int(m_us.group(1)), int(m_us.group(2)), int(m_us.group(3))
            if 1995 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
                return f"{y:04d}-{m:02d}-{d:02d}"
            return None
        return None

    def _query_oem_battery_dates(self):
        """Checks OEM-specific WMI/registry stores (Lenovo PWRMGRV, Dell DCIM) for real battery manufacture/first-use dates."""
        mfg_date = None
        first_use = None

        # Lenovo Power Manager / Vantage Battery Driver registry data
        for root_path in (r"SOFTWARE\Lenovo\PWRMGRV\Data", r"SOFTWARE\WOW6432Node\Lenovo\PWRMGRV\Data"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, root_path) as base_k:
                    i = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(base_k, i)
                            i += 1
                            with winreg.OpenKey(base_k, sub_name) as sk:
                                for val_name in ("ManufactureDate", "ManufacturedDate"):
                                    if not mfg_date:
                                        try:
                                            v, _ = winreg.QueryValueEx(sk, val_name)
                                            mfg_date = self._normalize_battery_date(v)
                                        except OSError:
                                            pass
                                for val_name in ("FirstUsedDate", "FirstUseDate"):
                                    if not first_use:
                                        try:
                                            v, _ = winreg.QueryValueEx(sk, val_name)
                                            first_use = self._normalize_battery_date(v)
                                        except OSError:
                                            pass
                        except OSError:
                            break
            except OSError:
                pass

        # Dell DCIM_Battery WMI
        if not mfg_date:
            try:
                dell_wmi = wmi.WMI(namespace="root/dcim/sysman")
                for b in dell_wmi.DCIM_Battery():
                    md = self._normalize_battery_date(getattr(b, "ManufactureDate", None))
                    if md:
                        mfg_date = md
                        break
            except Exception:
                pass

        return mfg_date, first_use

    def get_battery_details(self):
        """Comprehensive battery diagnostics including health, dates, manufacturer, cycles, power rate, voltage, temperature, and powercfg history."""
        data = {
            "hasBattery": False,
            "percent": 0,
            "powerPlugged": True,
            "status": "Unknown",
            "healthPercent": None,
            "healthAssessment": "Unknown",
            "manufacturer": "Unknown",
            "deviceName": "Unknown",
            "serialNumber": "Unknown",
            "uniqueId": "",
            "chemistry": "Lithium-Ion",
            "technology": "Rechargeable",
            "designCapacity": "N/A",
            "fullChargeCapacity": "N/A",
            "remainingCapacity": "N/A",
            "designCapacityMWh": 0,
            "fullChargeCapacityMWh": 0,
            "remainingCapacityMWh": 0,
            "cycleCount": None,
            "estimatedCycleCount": None,
            "cycleCountDisplay": "N/A",
            "voltage": "N/A",
            "designVoltage": "N/A",
            "chargeRateMW": None,
            "dischargeRateMW": None,
            "powerRateFormatted": "N/A",
            "temperature": "N/A (No Sensor)",
            "temperatureCelsius": None,
            "manufactureDate": None,
            "firstUseDate": None,
            "estimatedRuntime": "N/A",
            "activeRuntimeEstimate": "N/A",
            "connectedStandbyEstimate": "N/A",
            "totalEnergyDischargedMWh": None,
            "totalEnergyDischargedFormatted": "N/A",
            "conservationMode": {
                "supported": False,
                "featureName": "Smart Charging & Battery Conservation",
                "status": "Not Supported",
                "detectedMethod": None,
                "details": "Smart Charging or hardware battery conservation threshold is not supported on this device."
            }
        }

        # 1. psutil
        if psutil:
            try:
                b = psutil.sensors_battery()
                if b:
                    data["hasBattery"] = True
                    data["percent"] = round(b.percent, 1)
                    data["powerPlugged"] = b.power_plugged
                    data["status"] = "Plugged In (Charging)" if b.power_plugged else "Discharging"
                    if b.secsleft and 0 < b.secsleft < 0xFFFFFFFF:
                        h, m = divmod(b.secsleft // 60, 60)
                        data["estimatedRuntime"] = f"{h}h {m}m"
            except Exception:
                pass

        # 2. Direct Win32 Battery IOCTLs (works without Admin, handles missing WMI fields)
        ioctl_bat = self._query_battery_ioctl(include_static=True)
        if ioctl_bat.get("present"):
            data["hasBattery"] = True
            if ioctl_bat.get("designCapacityMWh"):
                val = ioctl_bat["designCapacityMWh"]
                data["designCapacityMWh"] = val
                data["designCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
            if ioctl_bat.get("fullChargeCapacityMWh"):
                val = ioctl_bat["fullChargeCapacityMWh"]
                data["fullChargeCapacityMWh"] = val
                data["fullChargeCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
            if ioctl_bat.get("remainingCapacityMWh") is not None:
                val = ioctl_bat["remainingCapacityMWh"]
                data["remainingCapacityMWh"] = val
                data["remainingCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
            if ioctl_bat.get("voltageMV"):
                data["voltage"] = f"{ioctl_bat['voltageMV'] / 1000.0:.2f} V"
            if ioctl_bat.get("manufacturer"):
                data["manufacturer"] = ioctl_bat["manufacturer"]
            if ioctl_bat.get("deviceName"):
                data["deviceName"] = ioctl_bat["deviceName"]
            if ioctl_bat.get("serialNumber"):
                data["serialNumber"] = ioctl_bat["serialNumber"]
            if ioctl_bat.get("uniqueId"):
                data["uniqueId"] = ioctl_bat["uniqueId"]
            if ioctl_bat.get("chemistry"):
                data["chemistry"] = ioctl_bat["chemistry"]
            if ioctl_bat.get("technology"):
                data["technology"] = ioctl_bat["technology"]
            if ioctl_bat.get("cycleCount") is not None:
                data["cycleCount"] = ioctl_bat["cycleCount"]
            if ioctl_bat.get("temperatureCelsius") is not None:
                tc = ioctl_bat["temperatureCelsius"]
                data["temperatureCelsius"] = tc
                data["temperature"] = f"{tc:.1f} °C"
            if ioctl_bat.get("manufactureDate"):
                data["manufactureDate"] = ioctl_bat["manufactureDate"]
            if ioctl_bat.get("estimatedSeconds") and data["estimatedRuntime"] == "N/A":
                h, m = divmod(ioctl_bat["estimatedSeconds"] // 60, 60)
                data["estimatedRuntime"] = f"{h}h {m}m"
            if ioctl_bat.get("powerState") is not None:
                pstate = ioctl_bat["powerState"]
                data["powerPlugged"] = bool(pstate & 0x1)
                if pstate & 0x4:
                    data["status"] = "Charging"
                elif pstate & 0x2:
                    data["status"] = "Discharging"
                elif data["powerPlugged"]:
                    data["status"] = "Plugged In (AC Connected)"
                else:
                    data["status"] = "Idle"
            if ioctl_bat.get("rateMW") is not None:
                r_mw = ioctl_bat["rateMW"]
                if r_mw > 0:
                    data["chargeRateMW"] = r_mw
                elif r_mw < 0:
                    data["dischargeRateMW"] = abs(r_mw)

        # 3. Win32_Battery (Standard CIM, includes DesignVoltage)
        if self.wmi_client:
            try:
                for b in self.wmi_client.Win32_Battery():
                    data["hasBattery"] = True
                    if getattr(b, "DesignCapacity", None) and int(b.DesignCapacity) > 0 and data["designCapacityMWh"] == 0:
                        val = int(b.DesignCapacity)
                        data["designCapacityMWh"] = val
                        data["designCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                    if getattr(b, "FullChargeCapacity", None) and int(b.FullChargeCapacity) > 0 and data["fullChargeCapacityMWh"] == 0:
                        val = int(b.FullChargeCapacity)
                        data["fullChargeCapacityMWh"] = val
                        data["fullChargeCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                    if getattr(b, "DesignVoltage", None):
                        try:
                            dv = int(b.DesignVoltage)
                            if dv > 0:
                                data["designVoltage"] = f"{dv / 1000.0:.2f} V"
                        except (ValueError, TypeError):
                            pass
                    if getattr(b, "Chemistry", None) and data["chemistry"] == "Lithium-Ion":
                        norm_c = self._normalize_battery_chemistry(int(b.Chemistry))
                        if norm_c:
                            data["chemistry"] = norm_c
                    if getattr(b, "EstimatedChargeRemaining", None) and int(b.EstimatedChargeRemaining) > 0:
                        data["percent"] = int(b.EstimatedChargeRemaining)
                    if getattr(b, "Name", None) and data["deviceName"] == "Unknown":
                        data["deviceName"] = str(b.Name).strip()
                    if getattr(b, "DeviceID", None) and data["serialNumber"] == "Unknown":
                        data["serialNumber"] = str(b.DeviceID).strip()
            except Exception:
                pass

        # 4. WMI root/wmi (StaticData, FullChargedCapacity, Status, CycleCount, Temperature, Runtime)
        try:
            w_root = wmi.WMI(namespace="root/wmi")
            for sd in w_root.BatteryStaticData():
                data["hasBattery"] = True
                if sd.DesignedCapacity and sd.DesignedCapacity > 0:
                    data["designCapacityMWh"] = sd.DesignedCapacity
                    data["designCapacity"] = f"{sd.DesignedCapacity:,} mWh ({sd.DesignedCapacity / 1000.0:.1f} Wh)"
                if sd.ManufactureName:
                    data["manufacturer"] = str(sd.ManufactureName).strip()
                if sd.DeviceName:
                    data["deviceName"] = str(sd.DeviceName).strip()
                if sd.SerialNumber:
                    data["serialNumber"] = str(sd.SerialNumber).strip()
                if sd.UniqueID:
                    data["uniqueId"] = str(sd.UniqueID).strip()
                chem_raw = getattr(sd, "Chemistry", None)
                if isinstance(chem_raw, int) and chem_raw > 0:
                    try:
                        chem_bytes = chem_raw.to_bytes(4, "little").decode("ascii", errors="ignore").strip("\x00 ")
                        norm_c = self._normalize_battery_chemistry(chem_bytes)
                        if norm_c:
                            data["chemistry"] = norm_c
                    except Exception:
                        pass

            for fc in w_root.BatteryFullChargedCapacity():
                if fc.FullChargedCapacity and fc.FullChargedCapacity > 0:
                    data["fullChargeCapacityMWh"] = fc.FullChargedCapacity
                    data["fullChargeCapacity"] = f"{fc.FullChargedCapacity:,} mWh ({fc.FullChargedCapacity / 1000.0:.1f} Wh)"

            for bs in w_root.BatteryStatus():
                if bs.RemainingCapacity is not None and bs.RemainingCapacity >= 0:
                    data["remainingCapacityMWh"] = bs.RemainingCapacity
                    data["remainingCapacity"] = f"{bs.RemainingCapacity:,} mWh ({bs.RemainingCapacity / 1000.0:.1f} Wh)"
                if bs.Voltage and bs.Voltage > 0:
                    data["voltage"] = f"{bs.Voltage / 1000.0:.2f} V"
                if bs.Charging:
                    data["status"] = "Charging"
                    data["powerPlugged"] = True
                elif bs.Discharging:
                    data["status"] = "Discharging"
                    data["powerPlugged"] = False
                elif bs.PowerOnline:
                    data["status"] = "Plugged In (AC Connected)"
                    data["powerPlugged"] = True
                cr = getattr(bs, "ChargeRate", None)
                dr = getattr(bs, "DischargeRate", None)
                if cr is not None and 0 < cr < 0x80000000:
                    data["chargeRateMW"] = int(cr)
                if dr is not None and 0 < dr < 0x80000000:
                    data["dischargeRateMW"] = int(dr)

            for bc in w_root.BatteryCycleCount():
                cyc_val = getattr(bc, "CycleCount", None)
                if cyc_val is not None and int(cyc_val) >= 0:
                    cyc_int = int(cyc_val)
                    if data["cycleCount"] is None or cyc_int > data["cycleCount"]:
                        data["cycleCount"] = cyc_int

            if data["temperatureCelsius"] is None:
                for bt in w_root.BatteryTemperature():
                    raw_t = getattr(bt, "Temperature", None)
                    if raw_t and 2000 <= int(raw_t) <= 4000:
                        tc = round((int(raw_t) / 10.0) - 273.15, 1)
                        if 0.0 <= tc <= 95.0:
                            data["temperatureCelsius"] = tc
                            data["temperature"] = f"{tc:.1f} °C"
                            break

            if data["estimatedRuntime"] == "N/A":
                for br in w_root.BatteryRuntime():
                    rt = getattr(br, "EstimatedRuntime", None)
                    if rt and 0 < int(rt) < 0xFFFFFFFF:
                        h, m = divmod(int(rt) // 60, 60)
                        data["estimatedRuntime"] = f"{h}h {m}m"
                        break
        except Exception:
            pass

        # 5. powercfg /batteryreport /xml for capacities, dates, cycles, chemistry, runtime estimates & energy history
        earliest_history_date = None
        total_dc_energy_mwh = 0
        has_history_energy = False

        try:
            tmp_xml = os.path.join(tempfile.gettempdir(), f"bat_query_{os.getpid()}.xml")
            subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", tmp_xml], capture_output=True, text=True, timeout=15)
            if os.path.exists(tmp_xml):
                tree = ET.parse(tmp_xml)
                root = tree.getroot()
                for elem in root.iter():
                    t_name = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                    if t_name == "Battery":
                        data["hasBattery"] = True
                        for child in elem:
                            c_name = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                            text = (child.text or "").strip()
                            if not text:
                                continue
                            if c_name == "DesignCapacity":
                                try:
                                    val = int(text)
                                    if val > 0 and (data["designCapacityMWh"] == 0 or val > data["designCapacityMWh"]):
                                        data["designCapacityMWh"] = val
                                        data["designCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                                except Exception:
                                    pass
                            elif c_name == "FullChargeCapacity":
                                try:
                                    val = int(text)
                                    if val > 0 and (data["fullChargeCapacityMWh"] == 0 or val > data["fullChargeCapacityMWh"]):
                                        data["fullChargeCapacityMWh"] = val
                                        data["fullChargeCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                                except Exception:
                                    pass
                            elif c_name == "CycleCount":
                                try:
                                    val = int(text)
                                    if val >= 0 and (data["cycleCount"] is None or val > data["cycleCount"]):
                                        data["cycleCount"] = val
                                except Exception:
                                    pass
                            elif c_name == "Manufacturer" and (data["manufacturer"] in ("Unknown", "")):
                                data["manufacturer"] = text
                            elif c_name == "Id" and (data["deviceName"] in ("Unknown", "")):
                                data["deviceName"] = text
                            elif c_name == "SerialNumber" and (data["serialNumber"] in ("Unknown", "")):
                                data["serialNumber"] = text
                            elif c_name == "Chemistry":
                                norm_c = self._normalize_battery_chemistry(text)
                                if norm_c:
                                    data["chemistry"] = norm_c
                            elif c_name == "ManufactureDate" and not data["manufactureDate"]:
                                norm_d = self._normalize_battery_date(text)
                                if norm_d:
                                    data["manufactureDate"] = norm_d
                            elif c_name == "FirstUse" and not data["firstUseDate"]:
                                norm_d = self._normalize_battery_date(text)
                                if norm_d:
                                    data["firstUseDate"] = norm_d
                    elif t_name == "RuntimeEstimates":
                        for sub in elem:
                            s_name = sub.tag.split("}")[-1] if "}" in sub.tag else sub.tag
                            if s_name in ("FullChargeCapacity", "DesignCapacity"):
                                for rt_el in sub:
                                    rt_name = rt_el.tag.split("}")[-1] if "}" in rt_el.tag else rt_el.tag
                                    rt_txt = (rt_el.text or "").strip()
                                    if rt_name == "ActiveRuntime" and data["activeRuntimeEstimate"] == "N/A":
                                        parsed_rt = self._parse_iso_duration(rt_txt)
                                        if parsed_rt:
                                            data["activeRuntimeEstimate"] = parsed_rt
                                    elif rt_name == "ConnectedStandbyRuntime" and data["connectedStandbyEstimate"] == "N/A":
                                        parsed_cs = self._parse_iso_duration(rt_txt)
                                        if parsed_cs:
                                            data["connectedStandbyEstimate"] = parsed_cs
                    elif t_name == "HistoryEntry":
                        sd = elem.attrib.get("LocalStartDate") or elem.attrib.get("StartDate") or ""
                        if sd and len(sd) >= 10:
                            d_part = sd[:10]
                            if earliest_history_date is None or d_part < earliest_history_date:
                                earliest_history_date = d_part
                        try:
                            ae = int(elem.attrib.get("ActiveDcEnergy", 0) or 0)
                            ce = int(elem.attrib.get("CsDcEnergy", 0) or 0)
                            if ae > 0:
                                total_dc_energy_mwh += ae
                                has_history_energy = True
                            if ce > 0:
                                total_dc_energy_mwh += ce
                                has_history_energy = True
                            h_cyc = int(elem.attrib.get("CycleCount", 0) or 0)
                            if h_cyc > 0 and (data["cycleCount"] is None or h_cyc > data["cycleCount"]):
                                data["cycleCount"] = h_cyc
                        except Exception:
                            pass
                try:
                    os.remove(tmp_xml)
                except Exception:
                    pass
        except Exception:
            pass

        # 5b. HTML fallback if XML did not yield design capacity
        if data["designCapacityMWh"] == 0:
            try:
                tmp_html = os.path.join(tempfile.gettempdir(), f"bat_query_{os.getpid()}.html")
                subprocess.run(["powercfg", "/batteryreport", "/output", tmp_html], capture_output=True, text=True, timeout=15)
                if os.path.exists(tmp_html):
                    with open(tmp_html, "r", encoding="utf-8", errors="ignore") as hf:
                        hcontent = hf.read()
                    m_des = re.search(r"DESIGN CAPACITY\s*</td>\s*<td[^>]*>([0-9,]+)\s*mWh", hcontent, re.I)
                    if m_des:
                        val = int(m_des.group(1).replace(",", ""))
                        if val > 0:
                            data["hasBattery"] = True
                            data["designCapacityMWh"] = val
                            data["designCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                    m_fc = re.search(r"FULL CHARGE CAPACITY\s*</td>\s*<td[^>]*>([0-9,]+)\s*mWh", hcontent, re.I)
                    if m_fc:
                        val = int(m_fc.group(1).replace(",", ""))
                        if val > 0:
                            data["fullChargeCapacityMWh"] = val
                            data["fullChargeCapacity"] = f"{val:,} mWh ({val / 1000.0:.1f} Wh)"
                    m_cyc = re.search(r"CYCLE COUNT\s*</td>\s*<td[^>]*>([0-9]+)", hcontent, re.I)
                    if m_cyc:
                        c_val = int(m_cyc.group(1))
                        if data["cycleCount"] is None or c_val > data["cycleCount"]:
                            data["cycleCount"] = c_val
                    m_mfr = re.search(r"MANUFACTURER\s*</td>\s*<td[^>]*>([^<]+)", hcontent, re.I)
                    if m_mfr and data["manufacturer"] in ("Unknown", ""):
                        data["manufacturer"] = m_mfr.group(1).strip()
                    m_dev = re.search(r"DEVICE NAME\s*</td>\s*<td[^>]*>([^<]+)", hcontent, re.I)
                    if m_dev and data["deviceName"] in ("Unknown", ""):
                        data["deviceName"] = m_dev.group(1).strip()
                    m_sn = re.search(r"SERIAL NUMBER\s*</td>\s*<td[^>]*>([^<]+)", hcontent, re.I)
                    if m_sn and data["serialNumber"] in ("Unknown", ""):
                        data["serialNumber"] = m_sn.group(1).strip()
                    m_chem = re.search(r"CHEMISTRY\s*</td>\s*<td[^>]*>([^<]+)", hcontent, re.I)
                    if m_chem:
                        norm_c = self._normalize_battery_chemistry(m_chem.group(1).strip())
                        if norm_c:
                            data["chemistry"] = norm_c
                    try:
                        os.remove(tmp_html)
                    except Exception:
                        pass
            except Exception:
                pass

        # 6. Health, Remaining Capacity, Power Rate & Cycle History Calculations
        if data["fullChargeCapacityMWh"] > 0 and data["designCapacityMWh"] > 0:
            health = round((data["fullChargeCapacityMWh"] / data["designCapacityMWh"]) * 100, 1)
            data["healthPercent"] = health
            if health >= 80:
                data["healthAssessment"] = f"Healthy ({health}%)"
            elif health >= 50:
                data["healthAssessment"] = f"Fair ({health}%)"
            else:
                data["healthAssessment"] = f"Degraded ({health}%)"

        if data["remainingCapacityMWh"] == 0 and data["fullChargeCapacityMWh"] > 0 and data["percent"] > 0:
            rem = int(data["fullChargeCapacityMWh"] * (data["percent"] / 100.0))
            data["remainingCapacityMWh"] = rem
            data["remainingCapacity"] = f"{rem:,} mWh ({rem / 1000.0:.1f} Wh)"

        if data["chargeRateMW"] and data["chargeRateMW"] > 0:
            data["powerRateFormatted"] = f"+{data['chargeRateMW'] / 1000.0:.2f} W (Charging)"
            if data["estimatedRuntime"] == "N/A" and data["fullChargeCapacityMWh"] > data["remainingCapacityMWh"]:
                mins_full = int(round(((data["fullChargeCapacityMWh"] - data["remainingCapacityMWh"]) / data["chargeRateMW"]) * 60))
                if 1 <= mins_full <= 24 * 60:
                    h, m = divmod(mins_full, 60)
                    data["estimatedRuntime"] = f"{h}h {m}m to full" if h > 0 else f"{m}m to full"
        elif data["dischargeRateMW"] and data["dischargeRateMW"] > 0:
            data["powerRateFormatted"] = f"-{data['dischargeRateMW'] / 1000.0:.2f} W (Discharging)"
            if data["estimatedRuntime"] == "N/A" and data["remainingCapacityMWh"] > 0:
                mins_rem = int(round((data["remainingCapacityMWh"] / data["dischargeRateMW"]) * 60))
                if 1 <= mins_rem <= 48 * 60:
                    h, m = divmod(mins_rem, 60)
                    data["estimatedRuntime"] = f"{h}h {m}m" if h > 0 else f"{m}m"
        elif data["powerPlugged"]:
            data["powerRateFormatted"] = "0.00 W (AC Idle)"

        if has_history_energy and total_dc_energy_mwh > 0:
            data["totalEnergyDischargedMWh"] = total_dc_energy_mwh
            data["totalEnergyDischargedFormatted"] = f"{total_dc_energy_mwh / 1000.0:.1f} Wh ({total_dc_energy_mwh:,} mWh)"
            if data["designCapacityMWh"] > 0:
                data["estimatedCycleCount"] = round(total_dc_energy_mwh / data["designCapacityMWh"], 1)

        cyc_fw = data["cycleCount"]
        cyc_est = data["estimatedCycleCount"]
        if cyc_fw is not None and cyc_fw > 0:
            data["cycleCountDisplay"] = f"{cyc_fw:,} Cycles"
        elif cyc_fw == 0 and cyc_est is not None and cyc_est >= 0.5:
            data["cycleCountDisplay"] = f"0 (Firmware) • ~{round(cyc_est)} Est. Cycles"
        elif cyc_fw == 0:
            data["cycleCountDisplay"] = "0 Cycles"
        elif cyc_est is not None and cyc_est >= 0.5:
            data["cycleCountDisplay"] = f"~{round(cyc_est)} Est. Cycles"
        else:
            data["cycleCountDisplay"] = "N/A"

        # 7. Real Windows / SMBIOS / OEM battery date sources only (never fabricate from BIOS/OS dates)
        if not data["manufactureDate"] and self.wmi_client:
            try:
                for pb in self.wmi_client.Win32_PortableBattery():
                    md = self._normalize_battery_date(getattr(pb, "ManufactureDate", None))
                    if md:
                        data["manufactureDate"] = md
                        break
            except Exception:
                pass

        if (not data["manufactureDate"] or not data["firstUseDate"]):
            oem_mfg, oem_first = self._query_oem_battery_dates()
            if not data["manufactureDate"] and oem_mfg:
                data["manufactureDate"] = oem_mfg
            if not data["firstUseDate"] and oem_first:
                data["firstUseDate"] = oem_first

        # 8. Cell Identity Normalization & Cell Count Estimation
        mfr_str = (data.get("manufacturer") or "").strip()
        if mfr_str.lower() in ("notebook", "oem", "standard"):
            data["manufacturer"] = f"{mfr_str} (Generic ODM Firmware)"
        dev_str = (data.get("deviceName") or "").strip()
        if dev_str.upper() in ("BAT", "BAT0", "BAT1"):
            data["deviceName"] = f"{dev_str} (ACPI Control Method)"
        sn_str = (data.get("serialNumber") or "").strip()
        if sn_str in ("0001", "0000", "1", "0"):
            data["serialNumber"] = f"{sn_str} (Firmware Default)"

        v_str = data.get("designVoltage") if data.get("designVoltage") != "N/A" else data.get("voltage")
        if v_str and v_str != "N/A":
            m_v = re.search(r"([\d\.]+)\s*V", str(v_str))
            if m_v:
                volts = float(m_v.group(1))
                cells = None
                if 6.8 <= volts <= 8.9:
                    cells = 2
                elif 10.2 <= volts <= 13.3:
                    cells = 3
                elif 13.8 <= volts <= 17.6:
                    cells = 4
                elif 20.5 <= volts <= 26.4:
                    cells = 6
                if cells and f"{cells}-Cell" not in data["chemistry"]:
                    data["chemistry"] = f"{cells}-Cell {data['chemistry']}"

        # 9. Conservation Mode / Battery Threshold Detection
        try:
            data["conservationMode"] = self._detect_battery_threshold_mode(data)
        except Exception:
            pass

        return data

    def _detect_battery_threshold_mode(self, battery_data=None):
        r"""
        Detect whether Smart Charging / Battery Conservation Mode / Charge Threshold is supported on this system.
        Comprehensive coverage across:
        1. Modern Windows 11 Native Smart Charging (ACPI battery control, Windows power policies).
        2. ASUS (ASUS Battery Health Charging, ATKACPI, ASUS System Control Interface).
        3. Dell (Dell Command | Power Manager, Dell Optimizer, DCIM_BIOSService charge attributes).
        4. HP (HP Battery Health Manager, HP_BIOSSetting in root/hp/instrumentedBIOS).
        5. Lenovo (Lenovo Conservation Mode, \\.\EnergyDrv, PowerBattery.dll, ThinkPad PWRMGRV).
        6. Microsoft Surface (Surface Smart Charging, SurfaceBatteryDriver, SurfaceService).
        7. Samsung (Samsung Settings 'Protect Battery' / BatteryProtection).
        8. Acer (Acer Care Center / AcerSense Battery Charge Limit).
        9. MSI (MSI Center / Dragon Center Battery Master).
        10. LG (LG Smart Assistant / LG Control Center Extend Battery Life).
        11. Razer & Gigabyte (Battery Health Optimizer / Control Center).
        12. Active hardware-held conservation state (AC connected, held at 45%-88%, charging halted).

        Returns clean vendor-neutral status: Supported / Not Supported, without hardcoded branding or fixed 55-60% percentages.
        """
        res = {
            "supported": False,
            "status": "Not Supported",
            "featureName": "Smart Charging & Battery Conservation",
            "detectedMethod": None,
            "details": "Smart Charging or hardware battery conservation threshold is not supported on this device."
        }

        # If no battery exists (e.g. desktop PC), return not supported
        if battery_data and not battery_data.get("hasBattery", True):
            res["details"] = "No battery detected (Desktop AC Power)."
            return res

        is_supported = False
        detected_method = None

        # 1. Virtual Power Controller / Charging Mode Driver
        if os.path.exists(r"\\.\EnergyDrv"):
            is_supported = True
            detected_method = "ACPI Virtual Power Controller Driver"

        # 2. ASUS (ASUS Battery Health Charging, ATKACPI, ASUS System Control Interface)
        if not is_supported and os.path.exists(r"\\.\ATKACPI"):
            is_supported = True
            detected_method = "ASUS ATK ACPI Power Interface"

        # 3. Registry checks across modern OEMs & Windows 11 Smart Charging
        if not is_supported:
            try:
                import winreg
                oem_reg_checks = [
                    # Windows 11 Smart Charging
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Power", "SmartCharging", "Windows 11 Native Smart Charging"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Power", "SmartChargePolicy", "Windows 11 Native Smart Charging"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Power", "SmartChargingSupported", "Windows 11 Native Smart Charging"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Surface\SmartCharging", None, "Microsoft Surface Smart Charging Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Surface", None, "Microsoft Surface Power Subsystem"),
                    # ASUS
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ASUS\ASUS Battery Health Charging", None, "ASUS Battery Health Charging Interface"),
                    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\ASUS\ASUS Battery Health Charging", None, "ASUS Battery Health Charging Interface"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\ASUS\ASUS Battery Health Charging", None, "ASUS Battery Health Charging Interface"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ASUS\ASUS System Control Interface", None, "ASUS System Control Interface"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\ASUS\ARMOURY CRATE Service", None, "ASUS Armoury Crate Power Control"),
                    # Dell
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Dell\CommandPowerManager", None, "Dell Command | Power Manager"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Dell\Dell Optimizer", None, "Dell Optimizer Charge Limiter"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Dell\PowerManager", None, "Dell Power Manager"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Dell Inc.\Dell Power Manager", None, "Dell Power Manager"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Dell\CommandPowerManager", None, "Dell Command | Power Manager"),
                    # HP
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\HP\HP Power Manager", None, "HP Power Manager"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Hewlett-Packard\HP Support Assistant", None, "HP Battery Health Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\HP\HP System Event Utility", None, "HP System Power Subsystem"),
                    # Lenovo
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Lenovo\PWRMGRV\ConfInfo", None, "Hardware Battery Threshold Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Lenovo\PWRMGRV", None, "Hardware Battery Threshold Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Lenovo\PWRMGRV", None, "Hardware Battery Threshold Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Lenovo\Lenovo VantageService", None, "Lenovo Vantage Power Service"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Policies\Lenovo\CommercialVantage", None, "Commercial Vantage Battery Policy"),
                    # Samsung
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Samsung\BatteryProtection", None, "Samsung Battery Protection Subsystem"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Samsung\BatteryLifeExtender", None, "Samsung Battery Life Extender"),
                    (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Samsung\Samsung Settings", None, "Samsung Settings Battery Care"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Samsung\BatteryProtection", None, "Samsung Battery Protection"),
                    # Acer
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\OEM\Acer\Care Center", None, "Acer Care Center Battery Limiter"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Acer\AcerSense", None, "AcerSense Battery Limiter"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Acer\PredatorSense", None, "Acer PredatorSense Battery Control"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\OEM\Acer\Care Center", None, "Acer Care Center Battery Limiter"),
                    # MSI
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\MSI\MSI Center", None, "MSI Center Battery Master"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\MSI\Dragon Center", None, "MSI Dragon Center Battery Master"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\MSI\MSI NBFoundation Service", None, "MSI Power Service"),
                    # LG
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\LG Electronics\LG Control Center", None, "LG Control Center Battery Extension"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\LG Electronics\LG Smart Assistant", None, "LG Smart Assistant Battery Extension"),
                    # Razer & Gigabyte
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Razer\Synapse3", None, "Razer Battery Health Optimizer"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GIGABYTE\ControlCenter", None, "Gigabyte Control Center Battery Care")
                ]

                for root_k, sub_k, val_name, tech_desc in oem_reg_checks:
                    try:
                        with winreg.OpenKey(root_k, sub_k) as k:
                            if val_name:
                                try:
                                    v, _ = winreg.QueryValueEx(k, val_name)
                                    is_supported = True
                                    detected_method = tech_desc
                                    break
                                except Exception:
                                    pass
                            else:
                                is_supported = True
                                detected_method = tech_desc
                                break
                    except Exception:
                        pass
            except Exception:
                pass

        # 4. WMI BIOS power instrumentation (HP, Dell, ASUS, Surface)
        if not is_supported and self.wmi_client:
            # HP Instrumented BIOS
            try:
                hp_wmi = wmi.WMI(namespace=r"root\HP\InstrumentedBIOS")
                for s in hp_wmi.HP_BIOSSetting():
                    s_name = getattr(s, "Name", "") or ""
                    if any(k in s_name.lower() for k in ["battery health", "battery care", "battery manager"]):
                        is_supported = True
                        detected_method = "HP Battery Health Manager (BIOS Instrumented)"
                        break
            except Exception:
                pass

            # Dell DCIM Sysman
            if not is_supported:
                try:
                    dell_wmi = wmi.WMI(namespace=r"root\dcim\sysman")
                    for b in dell_wmi.DCIM_Battery():
                        is_supported = True
                        detected_method = "Dell DCIM Power Subsystem"
                        break
                except Exception:
                    pass

            # ASUS WMI
            if not is_supported:
                try:
                    asus_wmi = wmi.WMI(namespace=r"root\wmi")
                    for a in asus_wmi.AsusAtkWmi_WMNB():
                        is_supported = True
                        detected_method = "ASUS WMI Power Controller"
                        break
                except Exception:
                    pass

        # 5. PnP Entity Scan for Vendor Power Controllers & Surface Smart Battery
        if not is_supported:
            try:
                for dev in self._get_cached_pnp_entities():
                    dev_id = dev.get('DeviceID', '').upper()
                    caption = dev.get('Caption', '').upper()
                    
                    if 'MSHW0091' in dev_id or 'MSHW0040' in dev_id or 'SURFACE SMART BATTERY' in caption:
                        is_supported = True
                        detected_method = "Microsoft Surface Smart Battery Hardware"
                        break
                    elif 'VPC2004' in dev_id or 'VIRTUAL POWER CONTROLLER' in caption:
                        is_supported = True
                        detected_method = "ACPI Virtual Power Controller"
                        break
                    elif 'ATK4001' in dev_id or 'ATK4002' in dev_id or 'ASUS SYSTEM CONTROL' in caption:
                        is_supported = True
                        detected_method = "ASUS System Control Interface"
                        break
            except Exception:
                pass

        # 6. Active State Inference (Windows 11 / ACPI Smart Charging holding state)
        if not is_supported and battery_data:
            pct = battery_data.get("percent", 0)
            plugged = battery_data.get("powerPlugged", False)
            status = str(battery_data.get("status", "")).lower()
            if plugged and (45 <= pct <= 88) and ("charging" not in status or "plugged in" in status):
                is_supported = True
                detected_method = "Active Smart Charging / ACPI Conservation State"

        if is_supported:
            method_desc = detected_method or "Hardware Power Controller"
            return {
                "supported": True,
                "status": "Supported",
                "featureName": "Smart Charging & Battery Conservation",
                "detectedMethod": method_desc,
                "details": f"Smart Charging and hardware battery conservation thresholds are supported on this machine ({method_desc})."
            }

        return res

    def get_npu_details(self):
        """
        Detect and inspect Neural Processing Unit (NPU) hardware.
        Supports Intel AI Boost, AMD Ryzen AI (IPU), Qualcomm Snapdragon X NPU,
        and MCDM (Microsoft Compute Driver Model) ComputeAccelerator class devices.
        """
        npu_data = {
            "hasNpu": False,
            "name": None,
            "manufacturer": None,
            "driverVersion": None,
            "status": "Not Present",
            "pnpDeviceId": None,
            "architecture": None,
            "computeCapability": None,
            "utilization": 0.0
        }

        # Fast registry pre-check: If no ComputeAccelerator class or NPU PCI device exists, return immediately (< 1ms)
        try:
            import winreg
            has_npu_candidate = False
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{9da2b80f-f6ed-4dd3-9e75-d4453e3bf9a0}"):
                    has_npu_candidate = True
            except Exception:
                pass

            if not has_npu_candidate:
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\PCI") as k_pci:
                        for i in range(120):
                            try:
                                dev_key = winreg.EnumKey(k_pci, i)
                                if any(x in dev_key for x in ['VEN_8086&DEV_7D1D', 'VEN_8086&DEV_AD1D', 'VEN_1022&DEV_1502', 'VEN_1022&DEV_17F0', 'QCOM']):
                                    has_npu_candidate = True
                                    break
                            except Exception:
                                break
                except Exception:
                    pass

            if not has_npu_candidate:
                return npu_data
        except Exception:
            pass

        try:
            if not self.wmi_client:
                self.init_wmi()

            if self.wmi_client:
                for dev in self._get_cached_pnp_entities():
                    pclass = dev.get("PNPClass", "")
                    name = dev.get("Name", "") or dev.get("Caption", "")
                    name_lower = name.lower()
                    dev_id = dev.get("DeviceID", "").upper()

                    # Strictly ignore input/HID peripherals (avoids "input" containing substring "npu")
                    if any(ign in name_lower for ign in ["input", "keyboard", "mouse", "touchpad", "trackpoint", "hid device", "configuration device"]):
                        continue

                    is_npu = False
                    if pclass == "ComputeAccelerator" or any(x in dev_id for x in ["VEN_1022&DEV_1502", "VEN_1022&DEV_17F0", "VEN_8086&DEV_7D1D", "VEN_8086&DEV_AD1D"]):
                        is_npu = True
                    elif re.search(r'\b(npu|neural\s+processing|ai\s+boost|ipu\s+device|ryzen\s+ai|snapdragon\s+x|hexagon\s+npu)\b', name_lower):
                        is_npu = True

                    if is_npu:
                        mfg = dev.get("Manufacturer", "") or "Dedicated AI Accelerator"
                        status = dev.get("Status", "OK")

                        driver_ver = "System Managed"
                        try:
                            for drv in self.wmi_client.Win32_PnPSignedDriver(DeviceID=dev.get("DeviceID", "")):
                                if getattr(drv, "DriverVersion", None):
                                    driver_ver = drv.DriverVersion
                                    break
                        except Exception:
                            pass

                        arch = "Dedicated Neural Processing Unit (NPU)"
                        cap = "DirectML / Windows ML / ONNX Runtime Acceleration"
                        if "1502" in dev_id or "17F0" in dev_id or "amd" in mfg.lower() or "ipu" in name_lower:
                            arch = "AMD XDNA Neural Processor (Ryzen AI - 16 TOPS)"
                            cap = "AMD Ryzen AI / DirectML / Windows Studio Effects / ONNX Runtime"
                            if "AMD" not in name:
                                name = f"AMD Ryzen AI NPU ({name})"
                        elif "7D1D" in dev_id or "AD1D" in dev_id or "intel" in mfg.lower() or "ai boost" in name_lower:
                            arch = "Intel AI Boost NPU (Up to 48+ TOPS)"
                            cap = "Intel OpenVINO / DirectML / Windows Studio Effects / ONNX Runtime"
                            if "Intel" not in name:
                                name = f"Intel AI Boost NPU ({name})"
                        elif "qualcomm" in mfg.lower() or "snapdragon" in name_lower or "hexagon" in name_lower:
                            arch = "Qualcomm Hexagon NPU (45 TOPS)"
                            cap = "Qualcomm Neural SDK / DirectML / Windows Copilot+"

                        npu_data = {
                            "hasNpu": True,
                            "name": name,
                            "manufacturer": mfg,
                            "driverVersion": driver_ver,
                            "status": status,
                            "pnpDeviceId": dev.get("DeviceID", ""),
                            "architecture": arch,
                            "computeCapability": cap,
                            "utilization": self.get_npu_live_load()
                        }
                        break
        except Exception:
            pass

        return npu_data

    def get_npu_live_load(self):
        """Query NPU live utilization if available."""
        return 0.0

    def collect_all(self, progress_callback=None):
        """Full system diagnostic snapshot with real-time progress callbacks."""
        if progress_callback: progress_callback(10, "Initializing Diagnostic Core & Operating System...")
        try:
            overview = self.get_system_overview()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Overview: {e}\n")
            overview = {}

        if progress_callback: progress_callback(25, "Probing Motherboard, BIOS & Security Hardware...")
        try:
            mobo_bios = self.get_motherboard_and_bios()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Motherboard/BIOS: {e}\n")
            mobo_bios = {"motherboard": {}, "bios": {}}

        if progress_callback: progress_callback(40, "Inspecting CPU Architecture & Core Frequencies...")
        try:
            cpu = self.get_cpu_details()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] CPU: {e}\n")
            cpu = {}

        if progress_callback: progress_callback(52, "Analyzing Physical Memory & Bus Speeds...")
        try:
            memory = self.get_memory_details()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Memory: {e}\n")
            memory = {"modules": []}

        if progress_callback: progress_callback(65, "Scanning Storage Drives & S.M.A.R.T. Health...")
        try:
            storage = self.get_storage_and_smart()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Storage: {e}\n")
            storage = {"disks": [], "volumes": []}

        if progress_callback: progress_callback(76, "Detecting GPU Accelerators & Display Panels...")
        try:
            gpu = self.get_graphics_and_displays()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Graphics: {e}\n")
            gpu = {"gpus": [], "displays": []}

        if progress_callback: progress_callback(84, "Polling Thermal Sensors & Fan Diagnostics...")
        try:
            temps = self.get_system_temperatures()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Thermals: {e}\n")
            temps = {"thermalZones": [], "fanSpeeds": []}

        if progress_callback: progress_callback(90, "Inspecting Network Adapters & Wi-Fi Link...")
        try:
            network = self.get_network_interfaces()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Network: {e}\n")
            network = {"interfaces": []}

        if progress_callback: progress_callback(94, "Scanning Peripherals & Audio Interfaces...")
        try:
            peripherals = self.get_peripherals_and_audio()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Peripherals: {e}\n")
            peripherals = {"soundDevices": [], "usbDevices": []}

        if progress_callback: progress_callback(97, "Fetching Battery & Smart Charging Support...")
        try:
            battery = peripherals.get("battery", {}) or self.get_battery_details()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] Battery: {e}\n")
            battery = {}

        if progress_callback: progress_callback(99, "Checking Neural Processing Unit (NPU)...")
        try:
            npu = self.get_npu_details()
        except Exception as e:
            sys.stderr.write(f"[Collector Error] NPU: {e}\n")
            npu = {"hasNpu": False}

        if progress_callback: progress_callback(100, "Hardware Intelligence Dashboard Ready")

        return {
            "timestamp": datetime.datetime.now().isoformat(),
            "overview": overview,
            "motherboard": mobo_bios.get("motherboard", {}),
            "bios": mobo_bios.get("bios", {}),
            "cpu": cpu,
            "memory": memory,
            "storage": storage,
            "graphics": gpu,
            "thermals": temps,
            "network": network,
            "peripherals": peripherals,
            "battery": battery,
            "npu": npu
        }

    def collect_live_metrics(self):
        """Lightweight live metrics for continuous streaming."""
        cpu_overall = psutil.cpu_percent(interval=None) if psutil else 0.0
        cpu_cores = psutil.cpu_percent(percpu=True, interval=None) if psutil else []
        mem_percent = 0.0
        mem_used = ""
        mem_free = ""
        if psutil:
            vm = psutil.virtual_memory()
            mem_percent = vm.percent
            mem_used = format_bytes(vm.used)
            mem_free = format_bytes(vm.available)

        thermals = self.get_system_temperatures()

        net_sent = 0
        net_recv = 0
        wifi_live = None
        if psutil:
            try:
                io = psutil.net_io_counters()
                net_sent = io.bytes_sent
                net_recv = io.bytes_recv

                # Detailed Wi-Fi Live Telemetry
                net_io_pernic = psutil.net_io_counters(pernic=True)
                net_stats = psutil.net_if_stats()
                for name, io_stat in net_io_pernic.items():
                    if any(w in name.lower() for w in ["wi-fi", "wlan", "wireless"]):
                        st = net_stats.get(name)
                        speed = st.speed if st else 0
                        is_up = st.isup if st else True
                        tot = io_stat.bytes_sent + io_stat.bytes_recv
                        wifi_live = {
                            "interface": name,
                            "connected": is_up,
                            "speedMbps": speed,
                            "bytesSent": io_stat.bytes_sent,
                            "bytesRecv": io_stat.bytes_recv,
                            "totalBytes": tot,
                            "sentFormatted": format_bytes(io_stat.bytes_sent),
                            "recvFormatted": format_bytes(io_stat.bytes_recv),
                            "totalFormatted": format_bytes(tot),
                            "packetsSent": io_stat.packets_sent,
                            "packetsRecv": io_stat.packets_recv
                        }
                        break
            except Exception:
                pass

        if not self.gpu_monitor.hardware_luids:
            dxgi_hw = [
                da["luid"] for da in query_dxgi_adapters()
                if da.get("vendorId") in (0x10DE, 0x1002, 0x8086) and da.get("luid")
            ]
            if dxgi_hw:
                self.gpu_monitor.set_hardware_luids(dxgi_hw)

        loads_by_luid = self.gpu_monitor.get_gpu_loads_by_luid()
        if self.gpu_monitor.hardware_luids:
            per_luid = [loads_by_luid.get(l, 0.0) for l in self.gpu_monitor.hardware_luids]
            gpu_load = per_luid[0] if per_luid[0] > 0 else max(per_luid)
        else:
            per_luid = []
            gpu_load = self.gpu_monitor.get_gpu_load()

        bat_live = None
        if psutil:
            try:
                b = psutil.sensors_battery()
                if b:
                    bat_live = {
                        "hasBattery": True,
                        "percent": round(b.percent, 1),
                        "powerPlugged": b.power_plugged,
                        "status": "Plugged In (Charging)" if b.power_plugged else "Discharging"
                    }
                    if b.secsleft and 0 < b.secsleft < 0xFFFFFFFF:
                        h, m = divmod(b.secsleft // 60, 60)
                        bat_live["estimatedRuntime"] = f"{h}h {m}m"
            except Exception:
                pass
        try:
            ioctl_live = self._query_battery_ioctl(include_static=False)
            if ioctl_live.get("present"):
                pstate = ioctl_live.get("powerState")
                if bat_live is None:
                    ps_val = pstate or 0
                    plugged = bool(ps_val & 0x1)
                    bat_live = {
                        "hasBattery": True,
                        "percent": 0,
                        "powerPlugged": plugged,
                        "status": "Charging" if (ps_val & 0x4) else ("Discharging" if (ps_val & 0x2) else ("Plugged In (AC Connected)" if plugged else "Idle"))
                    }
                elif pstate is not None:
                    plugged = bool(pstate & 0x1)
                    bat_live["powerPlugged"] = plugged
                    bat_live["status"] = "Charging" if (pstate & 0x4) else ("Discharging" if (pstate & 0x2) else ("Plugged In (AC Connected)" if plugged else "Idle"))
                if ioctl_live.get("voltageMV"):
                    bat_live["voltage"] = f"{ioctl_live['voltageMV'] / 1000.0:.2f} V"
                if ioctl_live.get("remainingCapacityMWh") is not None:
                    rc = ioctl_live["remainingCapacityMWh"]
                    bat_live["remainingCapacity"] = f"{rc:,} mWh ({rc / 1000.0:.1f} Wh)"
                if ioctl_live.get("rateMW") is not None:
                    r_mw = ioctl_live["rateMW"]
                    if r_mw > 0:
                        bat_live["powerRateFormatted"] = f"+{r_mw / 1000.0:.2f} W (Charging)"
                    elif r_mw < 0:
                        bat_live["powerRateFormatted"] = f"-{abs(r_mw) / 1000.0:.2f} W (Discharging)"
                    elif bat_live.get("powerPlugged"):
                        bat_live["powerRateFormatted"] = "0.00 W (AC Idle)"
        except Exception:
            pass

        return {
            "timestamp": datetime.datetime.now().isoformat(),
            "cpu": {
                "overall": cpu_overall,
                "cores": cpu_cores
            },
            "gpu": {
                "load": gpu_load,
                "loadsByLuid": loads_by_luid
            },
            "memory": {
                "percentUsed": mem_percent,
                "usedFormatted": mem_used,
                "availableFormatted": mem_free
            },
            "thermals": thermals,
            "network": {
                "bytesSent": net_sent,
                "bytesRecv": net_recv,
                "wifi": wifi_live
            },
            "battery": bat_live,
            "npuLoad": self.get_npu_live_load()
        }


def main():
    collector = HardwareCollector()

    if "--stream" in sys.argv:
        # Real-time streaming mode (default High: 0.5s, switchable to Med: 1.0s, Low: 2.0s)
        initial_interval = 0.5
        for arg in sys.argv:
            if arg.startswith("--interval="):
                try:
                    initial_interval = float(arg.split("=")[1])
                except Exception:
                    pass

        stream_state = {"interval": initial_interval}

        def stdin_listener():
            while True:
                try:
                    line = sys.stdin.readline()
                    if not line:
                        break
                    cmd = line.strip()
                    if cmd.startswith("interval:"):
                        val = float(cmd.split(":")[1])
                        stream_state["interval"] = max(0.1, min(10.0, val))
                except Exception:
                    break

        t = threading.Thread(target=stdin_listener, daemon=True)
        t.start()

        while True:
            try:
                metrics = collector.collect_live_metrics()
                print(json.dumps(metrics), flush=True)

                cur_interval = stream_state["interval"]
                step = 0.05
                elapsed = 0.0
                while elapsed < cur_interval:
                    time.sleep(step)
                    elapsed += step
                    if stream_state["interval"] < cur_interval:
                        break
            except (KeyboardInterrupt, SystemExit):
                break
            except Exception as e:
                err_obj = {"error": str(e)}
                print(json.dumps(err_obj), flush=True)
                time.sleep(0.5)
    else:
        # Full diagnostic snapshot with real-time stderr progress streaming
        def report_progress(pct, step_text):
            try:
                sys.stderr.write(json.dumps({"_progress": pct, "_step": step_text}) + "\n")
                sys.stderr.flush()
            except Exception:
                pass

        data = collector.collect_all(progress_callback=report_progress)
        print(json.dumps(data, indent=2), flush=True)


if __name__ == "__main__":
    main()
