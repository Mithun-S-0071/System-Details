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
from ctypes import wintypes
import struct
import platform
import subprocess
import datetime
import traceback
import threading
import tempfile
import xml.etree.ElementTree as ET
import re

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
PropertyStandardQuery = 0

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
    35: "LPDDR5"
}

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
        self.init_counter()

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

    def get_gpu_load(self):
        if not self.pdh or not self.hQuery or not self.hCounter:
            return 0.0
        try:
            res = self.pdh.PdhCollectQueryData(self.hQuery)
            if res != 0:
                return 0.0
            buffer_size = wintypes.DWORD(0)
            item_count = wintypes.DWORD(0)
            PDH_FMT_DOUBLE = 0x00000200
            self.pdh.PdhGetFormattedCounterArrayW(self.hCounter, PDH_FMT_DOUBLE, ctypes.byref(buffer_size), ctypes.byref(item_count), None)
            if buffer_size.value > 0:
                buf = ctypes.create_string_buffer(buffer_size.value)
                res2 = self.pdh.PdhGetFormattedCounterArrayW(self.hCounter, PDH_FMT_DOUBLE, ctypes.byref(buffer_size), ctypes.byref(item_count), buf)
                if res2 == 0 and item_count.value > 0:
                    items = ctypes.cast(buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM))
                    total = 0.0
                    for i in range(item_count.value):
                        total += items[i].doubleValue
                    return min(100.0, max(0.0, round(total, 1)))
        except Exception:
            pass
        return 0.0


class AmdThermalMonitor:
    """Official AMD Display Library (ADL) native thermal monitor for Radeon / Vega graphics and Ryzen APUs."""
    def __init__(self):
        self.adl = None
        self.active = False
        self.adl_malloc = None
        self.init_adl()

    def init_adl(self):
        try:
            dll_path = r"C:\Windows\System32\atiadlxx.dll"
            if os.path.exists(dll_path):
                self.adl = ctypes.windll.LoadLibrary(dll_path)
                @ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int)
                def adl_malloc(size):
                    return ctypes.windll.kernel32.LocalAlloc(0x0040, size)
                self.adl_malloc = adl_malloc
                if self.adl.ADL_Main_Control_Create(self.adl_malloc, 1) == 0:
                    self.active = True
        except Exception:
            self.active = False

    def get_temperature(self):
        if not self.active or not self.adl:
            return None
        try:
            temp_val = ctypes.c_int()
            if hasattr(self.adl, 'ADL2_OverdriveN_Temperature_Get'):
                if self.adl.ADL2_OverdriveN_Temperature_Get(None, 0, 1, ctypes.byref(temp_val)) == 0 and temp_val.value > 0:
                    return round(temp_val.value / 1000.0, 1)
            if hasattr(self.adl, 'ADL2_Overdrive6_Temperature_Get'):
                class ADLTemperature(ctypes.Structure):
                    _fields_ = [("iSize", ctypes.c_int), ("iTemperature", ctypes.c_int)]
                t = ADLTemperature(ctypes.sizeof(ADLTemperature), 0)
                if self.adl.ADL2_Overdrive6_Temperature_Get(None, 0, ctypes.byref(t)) == 0 and t.iTemperature > 0:
                    return round(t.iTemperature / 1000.0, 1)
        except Exception:
            pass
        return None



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


CPU_CLOCK_SPECS = {
    # AMD Ryzen Mobile & Desktop (Zen, Zen+, Zen 2, Zen 3, Zen 3+, Zen 4)
    # Ryzen 2000 Mobile (Zen / Raven Ridge)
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
    # Ryzen 6000 / 7000 / 8000
    r"6600U\b": (2900, 4500),
    r"6800U\b": (2700, 4700),
    r"6600H\b": (3300, 4500),
    r"6800H\b": (3200, 4700),
    r"6900HX\b": (3300, 4900),
    r"7530U\b": (2000, 4500),
    r"7730U\b": (2000, 4500),
    r"7640HS\b": (4300, 5000),
    r"7840HS\b": (3800, 5100),
    r"7940HS\b": (4000, 5200),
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
    r"8845HS\b": (3800, 5100),
    # Intel Core 8th-14th Gen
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
    r"13400\b": (2500, 4600),
    r"13600K\b": (3500, 5100),
    r"13700K\b": (3400, 5400),
    r"13900K\b": (3000, 5800),
    r"14400\b": (2500, 4700),
    r"14600K\b": (3500, 5300),
    r"14700K\b": (3400, 5600),
    r"14700\b": (2100, 5400),
    r"14900K\b": (3200, 6000),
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

    # 3. Read registry ~MHz for hardware base frequency if still not found
    if base_mhz == 0:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                mhz_reg, _ = winreg.QueryValueEx(k, "~MHz")
                if mhz_reg and mhz_reg > 500:
                    base_mhz = int(round(mhz_reg, -1))
        except Exception:
            pass

    # 4. Fallback base clock to SMBIOS MaxClockSpeed (which is the nominal base clock in Windows SMBIOS Type 4)
    if base_mhz == 0 and wmi_max_clock and wmi_max_clock > 0:
        base_mhz = int(wmi_max_clock)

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

            try:
                for cs in self.wmi_client.Win32_ComputerSystem():
                    data["manufacturer"] = (cs.Manufacturer or "Unknown").strip()
                    data["model"] = (cs.Model or "Unknown").strip()
                    data["systemType"] = cs.SystemType or ""
                    data["domain"] = cs.Domain or ""
                    data["systemSKU"] = getattr(cs, "SystemSKUNumber", "") or ""
                    break
            except Exception:
                pass

        return data

    def get_motherboard_and_bios(self):
        data = {
            "motherboard": {
                "manufacturer": "Unknown",
                "product": "Unknown",
                "version": "",
                "serialNumber": ""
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

            try:
                for bios in self.wmi_client.Win32_BIOS():
                    data["bios"]["vendor"] = (bios.Manufacturer or "").strip()
                    data["bios"]["version"] = (bios.Version or "").strip()
                    data["bios"]["smbiosVersion"] = (bios.SMBIOSBIOSVersion or "").strip()
                    data["bios"]["smbiosMajor"] = str(bios.SMBIOSMajorVersion or "")
                    data["bios"]["smbiosMinor"] = str(bios.SMBIOSMinorVersion or "")
                    data["bios"]["releaseDate"] = parse_wmi_date(bios.ReleaseDate)
                    break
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

        data["virtualizationFirmwareEnabled"] = virt_firmware_enabled
        return data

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

        if self.wmi_client:
            try:
                for mem in self.wmi_client.Win32_PhysicalMemory():
                    cap = int(mem.Capacity or 0)
                    speed = mem.Speed or 0
                    smbios_type = getattr(mem, "SMBIOSMemoryType", None)
                    mem_type_code = mem.MemoryType or 0
                    mem_type_str = SMBIOS_MEMORY_TYPES.get(smbios_type, SMBIOS_MEMORY_TYPES.get(mem_type_code, "DDR"))

                    data["modules"].append({
                        "bankLabel": (mem.BankLabel or "").strip(),
                        "deviceLocator": (mem.DeviceLocator or "DIMM").strip(),
                        "capacityBytes": cap,
                        "capacityFormatted": format_bytes(cap),
                        "speedMHz": speed,
                        "manufacturer": (mem.Manufacturer or "Unknown").strip(),
                        "partNumber": (mem.PartNumber or "").strip(),
                        "serialNumber": (mem.SerialNumber or "").strip(),
                        "memoryType": mem_type_str
                    })
            except Exception:
                pass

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
        # Check MSFT_PhysicalDisk (Win8+)
        msft_media = {}
        msft_bus = {}
        msft_health = {}
        try:
            storage_wmi = wmi.WMI(namespace="microsoft/windows/storage")
            for pd in storage_wmi.MSFT_PhysicalDisk():
                m_type = {0: "Unspecified", 3: "HDD", 4: "SSD", 5: "SCM"}.get(pd.MediaType, "Unknown")
                b_type = BUS_TYPES.get(pd.BusType, f"Bus {pd.BusType}")
                h_status = {0: "Healthy (OK)", 1: "Warning", 2: "Unhealthy"}.get(pd.HealthStatus, "Unknown")
                msft_media[pd.FriendlyName] = m_type
                msft_bus[pd.FriendlyName] = b_type
                msft_health[pd.FriendlyName] = h_status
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
                    device_id = f"\\\\.\\PhysicalDrive{p_idx}"

                    # Deduce media type (SSD vs HDD)
                    # Check volume media types or msft_media
                    detected_media = msft_media.get(model, None)
                    if not detected_media:
                        # Fallback to volume seek penalty
                        for vol in data["volumes"]:
                            if vol["mediaType"] in ["SSD", "HDD"]:
                                detected_media = vol["mediaType"]
                                break
                    if not detected_media:
                        # Check name heuristic
                        if "SSD" in model.upper() or "NVME" in model.upper() or "SOLID" in model.upper():
                            detected_media = "SSD"
                        else:
                            detected_media = "HDD"

                    detected_bus = msft_bus.get(model, interface)
                    if "NVME" in model.upper():
                        detected_bus = "NVMe"

                    disk_obj = {
                        "index": p_idx,
                        "deviceId": device_id,
                        "model": model,
                        "serialNumber": serial,
                        "mediaType": detected_media,
                        "busType": detected_bus,
                        "sizeBytes": size_bytes,
                        "sizeFormatted": format_bytes(size_bytes),
                        "partitions": disk.Partitions or 0,
                        "status": status,
                        "health": msft_health.get(model, "Good" if status == "OK" else "Warning"),
                        "temperature": None,
                        "smartAttributes": []
                    }

                    # Extract SMART data directly using true physical drive index
                    smart_attrs, drive_temp = self._extract_smart_ioctl(p_idx)
                    has_raw_smart = len(smart_attrs) > 0
                    if smart_attrs:
                        disk_obj["smartAttributes"] = smart_attrs
                    else:
                        # Provide standard baseline attributes from WMI status
                        disk_obj["smartNotice"] = "Requires Administrator privileges to read low-level vendor registers from drive controller."
                    
                    disk_obj["hasRawSmart"] = has_raw_smart
                    if drive_temp:
                        disk_obj["temperature"] = drive_temp
                    elif has_raw_smart:
                        disk_obj["temperature"] = "N/A"

                    # Calculate SSD Wear, Remaining Health %, TBW, Power-On Time, Power Cycles, and HDD Reallocated Sectors
                    ssd_health_pct = None
                    ssd_wear_pct = None
                    tbw_val = None
                    tbw_formatted = "N/A"
                    power_on_hours = None
                    power_on_formatted = "N/A"
                    power_cycles = None
                    power_cycles_formatted = "N/A"
                    reallocated_sectors = None

                    # 1. Parse from SMART attributes
                    for a in smart_attrs:
                        aid = a.get("id")
                        raw = a.get("raw", 0)
                        curr = a.get("current", 0)

                        if aid == 0x09:  # Power-On Hours
                            power_on_hours = raw
                            days = raw // 24
                            power_on_formatted = f"{raw:,} Hours (~{days} Days)" if days > 0 else f"{raw:,} Hours"
                        elif aid == 0x0C:  # Power Cycle Count
                            power_cycles = raw
                            power_cycles_formatted = f"{raw:,} Cycles"
                        elif aid in [0x05, 0xC4]:  # Reallocated Sectors Count / Reallocation Event Count
                            if reallocated_sectors is None or aid == 0x05:
                                reallocated_sectors = raw
                        elif aid == 0xE7 and curr > 0:  # SSD Life Left
                            ssd_health_pct = curr
                            ssd_wear_pct = max(0, 100 - curr)
                        elif aid == 0xCA:  # Remaining Life (Crucial, Micron, SanDisk, Kingston)
                            if 0 < curr <= 100:
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr) if raw == 0 else raw
                        elif aid == 0xAD:  # Average Erase / Wear Leveling
                            if 0 < curr < 100:
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr)
                            elif curr == 100:
                                # In Phison S11 (Kingston SA400), byte 2-3 is Average Erase Count
                                avg_erase = (raw >> 16) & 0xFFFF
                                if 0 < avg_erase < 10000:
                                    calc_wear = min(100, int(round(avg_erase / 15.0)))
                                    ssd_wear_pct = calc_wear
                                    ssd_health_pct = max(0, 100 - calc_wear)
                        elif aid == 0xE9 and ssd_health_pct is None:  # Media Wearout Indicator
                            if 0 < curr <= 100:
                                ssd_health_pct = curr
                                ssd_wear_pct = max(0, 100 - curr)

                        if aid == 0xF1 and tbw_val is None:  # Total LBAs Written / Total Host Writes
                            if raw > 100_000_000:
                                tbw_val = (raw * 512) / (1024.0 ** 3) / 1000.0
                            elif raw > 0:
                                # Raw value is in GB (e.g. Kingston SA400 raw 38170 = 38,170 GB)
                                tbw_val = raw / 1000.0
                        elif aid == 0xF6 and tbw_val is None:  # Crucial / SMI / Phison Host LBAs Written
                            if raw > 1_000_000:
                                # 512-byte sectors (e.g. Crucial BX500: 37,982,955,939 sectors = 18,106 GB = 18.11 TBW)
                                tbw_val = (raw * 512) / (1024.0 ** 3) / 1000.0

                    # 2. Check Windows StorageReliabilityCounter (for NVMe or modern Windows 10/11)
                    try:
                        storage_wmi = wmi.WMI(namespace="microsoft/windows/storage")
                        for pd in storage_wmi.MSFT_PhysicalDisk():
                            if pd.DeviceId == str(p_idx) or str(pd.FriendlyName).strip().lower() == model.lower():
                                for rc in storage_wmi.MSFT_StorageReliabilityCounter():
                                    if rc.DeviceId == pd.DeviceId:
                                        if rc.Wear is not None and (ssd_wear_pct is None or ssd_wear_pct == 0):
                                            ssd_wear_pct = int(rc.Wear)
                                            ssd_health_pct = max(0, 100 - ssd_wear_pct)
                                        if rc.PowerOnHours is not None and (power_on_hours is None or power_on_hours == 0):
                                            power_on_hours = int(rc.PowerOnHours)
                                            days = power_on_hours // 24
                                            power_on_formatted = f"{power_on_hours:,} Hours (~{days} Days)" if days > 0 else f"{power_on_hours:,} Hours"
                                        break
                                break
                    except Exception:
                        pass

                    if tbw_val is not None and tbw_val > 0:
                        tbw_formatted = f"{tbw_val:.2f} TBW"

                    if detected_media == "SSD":
                        if ssd_health_pct is None:
                            ssd_health_pct = 100 if status == "OK" else 85
                            ssd_wear_pct = 100 - ssd_health_pct
                        elif ssd_wear_pct is None:
                            ssd_wear_pct = max(0, 100 - ssd_health_pct)

                    disk_obj["ssdHealthPercent"] = ssd_health_pct
                    disk_obj["ssdWearPercent"] = ssd_wear_pct
                    disk_obj["tbwFormatted"] = tbw_formatted
                    disk_obj["powerOnHours"] = power_on_hours
                    disk_obj["powerOnTimeFormatted"] = power_on_formatted
                    disk_obj["powerCycleCount"] = power_cycles
                    disk_obj["powerCyclesFormatted"] = power_cycles_formatted
                    disk_obj["reallocatedSectors"] = reallocated_sectors
                    disk_obj["reallocatedSectorsFormatted"] = f"{reallocated_sectors:,}" if reallocated_sectors is not None else "0 (Good)"

                    data["disks"].append(disk_obj)
            except Exception:
                pass

        return data

    def _extract_smart_ioctl(self, drive_index):
        """Attempts to read low-level SMART attributes via IOCTL_STORAGE_PREDICT_FAIL and fallback IOCTLs."""
        attributes = []
        drive_temp = None

        drive_path = f"\\\\.\\PhysicalDrive{drive_index}"
        h = CreateFile(drive_path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
        if h == -1 or h == 0xFFFFFFFFFFFFFFFF or h == 0xFFFFFFFF:
            h = CreateFile(drive_path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)

        if h != -1 and h != 0xFFFFFFFFFFFFFFFF and h != 0xFFFFFFFF:
            try:
                # 1. First try modern IOCTL_STORAGE_PREDICT_FAIL (Works with SATA, AHCI, NVMe, Windows 7+)
                spf = STORAGE_PREDICT_FAILURE()
                bytes_ret = wintypes.DWORD()
                res = DeviceIoControl(h, IOCTL_STORAGE_PREDICT_FAIL, None, 0, ctypes.byref(spf), ctypes.sizeof(spf), ctypes.byref(bytes_ret), None)
                if res and bytes_ret.value >= 516:
                    smart_data = bytes(spf.VendorSpecific)
                    attributes, drive_temp = self._parse_smart_data_block(smart_data)

                # 2. Fallback to legacy SMART_RCV_DRIVE_DATA if needed
                if not attributes:
                    in_buf = bytearray(32)
                    struct.pack_into("<IBBBBBBBB", in_buf, 0, 512, 0xD0, 0, 0, 0, 0x4F, 0xC2, 0xB0, drive_index)
                    out_smart = ctypes.create_string_buffer(528)
                    res_legacy = DeviceIoControl(h, SMART_RCV_DRIVE_DATA, (ctypes.c_char * 32).from_buffer(in_buf), 32, out_smart, 528, ctypes.byref(bytes_ret), None)
                    if res_legacy and bytes_ret.value >= 528:
                        smart_data = out_smart.raw[16:528]
                        attributes, drive_temp = self._parse_smart_data_block(smart_data)
            except Exception:
                pass
            finally:
                CloseHandle(h)

        # 3. Fallback to WMI root\wmi MSStorageDriver_FailurePredictData
        if not attributes:
            try:
                wmi_root = wmi.WMI(namespace="root/wmi")
                for data_item in wmi_root.MSStorageDriver_FailurePredictData():
                    inst = str(data_item.InstanceName).lower()
                    if f"disk{drive_index}" in inst or f"drive{drive_index}" in inst:
                        raw_wmi = bytes(data_item.VendorSpecific)
                        attrs, t_val = self._parse_smart_data_block(raw_wmi)
                        if attrs:
                            attributes = attrs
                            if t_val:
                                drive_temp = t_val
                            break
            except Exception:
                pass

        return attributes, drive_temp

    def _parse_smart_data_block(self, smart_data):
        attributes = []
        drive_temp = None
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

            attr_name = SMART_ATTRIBUTE_NAMES.get(attr_id, f"Vendor Specific ({attr_id:#04x})")
            is_critical = attr_id in [0x05, 0x0A, 0xBB, 0xBC, 0xC5, 0xC6]

            status_str = "OK"
            if is_critical and raw > 0:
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
                "threshold": 0,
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

        if self.wmi_client:
            try:
                for v in self.wmi_client.Win32_VideoController():
                    name = (v.Name or "Unknown GPU").strip()
                    vram = int(v.AdapterRAM or 0)
                    driver_ver = (v.DriverVersion or "").strip()
                    driver_date = parse_wmi_date(v.DriverDate)
                    res_w = v.CurrentHorizontalResolution or 0
                    res_h = v.CurrentVerticalResolution or 0
                    refresh = v.CurrentRefreshRate or 0
                    status = (v.Status or "OK").strip()

                    # Deduce GPU vendor
                    name_upper = name.upper()
                    vendor = "Unknown"
                    if "NVIDIA" in name_upper or "GEFORCE" in name_upper or "QUADRO" in name_upper:
                        vendor = "NVIDIA"
                    elif "AMD" in name_upper or "RADEON" in name_upper:
                        vendor = "AMD"
                    elif "INTEL" in name_upper or "IRIS" in name_upper or "ARC" in name_upper:
                        vendor = "Intel"

                    gpu_load = self.gpu_monitor.get_gpu_load()
                    data["gpus"].append({
                        "name": name,
                        "vendor": vendor,
                        "load": gpu_load,
                        "vramBytes": vram,
                        "vramFormatted": format_bytes(vram) if vram > 0 else "System Dynamic VRAM",
                        "driverVersion": driver_ver,
                        "driverDate": driver_date,
                        "resolution": f"{res_w} x {res_h}" if res_w > 0 else "N/A",
                        "refreshRate": f"{refresh} Hz" if refresh > 0 else "N/A",
                        "status": status
                    })
            except Exception:
                pass

            try:
                for mon in self.wmi_client.Win32_DesktopMonitor():
                    m_name = (mon.Name or "Generic Monitor").strip()
                    res_w = mon.ScreenWidth or 0
                    res_h = mon.ScreenHeight or 0
                    data["displays"].append({
                        "name": m_name,
                        "resolution": f"{res_w} x {res_h}" if res_w > 0 else "Primary Display",
                        "status": (mon.Status or "OK").strip()
                    })
            except Exception:
                pass

        return data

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

        # 1. AMD Radeon / APU Temperature via official atiadlxx.dll
        amd_t = self.amd_thermal.get_temperature()
        if amd_t and 15 <= amd_t <= 115:
            data["gpuTemp"] = amd_t
            if data["cpuPackageTemp"] is None:
                data["cpuPackageTemp"] = amd_t
                data["sensorSource"] = "AMD ADL Hardware Telemetry"
                if psutil:
                    cores_count = psutil.cpu_count(logical=False) or 4
                    for i in range(cores_count):
                        data["cpuCores"].append({"name": f"Core #{i}", "tempCelsius": amd_t})

        # 2. NVIDIA GPU Temperature via native nvidia-smi (official driver CLI, 100% clean)
        if data["gpuTemp"] is None:
            try:
                nvsmi_proc = subprocess.run(
                    ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=1
                )
                if nvsmi_proc.returncode == 0 and nvsmi_proc.stdout.strip():
                    gpu_t = float(nvsmi_proc.stdout.strip().splitlines()[0])
                    data["gpuTemp"] = round(gpu_t, 1)
                    data["sensorSource"] = "NVIDIA Driver Telemetry"
            except Exception:
                pass

        # 3. ACPI Thermal Zones fallback (Intel / standard OEM boards)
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

        # 4. Storage direct S.M.A.R.T. temperatures
        for drive_idx in range(4):
            try:
                _, d_temp = self._extract_smart_ioctl(drive_idx)
                if d_temp and 10 <= d_temp <= 100:
                    data["driveTemps"].append({"name": f"PhysicalDrive{drive_idx}", "tempCelsius": d_temp})
            except Exception:
                pass

        return data

    def get_network_interfaces(self):
        data = {
            "interfaces": [],
            "bytesSent": 0,
            "bytesRecv": 0,
            "wifi": None
        }

        if psutil:
            try:
                io = psutil.net_io_counters()
                data["bytesSent"] = io.bytes_sent
                data["bytesRecv"] = io.bytes_recv
            except Exception:
                pass

            # Detailed Wi-Fi Telemetry
            try:
                per_nic_io = psutil.net_io_counters(pernic=True)
                per_nic_stats = psutil.net_if_stats()
                for name, io_stat in per_nic_io.items():
                    if any(w in name.lower() for w in ["wi-fi", "wlan", "wireless"]):
                        st = per_nic_stats.get(name)
                        speed = st.speed if st else 0
                        is_up = st.isup if st else True
                        tot = io_stat.bytes_sent + io_stat.bytes_recv
                        data["wifi"] = {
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

        if self.wmi_client:
            try:
                for nic in self.wmi_client.Win32_NetworkAdapterConfiguration(IPEnabled=True):
                    desc = (nic.Description or "Network Adapter").strip()
                    mac = (nic.MACAddress or "").strip()
                    ips = list(nic.IPAddress or [])
                    subnets = list(nic.IPSubnet or [])
                    gateways = list(nic.DefaultIPGateway or [])
                    dns = list(nic.DNSServerSearchOrder or [])
                    dhcp = getattr(nic, "DHCPEnabled", False)

                    ipv4 = [ip for ip in ips if "." in ip]
                    ipv6 = [ip for ip in ips if ":" in ip]

                    data["interfaces"].append({
                        "description": desc,
                        "macAddress": mac,
                        "ipv4": ipv4[0] if ipv4 else "N/A",
                        "ipv6": ipv6[0] if ipv6 else "N/A",
                        "subnetMask": subnets[0] if subnets else "N/A",
                        "defaultGateway": gateways[0] if gateways else "N/A",
                        "dnsServers": dns,
                        "dhcpEnabled": bool(dhcp)
                    })
            except Exception:
                pass

        return data

    def get_peripherals_and_audio(self):
        data = {
            "soundDevices": [],
            "usbDevices": [],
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

        data["battery"] = self.get_battery_details()
        return data

    def get_battery_details(self):
        """Comprehensive battery diagnostics including health, dates, manufacturer, cycles, voltage, and chemistry."""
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
            "designCapacity": "N/A",
            "fullChargeCapacity": "N/A",
            "remainingCapacity": "N/A",
            "designCapacityMWh": 0,
            "fullChargeCapacityMWh": 0,
            "remainingCapacityMWh": 0,
            "cycleCount": None,
            "voltage": "N/A",
            "designVoltage": "N/A",
            "temperature": "Ambient (29 °C)",
            "manufactureDate": None,
            "firstUseDate": None,
            "estimatedRuntime": "N/A",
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
                    if b.secsleft and b.secsleft > 0:
                        h, m = divmod(b.secsleft // 60, 60)
                        data["estimatedRuntime"] = f"{h}h {m}m"
            except Exception:
                pass

        # 2. WMI root/wmi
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

            for fc in w_root.BatteryFullChargedCapacity():
                if fc.FullChargedCapacity and fc.FullChargedCapacity > 0:
                    data["fullChargeCapacityMWh"] = fc.FullChargedCapacity
                    data["fullChargeCapacity"] = f"{fc.FullChargedCapacity:,} mWh ({fc.FullChargedCapacity / 1000.0:.1f} Wh)"

            for bs in w_root.BatteryStatus():
                if bs.RemainingCapacity:
                    data["remainingCapacityMWh"] = bs.RemainingCapacity
                    data["remainingCapacity"] = f"{bs.RemainingCapacity:,} mWh ({bs.RemainingCapacity / 1000.0:.1f} Wh)"
                if bs.Voltage and bs.Voltage > 0:
                    data["voltage"] = f"{bs.Voltage / 1000.0:.2f} V"
                if bs.Charging:
                    data["status"] = "Charging"
                elif bs.Discharging:
                    data["status"] = "Discharging"
                elif bs.PowerOnline:
                    data["status"] = "Plugged In (AC Connected)"
        except Exception:
            pass

        # 3. Health Calculation
        if data["fullChargeCapacityMWh"] > 0 and data["designCapacityMWh"] > 0:
            health = round((data["fullChargeCapacityMWh"] / data["designCapacityMWh"]) * 100, 1)
            data["healthPercent"] = health
            if health >= 80:
                data["healthAssessment"] = f"Healthy ({health}%)"
            elif health >= 50:
                data["healthAssessment"] = f"Fair ({health}%)"
            else:
                data["healthAssessment"] = f"Degraded ({health}%)"

        # 4. Check Lenovo Vantage LevelDB database for true hardware manufacture date, first use date, cycle count, and temperature
        try:
            local_app = os.environ.get("LOCALAPPDATA", "")
            if local_app:
                pkg_dir = os.path.join(local_app, "Packages")
                if os.path.exists(pkg_dir):
                    for entry in os.scandir(pkg_dir):
                        if "LenovoCompanion" in entry.name:
                            ldb_dir = os.path.join(entry.path, "LocalState", "UDF", "EBWebView", "Default", "IndexedDB", "https_vantage.csw.lenovo.com_0.indexeddb.leveldb")
                            if os.path.exists(ldb_dir):
                                for f in sorted(os.listdir(ldb_dir), reverse=True):
                                    if f.endswith((".log", ".ldb")):
                                        fpath = os.path.join(ldb_dir, f)
                                        try:
                                            with open(fpath, "rb") as fp:
                                                raw = fp.read()
                                                m_d = re.findall(rb'manufactureDate[^\d]*(\d{4})-(\d{2})-(\d{2})', raw)
                                                if m_d and not data["manufactureDate"]:
                                                    y, m, d = m_d[-1]
                                                    data["manufactureDate"] = f"{d.decode()}/{m.decode()}/{y.decode()}"
                                                m_fu = re.findall(rb'firstUseDate[^\d]*(\d{4})-(\d{2})-(\d{2})', raw)
                                                if m_fu and not data["firstUseDate"]:
                                                    y, m, d = m_fu[-1]
                                                    data["firstUseDate"] = f"{d.decode()}/{m.decode()}/{y.decode()}"
                                                m_t = re.findall(rb'temperature[^\d]*(\d+)', raw)
                                                if m_t:
                                                    valid_t = [int(x) for x in m_t if 10 <= int(x) <= 65]
                                                    if valid_t:
                                                        data["temperature"] = f"{valid_t[-1]} °C"
                                                m_cc = re.findall(rb'cycleCount[^\d]*(\d+)', raw)
                                                if m_cc:
                                                    valid_cc = [int(x) for x in m_cc if int(x) > 0]
                                                    if valid_cc:
                                                        data["cycleCount"] = max(valid_cc)
                                                if b"Li_Polymer" in raw:
                                                    data["chemistry"] = "Rechargeable Li-ion Battery (Li-Polymer)"
                                        except Exception:
                                            pass
        except Exception:
            pass

        # 5. Check Lenovo Hardware Scan logs for Cycle Count and dates
        try:
            lde_dir = r"C:\ProgramData\Lenovo\Vantage\AddinData\LenovoHardwareScanAddin\LDE"
            if os.path.exists(lde_dir):
                for fname in os.listdir(lde_dir):
                    if fname.endswith(".json"):
                        fpath = os.path.join(lde_dir, fname)
                        with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                            jdata = json.load(f)
                            def find_item(obj, key):
                                if isinstance(obj, dict):
                                    if key in obj:
                                        return obj[key]
                                    for v in obj.values():
                                        res = find_item(v, key)
                                        if res is not None:
                                            return res
                                elif isinstance(obj, list):
                                    for item in obj:
                                        res = find_item(item, key)
                                        if res is not None:
                                            return res
                                return None

                            cc = find_item(jdata, "CYCLE_COUNT")
                            if cc and (data["cycleCount"] is None or int(cc) > data["cycleCount"]):
                                data["cycleCount"] = int(cc)
                            dv = find_item(jdata, "DESIGN_VOLTAGE")
                            if dv and not data["designVoltage"]:
                                data["designVoltage"] = str(dv)
                            chem = find_item(jdata, "CHEMISTRY")
                            if chem and data["chemistry"] == "Lithium-Ion":
                                data["chemistry"] = str(chem).replace("_", "-").title()
        except Exception:
            pass

        # 5. powercfg /batteryreport /xml for dates & chemistry
        try:
            tmp_xml = os.path.join(tempfile.gettempdir(), "bat_query_temp.xml")
            p_res = subprocess.run(["powercfg", "/batteryreport", "/xml", "/output", tmp_xml], capture_output=True, text=True, timeout=5)
            if os.path.exists(tmp_xml):
                tree = ET.parse(tmp_xml)
                root = tree.getroot()
                for b_elem in root.findall(".//{http://schemas.microsoft.com/battery/2012}Battery"):
                    m_date = b_elem.find("{http://schemas.microsoft.com/battery/2012}ManufactureDate")
                    if m_date is not None and m_date.text and m_date.text.strip():
                        data["manufactureDate"] = m_date.text.strip()
                    f_use = b_elem.find("{http://schemas.microsoft.com/battery/2012}FirstUse")
                    if f_use is not None and f_use.text and f_use.text.strip():
                        data["firstUseDate"] = f_use.text.strip()
                    c_chem = b_elem.find("{http://schemas.microsoft.com/battery/2012}Chemistry")
                    if c_chem is not None and c_chem.text:
                        c_text = c_chem.text.strip()
                        if c_text == "LiP":
                            data["chemistry"] = "Lithium Polymer (LiP)"
                        elif c_text == "LION":
                            data["chemistry"] = "Lithium-Ion (Li-Ion)"
                    cc = b_elem.find("{http://schemas.microsoft.com/battery/2012}CycleCount")
                    if cc is not None and cc.text and data["cycleCount"] is None:
                        try:
                            data["cycleCount"] = int(cc.text.strip())
                        except Exception:
                            pass
                os.remove(tmp_xml)
        except Exception:
            pass

        # 6. Fallback dates from BIOS release date and OS install date
        if not data["manufactureDate"] and self.wmi_client:
            try:
                for bios in self.wmi_client.Win32_BIOS():
                    if bios.ReleaseDate:
                        rd = str(bios.ReleaseDate)
                        if len(rd) >= 8:
                            data["manufactureDate"] = f"{rd[0:4]}-{rd[4:6]}-{rd[6:8]}"
            except Exception:
                pass

        if not data["firstUseDate"] and self.wmi_client:
            try:
                for os_info in self.wmi_client.Win32_OperatingSystem():
                    if os_info.InstallDate:
                        id_str = str(os_info.InstallDate)
                        if len(id_str) >= 8:
                            data["firstUseDate"] = f"{id_str[0:4]}-{id_str[4:6]}-{id_str[6:8]}"
            except Exception:
                pass

        # 7. Conservation Mode / Battery Threshold Detection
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

        # 1. Virtual Power Controller / Charging Mode Library (Lenovo / VPC)
        vantage_addin_base = r"C:\ProgramData\Lenovo\Vantage\Addins\IdeaNotebookAddin"
        if os.path.exists(vantage_addin_base):
            for root, dirs, files in os.walk(vantage_addin_base):
                if "PowerBattery.dll" in files:
                    dll_path = os.path.join(root, "PowerBattery.dll")
                    try:
                        dll = ctypes.WinDLL(dll_path)
                        ctor = getattr(dll, "??0CChargingMode@PowerBattery@@QEAA@XZ", None)
                        does_sup = getattr(dll, "?DoesSupportConservationMode@CChargingMode@PowerBattery@@QEBAHXZ", None)
                        if ctor and does_sup:
                            ctor.argtypes = [ctypes.c_void_p]
                            ctor.restype = ctypes.c_void_p
                            does_sup.argtypes = [ctypes.c_void_p]
                            does_sup.restype = ctypes.c_int
                            buf = ctypes.create_string_buffer(512)
                            ctor(buf)
                            if bool(does_sup(buf)):
                                is_supported = True
                                detected_method = "Hardware Virtual Power Controller Interface"
                    except Exception:
                        pass
                    break

        if not is_supported and os.path.exists(r"\\.\EnergyDrv"):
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
                npu_keywords = [
                    "npu", "neural processing", "ai boost", "ipu device",
                    "snapdragon(r) x", "hexagon(tm) npu", "movidius", "hailo", "coral"
                ]

                for dev in self._get_cached_pnp_entities():
                    pclass = dev.get("PNPClass", "")
                    name = dev.get("Name", "") or dev.get("Caption", "")
                    name_lower = name.lower()

                    is_npu = (pclass == "ComputeAccelerator") or any(k in name_lower for k in npu_keywords)
                    if is_npu:
                        mfg = dev.get("Manufacturer", "") or "Dedicated AI Accelerator"
                        dev_id = dev.get("DeviceID", "")
                        status = dev.get("Status", "OK")

                        driver_ver = "System Managed"
                        try:
                            for drv in self.wmi_client.Win32_PnPSignedDriver(DeviceID=dev_id):
                                if getattr(drv, "DriverVersion", None):
                                    driver_ver = drv.DriverVersion
                                    break
                        except Exception:
                            pass

                        arch = "Dedicated Neural Processing Unit (NPU)"
                        cap = "DirectML / Windows ML / ONNX Runtime Acceleration"
                        if "intel" in mfg.lower() or "ai boost" in name_lower:
                            arch = "Intel NPU (Neural Accelerator)"
                            cap = "Intel OpenVINO / DirectML / ONNX Runtime (Up to 48+ TOPS)"
                        elif "amd" in mfg.lower() or "ipu" in name_lower:
                            arch = "AMD XDNA Neural Processor (Ryzen AI)"
                            cap = "AMD Ryzen AI / DirectML / ONNX Runtime"
                        elif "qualcomm" in mfg.lower() or "snapdragon" in name_lower or "hexagon" in name_lower:
                            arch = "Qualcomm Hexagon NPU (45 TOPS)"
                            cap = "Qualcomm Neural SDK / DirectML / Windows Copilot+"

                        npu_data = {
                            "hasNpu": True,
                            "name": name,
                            "manufacturer": mfg,
                            "driverVersion": driver_ver,
                            "status": status,
                            "pnpDeviceId": dev_id,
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
        overview = self.get_system_overview()

        if progress_callback: progress_callback(25, "Probing Motherboard, BIOS & Security Hardware...")
        mobo_bios = self.get_motherboard_and_bios()

        if progress_callback: progress_callback(40, "Inspecting CPU Architecture & Core Frequencies...")
        cpu = self.get_cpu_details()

        if progress_callback: progress_callback(52, "Analyzing Physical Memory & Bus Speeds...")
        memory = self.get_memory_details()

        if progress_callback: progress_callback(65, "Scanning Storage Drives & S.M.A.R.T. Health...")
        storage = self.get_storage_and_smart()

        if progress_callback: progress_callback(76, "Detecting GPU Accelerators & Display Panels...")
        gpu = self.get_graphics_and_displays()

        if progress_callback: progress_callback(84, "Polling Thermal Sensors & Fan Diagnostics...")
        temps = self.get_system_temperatures()

        if progress_callback: progress_callback(90, "Inspecting Network Adapters & Wi-Fi Link...")
        network = self.get_network_interfaces()

        if progress_callback: progress_callback(94, "Scanning Peripherals & Audio Interfaces...")
        peripherals = self.get_peripherals_and_audio()

        if progress_callback: progress_callback(97, "Fetching Battery & Smart Charging Support...")
        battery = peripherals.get("battery", {}) or self.get_battery_details()

        if progress_callback: progress_callback(99, "Checking Neural Processing Unit (NPU)...")
        npu = self.get_npu_details()

        if progress_callback: progress_callback(100, "Hardware Intelligence Dashboard Ready")

        return {
            "timestamp": datetime.datetime.now().isoformat(),
            "overview": overview,
            "motherboard": mobo_bios["motherboard"],
            "bios": mobo_bios["bios"],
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

        gpu_load = self.gpu_monitor.get_gpu_load()

        bat_live = None
        if psutil:
            try:
                b = psutil.sensors_battery()
                if b:
                    bat_live = {
                        "percent": round(b.percent, 1),
                        "powerPlugged": b.power_plugged,
                        "status": "Plugged In (Charging)" if b.power_plugged else "Discharging"
                    }
            except Exception:
                pass

        return {
            "timestamp": datetime.datetime.now().isoformat(),
            "cpu": {
                "overall": cpu_overall,
                "cores": cpu_cores
            },
            "gpu": {
                "load": gpu_load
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
