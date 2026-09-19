# System Diagnostics & Hardware Intelligence (Windows 7 Portable & Dev)

A high-performance hardware inspection and diagnostics desktop application designed to display every system detail on **Windows 7** (and modern Windows 10/11). Built with **Electron (v22.3.27)**, **Python**, **HTML5**, **CSS3**, and **JavaScript**.

---

## 📦 Standalone Portable Executable (No Installation Required!)

The application is built into a **single standalone portable `.exe` file** that runs on **every PC** (Windows 7, 8, 8.1, 10, and 11) with **zero installation** and **zero dependencies** (no Node.js, npm, or Python required on the target PC):

### Run Portable App
The single portable executable is generated in the **`output/`** folder:
```
output\SystemDetails.exe
```
- **Single File**: Just copy `SystemDetails.exe` anywhere (Desktop, USB drive, network share) and double-click to run.
- **Admin by Default**: Embeds administrator execution level in its manifest (`requireAdministrator`) so Windows UAC prompts cleanly on start.
- **Zero Cleanup Needed**: All runtime components extract automatically and clean up seamlessly on exit.

---

## 🌟 Key Features

- **Administrator by Default**:
  - Automatically requests administrator privileges on launch (`requestedExecutionLevel: requireAdministrator`) to ensure low-level access to disk controller registers, physical drive handles, ACPI thermal zones, and performance counters.
- **Ultra-Responsive 0.5-Second Live Telemetry**:
  - Live hardware stream refreshes every **500 milliseconds (0.5s)**.
  - Real-time circular gauges and rolling sparkline history charts for **CPU Usage**, **GPU 3D Engine Load**, **Memory Allocation**, and **Max Temperature**.
- **Switchable Light & Dark Themes**:
  - Auto-configures on launch based on the user's current Windows theme preference (`matchMedia('(prefers-color-scheme: dark)')`).
  - Interactive top-bar toggle button to switch between sleek dark mode and crisp high-contrast light mode with `localStorage` persistence.
- **Dynamic OEM & Component Logo Matching with Intel/AMD Fallbacks**:
  - Automatically identifies system manufacturer (Lenovo, Dell, HP, Asus, Acer, Gigabyte, MSI, ASRock, Samsung, Sony, Toshiba, Dynabook, Fujitsu, Microsoft Surface, Steam Deck, etc.) and renders high-resolution vector SVG badges.
  - For generic, whitebox, or custom-built desktop systems, automatically falls back to **Intel Inside** or **AMD** vector branding based on the installed CPU processor.
- **Real-Time GPU Utilization Engine**:
  - Direct Win32 Performance Data Helper (`pdh.dll`) integration querying `\GPU Engine(*engtype_3D*)\Utilization Percentage`.
  - Accurately captures real-time 3D graphics workload across dedicated and integrated GPUs with negligible (<5ms) overhead.
- **Deep Storage & S.M.A.R.T. Inspection**:
  - **Storage Media Type**: Uses Win32 `IOCTL_STORAGE_QUERY_PROPERTY` with `StorageDeviceSeekPenaltyProperty` to reliably distinguish SSDs from rotating HDDs on Windows 7 SP1+.
  - **Drive Controller Bus Detection**: Identifies SATA, NVMe, SCSI, USB, and ATAPI interfaces.
  - **Comprehensive S.M.A.R.T. Telemetry**: Uses `IOCTL_STORAGE_PREDICT_FAIL` to read the full 512-byte SMART vendor sector across SATA SSDs/HDDs, decoding all 30 standard attributes (Reallocated Sectors, Wear Leveling, Power-On Hours, Reported Uncorrectable Errors, Pending Sectors, Temperature) with health status badges.
- **System Temperatures & Thermal Monitoring**:
  - Queries ACPI Thermal Zones (`root\wmi MSAcpi_ThermalZoneTemperature`).
  - Integrated `OpenHardwareMonitorLib.dll` for CPU package, individual cores, and GPU thermal probes.
- **BIOS & Motherboard Architecture**:
  - Motherboard vendor, product, version, and serial number.
  - BIOS vendor, version, SMBIOS version, release date, and boot mode (UEFI vs. Legacy BIOS).
- **Processor (CPU) Telemetry**:
  - Core count, logical thread count, base clock, max clock, socket, L2 and L3 cache sizes.
  - Real-time overall utilization gauge, live sparkline history, and individual per-core workload meters.
- **Memory (RAM) Diagnostics**:
  - Total, used, available memory, and page file allocations.
  - Physical memory stick breakdown: slot locator (DIMM), speed (MHz), capacity, manufacturer, part number, and memory type (DDR3, DDR4, DDR5).
- **Graphics & Displays**:
  - Dedicated and integrated GPU adapters, VRAM, driver version, driver date, and attached monitors with resolution & refresh rates.
- **Network & Peripherals**:
  - Network adapters with MAC addresses, IPv4, IPv6, subnet mask, gateway, DNS servers, and live bandwidth counters.
  - Audio devices, connected USB hardware tree, and battery / power supply telemetry.
- **Diagnostic Export**:
  - Export comprehensive hardware diagnostics snapshot to formatted text report or structured JSON.

---

## 🖥️ Target Environment & Compatibility: Windows 7

1. **Electron Version**: Fixed to **Electron 22.3.27**
   - Electron 22 is the final official major release series to support Windows 7 and Windows 8/8.1 (Chromium 108, Node 16).
2. **Embedded Python Runtime**: **Python 3.8.10 (AMD64)**
   - Embedded directly in `resources/python` with `psutil`, `wmi`, and `pywin32`.
3. **Windows 7 System Requirements**:
   - Windows 7 Service Pack 1 (SP1).
   - Microsoft Update **KB3063858** or **KB2533623** (provides `SetDefaultDllDirectories` API required for Chromium).

---

## 🛠️ Development Mode (Optional)

If you wish to run or modify the source code in development mode:

### Launch Development App
- Double-click `run_dev.bat`, or
- Run in PowerShell:
  ```powershell
  $env:Path = "$env:LOCALAPPDATA\Programs\nodejs;$env:Path"
  npm start
  ```

### Rebuild the Portable Version
To re-bundle the portable app after making source modifications:
```powershell
powershell -ExecutionPolicy Bypass -File ".\build_portable.ps1"
```

---

- **Application Publisher**:
  - Published and maintained by **Mithun-S-0071**. Stamped directly into the PE version metadata, executable company name, copyright notices, and in-app status card.
- **Dynamic 3-Speed Telemetry Refresh**:
  - Switchable refresh rates: **High: 0.5s** (real-time default), **Medium: 1.0s**, and **Low: 2.0s**.
  - Interactive top-bar segmented controls with instant (<50ms) reaction time and session persistence.
- **100% Safe Native Telemetry (Zero Vulnerable Drivers)**:
  - Completely free of vulnerable ring-0 drivers (`WinRing0` / `OpenHardwareMonitorLib.dll` removed). Zero Windows Defender alerts.
  - Native Win32 `IOCTL_STORAGE_PREDICT_FAIL` reads direct S.M.A.R.T. SSD/HDD registers and temperatures.
  - Native ACPI Thermal Zones (`root/wmi: MSAcpi_ThermalZoneTemperature`) and official graphics drivers.
- **Administrator by Default**:
  - Embedded Windows PE manifest (`requestedExecutionLevel: requireAdministrator`) prompts for UAC by default.
  - Robust Base64 encoded PowerShell elevation fallback.

---

## 🛠️ Development Mode (Optional)

If you wish to run or modify the source code in development mode:

### Launch Development App
- Double-click `run_dev.bat`, or
- Run in PowerShell:
  ```powershell
  $env:Path = "$env:LOCALAPPDATA\Programs\nodejs;$env:Path"
  npm start
  ```

### Rebuild the Portable Version
To re-bundle the portable app after making source modifications:
```powershell
powershell -ExecutionPolicy Bypass -File ".\build_portable.ps1"
```

---

## 📂 Project Structure

```
├── output/
│   └── SystemDetails.exe         # Single standalone portable executable (Admin manifest & Signed)
├── backend/
│   └── sysinfo_collector.py      # Python hardware inspection engine
├── logo/                         # OEM and Vendor SVG vector logos
├── src/                          # HTML, CSS & JavaScript UI
├── build_portable.ps1            # Automated single-executable portable build script
├── run_dev.bat                   # Development runner
├── main.js                       # Electron main process
├── package.json                  # Build & dependency definitions
└── requirements.txt              # Python telemetry dependencies (psutil, wmi, pywin32)
```

---

## 📄 License

SystemDetails is free and open source software released under the [MIT License](LICENSE).

