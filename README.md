# System Diagnostics & Hardware Intelligence (Rust + Python)

A high-performance hardware inspection and diagnostics desktop application designed to display every system detail on **Windows** (7 SP1, 8, 8.1, 10, and 11). Built with **Rust (`tao` + `wry` WebView2)**, **Python**, **HTML5**, **CSS3**, and **JavaScript**.

---

## Distribution Formats (`output/`)

The build script generates **all three formats** in **`output/`** with **zero Node.js or Electron dependencies** and **zero system Python installation required**:

1. **Unpacked Folder (`output\SystemDetails.exe`)**:
   - Direct unpacked runtime containing `SystemDetails.exe`, `WebView2Loader.dll`, `src\`, `backend\`, and `python\`.
2. **Windows Installer (`output\SystemDetails_Setup_v1.1.0.exe`)**:
   - Full NSIS Windows installer with Start Menu & Desktop shortcuts, Add/Remove Programs entry, and `Uninstall.exe`.
3. **Portable Single EXE (`output\SystemDetails_Portable_v1.1.0.exe`)**:
   - Single standalone executable that extracts runtime components to a temporary directory on launch and cleans up automatically on exit.

- **Admin by Default**: Embeds `asInvoker` manifest with runtime elevation check so administrator accounts elevate cleanly via UAC while standard accounts run normally.

---

## Key Features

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

## Target Environment & Runtime

1. **Desktop Shell**: Native **Rust** executable (`tao` + `wry` WebView2 + `rfd`), replacing Electron completely.
2. **Embedded Python Runtime**: **Python 3.8.10 (AMD64)**
   - Bundled in `output/python/` with `psutil`, `wmi`, and `pywin32`.
3. **WebView2 Runtime**: Microsoft Edge WebView2 Runtime (built into Windows 10/11, redistributable on Windows 7/8/8.1).

---

## Development Mode (Optional)

If you wish to run or modify the source code in development mode:

### Launch Development App
- Double-click `run_dev.bat` (or `run_dev_admin.bat` for elevated mode), or
- Run in PowerShell:
  ```powershell
  cargo run --release
  ```

### Rebuild the Output Folder
To rebuild the unpacked app into `output\` after making source modifications:
```powershell
powershell -ExecutionPolicy Bypass -File ".\build_app.ps1"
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

## Build & Project Structure

```
├── output/
│   ├── SystemDetails.exe                 # Compiled Rust desktop executable (Manifest & Signed)
│   ├── SystemDetails_Portable_v1.1.0.exe # Portable single-file self-extracting executable
│   ├── SystemDetails_Setup_v1.1.0.exe    # NSIS Windows installer
│   ├── WebView2Loader.dll                # WebView2 loader runtime library
│   ├── src/                              # HTML, CSS & JavaScript UI
│   ├── backend/                          # Python hardware inspection engine
│   └── python/                           # Embedded Python 3.8.10 runtime
├── rust/
│   ├── main.rs                           # Rust desktop shell (tao + wry + IPC + process manager)
│   ├── portable.rs                       # Portable single-exe extractor & launcher
│   ├── report.rs                         # HTML / Text / JSON diagnostic report exporter
│   ├── app.manifest                      # Windows execution level & DPI manifest
│   └── app.rc                            # Windows icon & version resource script
├── backend/
│   └── sysinfo_collector.py              # Python hardware inspection engine
├── logo/                                 # OEM and Vendor SVG vector logos
├── src/                                  # HTML, CSS & JavaScript UI
├── Cargo.toml                            # Rust package & dependency manifest
├── build.rs                              # Resource compiler build script
├── build_app.ps1                         # Automated unpacked, portable & installer build script
├── installer.nsi                         # NSIS Windows installer definition
├── run_dev.bat                           # Development runner
└── requirements.txt                      # Python telemetry dependencies (psutil, wmi, pywin32)
```

---

## License

SystemDetails is free and open source software released under the [MIT License](LICENSE).

