# SystemDetails — Hardware Intelligence & System Diagnostics

A lightweight native hardware inspection and real-time system diagnostics desktop utility for **Windows** (10 and 11, with legacy Windows 7 SP1 / 8 / 8.1 support). Built with a **Rust (`tao` + `wry` WebView2)** desktop shell and a **Python** telemetry collector with an **HTML5 / CSS3 / JavaScript** interface.

---

## Key Features

- **Native Rust Desktop Shell (`tao` + `wry`)**
  - Replaced Electron with a native Rust host using Microsoft Edge WebView2 and native file-save dialogs (`rfd`).
  - Uses an `asInvoker` manifest with optional runtime UAC elevation toggle (`Administrator` / `Standard User` badge in the header) so hardware-level IOCTLs can be unlocked when needed.

- **100% Native Telemetry (Zero Ring-0 / Vulnerable Drivers)**
  - Does not install or load third-party kernel drivers (`WinRing0` / `OpenHardwareMonitorLib.dll` are not used).
  - Uses standard Win32 APIs, Storage IOCTLs, DXGI/PDH counters, WMI/CIM, CfgMgr32, NDIS/WLAN, WinRT Bluetooth APIs, and ACPI thermal zones.

- **3-Speed Real-Time Monitoring**
  - Selectable live telemetry intervals in the top bar: **High (0.5s)**, **Med (1.0s)**, and **Low (2.0s)**, plus a **Live On/Off** pause toggle.
  - Real-time gauges and rolling history sparklines for **CPU Utilization**, **Memory Usage**, **GPU 3D Engine Load**, and **Package Temperature**.

- **Dynamic OEM & Chipset Branding**
  - Automatically identifies the system OEM or motherboard manufacturer (Lenovo, Dell, HP, ASUS, Acer, Gigabyte, MSI, ASRock, Samsung, Sony, Toshiba, Dynabook, Fujitsu, Microsoft Surface, Steam Deck, etc.) and falls back to **Intel** or **AMD** vector SVG logos when needed.
  - Displays full-aspect-ratio vector logos cleanly in the application header, Overview banner, and GPU cards.

- **Deep Storage & S.M.A.R.T. Diagnostics**
  - **Accurate SSD vs. HDD Classification**: Combines `MSFT_PhysicalDisk` media type with Win32 `IOCTL_STORAGE_QUERY_PROPERTY` (`StorageDeviceSeekPenaltyProperty`) and rotation rate inspection (ATA Word 217 / `SpindleSpeed`).
  - **SSD Telemetry**: Displays Remaining Health %, Wear Indicator, Total Host Written (**TBW**), Power-On Time, Power Cycles, and Negotiated Link Speed.
  - **HDD Telemetry**: Reports drive health status (**Good / Caution / Bad**) derived from Reallocated Sectors & SMART error counts, Reallocated Sectors count, **Rotation Rate (RPM)**, Power-On Hours, and Power Cycles.
  - **External USB & Bridge Link Speeds**: Inspects USB `NodeConnectionInformationExV2` to distinguish USB 2.0 vs. USB 3.x (`Gen 1 5 Gbps`, `Gen 2 10 Gbps`, `Gen 2x2 20 Gbps`) alongside underlying SATA/NVMe bridge speeds (e.g., `USB 3.2 Gen 1 (5 Gbps) | SATA II (3.0 Gb/s)`) when available.
  - **Per-Drive S.M.A.R.T. Attribute Tables**: Reads 512-byte vendor SMART sectors via `IOCTL_STORAGE_PREDICT_FAIL` / SCSI-ATA pass-through and organizes decoded attributes cleanly into separate tables per physical drive with search filtering.

- **Prioritized Multi-GPU & Display Telemetry**
  - Prioritizes discrete and integrated hardware GPUs (**NVIDIA**, **AMD**, **Intel**) before virtual/secondary display adapters (such as Parsec Virtual Display Adapter or Microsoft Basic Display Driver).
  - Queries per-adapter DXGI `AdapterLuid` 3D engine utilization via `pdh.dll` (`\GPU Engine(*engtype_3D*)\Utilization Percentage`), VRAM, driver versions/dates, and connected monitor resolution & refresh rates.

- **Processor (CPU), NPU & Memory (RAM)**
  - Architecture codename detection, socket, physical/logical core counts, base & boost clocks, L2/L3 cache sizes, hardware virtualization firmware status, per-core live utilization bars, and dedicated NPU detection when present.
  - Memory slot population, generation (`DDR3` / `DDR4` / `DDR5`), capacity, speed, manufacturer, part number, and serial number.

- **Network & Wi-Fi Diagnostics**
  - **Wi-Fi Telemetry**: Active SSID, protocol generation (e.g., `Wi-Fi 6 / 802.11ax`), security/authentication type, active band & channel, current link speed & bandwidth, plus adapter-supported protocols and frequency bands from `netsh wlan show drivers`.
  - **Ethernet & NIC Telemetry**: Physical controller maximum rated speed (from registry `Ndi\params\*SpeedDuplex`), current negotiated link speed (`MSFT_NetAdapter`), IPv4/IPv6, MAC, gateway, DNS servers, and live RX/TX traffic counters.

- **Peripherals, Battery & Bluetooth Specifications**
  - **Bluetooth Radio & Specifications**: Detects active Bluetooth radio controllers via CfgMgr32 PnP properties and WinRT `BluetoothAdapter` / `Radio` APIs, displaying Bluetooth standard version (from LMP version, e.g., `Bluetooth 5.3`), LMP & HCI versions, SIG vendor ID, radio MAC address, driver version, max extended ad payload size, supported hardware capabilities (BR/EDR, LE, LE 2M PHY, LE Coded PHY, Extended Advertising, Secure Connections, Roles), and active Windows profiles/services.
  - **Battery Intelligence**: State of charge, Battery Health (SOH) & wear percentage, design vs. full-charge vs. remaining capacity, voltage, cycle count, manufacture/first-use dates, and Smart Charging / Conservation Mode detection.
  - **Audio & USB**: Enumerates active sound controllers and connected USB devices.

- **Switchable Light & Dark UI + Report Export**
  - Syncs with Windows theme preference on launch with a manual theme toggle persisted in `localStorage`.
  - Exports full diagnostic snapshots as formatted **HTML**, **Plain Text (.txt)**, or **JSON** reports.

---

## Distribution Formats (`output/`)

Running the build script produces three distribution targets inside `output/` using an embedded Python 3.8.10 runtime (no system Python or Node.js installation required for end users):

1. **Unpacked Folder (`output/SystemDetails.exe`)**
   - Standalone runtime directory containing `SystemDetails.exe`, `WebView2Loader.dll`, `src/`, `backend/`, and `python/`.
2. **Windows Installer (`output/SystemDetails_Setup_v1.1.2.exe`)**
   - NSIS installer with Start Menu and Desktop shortcuts, Apps & Features registration, automatic overwrite upgrades for previous versions, and uninstaller.
3. **Portable Single Executable (`output/SystemDetails_Portable_v1.1.2.exe`)**
   - Self-extracting portable launcher that unpacks runtime files to a temporary directory on startup and cleans up on exit.

---

## Development & Building

### Prerequisites
- **Rust toolchain** (`cargo` + `rustc` with Windows GNU or MSVC target)
- **Python 3.8+** (or bundled `output/python/` runtime; dependencies listed in `requirements.txt`: `psutil`, `wmi`, `pywin32`)
- **NSIS (`makensis`)** for building the Windows installer (`installer.nsi`)

### Run in Development Mode
- Launch via batch helper: `run_dev.bat` (or `run_dev_admin.bat` for elevated UAC session), or
- Run directly with Cargo:
  ```powershell
  cargo run --release
  ```

### Build All Packages (`v1.1.2`)
```powershell
powershell -ExecutionPolicy Bypass -File ".\build_app.ps1"
```

---

## Project Structure

```text
├── backend/
│   └── sysinfo_collector.py              # Python hardware & WMI/IOCTL telemetry engine
├── build/                                # App icon and packaging assets
├── certs/                                # Code-signing helper configs (private keys gitignored)
├── output/                               # Build output directory (unpacked, portable, installer)
├── rust/
│   ├── main.rs                           # Rust WebView2 shell (tao + wry + IPC + elevation)
│   ├── portable.rs                       # Portable single-file extractor launcher
│   ├── report.rs                         # HTML, Plain Text, and JSON report generator
│   ├── app.manifest                      # Windows execution level & DPI awareness manifest
│   └── app.rc                            # Windows icon & PE version metadata resource
├── src/
│   ├── index.html                        # Application layout & tabs
│   ├── css/style.css                     # Light/Dark themes and responsive styling
│   ├── js/app.js                         # IPC client, live charts, and DOM rendering
│   ├── assets/                           # UI icons
│   └── logo/                             # OEM and hardware vendor SVG logos
├── Cargo.toml                            # Rust manifest & dependencies
├── build.rs                              # Windows resource compiler script
├── build_app.ps1                         # Unpacked, portable, and NSIS installer build script
├── installer.nsi                         # NSIS Windows installer script
├── requirements.txt                      # Python backend dependencies
├── run_dev.bat                           # Development runner
├── run_dev_admin.bat                     # Elevated development runner
└── sign_binaries.ps1                     # Authenticode binary signing helper
```

---

## Publisher & License

- **Publisher**: Mithun-S-0071
- **License**: Released under the [MIT License](LICENSE).
