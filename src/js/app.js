/**
 * Main Frontend Application Controller
 * Handles UI interactions, data binding, live streaming metrics, and IPC events.
 */

let systemData = null;
let isStreaming = true;
let sparklineCpu = null;
let sparklineRam = null;
let sparklineGpu = null;
let allSmartAttributes = [];

function setVal(id, val, fallback = 'N/A') {
    const el = document.getElementById(id);
    if (el) {
        el.textContent = (val !== null && val !== undefined && val !== '') ? String(val) : fallback;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initTabs();
    initSpeedSelector();
    initSparklines();
    initControls();
    loadSystemInfo();
});

function initTabs() {
    const navItems = document.querySelectorAll('.nav-item');
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            navItems.forEach(n => n.classList.remove('active'));
            document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));

            item.classList.add('active');
            const targetTab = item.getAttribute('data-tab');
            const pane = document.getElementById(`tab-${targetTab}`);
            if (pane) {
                pane.classList.add('active');
            }

            // Redraw charts if switching tabs
            if (targetTab === 'cpu' && sparklineCpu) sparklineCpu.draw();
            if (targetTab === 'memory' && sparklineRam) sparklineRam.draw();
            if (targetTab === 'graphics' && sparklineGpu) sparklineGpu.draw();
        });
    });
}

function initSpeedSelector() {
    const savedSpeed = localStorage.getItem('telemetry-speed') || 'high';
    const speedButtons = document.querySelectorAll('.speed-segment-btn');

    speedButtons.forEach(btn => {
        if (btn.dataset.speed === savedSpeed) {
            speedButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const interval = Number(btn.dataset.interval) || 0.5;
            if (window.api && window.api.setStreamInterval) {
                window.api.setStreamInterval(interval);
            }
        }

        btn.addEventListener('click', () => {
            speedButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const interval = Number(btn.dataset.interval) || 0.5;
            const speed = btn.dataset.speed || 'high';
            localStorage.setItem('telemetry-speed', speed);

            if (window.api && window.api.setStreamInterval) {
                window.api.setStreamInterval(interval);
            }

            if (!isStreaming && window.api && window.api.startStream) {
                window.api.startStream();
                isStreaming = true;
                const btnToggleStream = document.getElementById('btnToggleStream');
                if (btnToggleStream) {
                    btnToggleStream.innerHTML = '<span>⚡ Live: On</span>';
                }
            }
        });
    });
}

function initSparklines() {
    sparklineCpu = new SparklineHistory('sparklineCpu', 30, '#0284c7', 'rgba(2, 132, 199, 0.12)');
    sparklineRam = new SparklineHistory('sparklineRam', 30, '#059669', 'rgba(5, 150, 105, 0.12)');
    sparklineGpu = new SparklineHistory('sparklineGpu', 30, '#9333ea', 'rgba(147, 51, 234, 0.12)');
}

function initControls() {
    // Refresh button
    const btnRefresh = document.getElementById('btnRefresh');
    if (btnRefresh) {
        btnRefresh.addEventListener('click', () => {
            btnRefresh.disabled = true;
            btnRefresh.innerHTML = '<span>⏳ Scanning...</span>';
            loadSystemInfo().finally(() => {
                btnRefresh.disabled = false;
                btnRefresh.innerHTML = '<span>🔄 Refresh</span>';
            });
        });
    }

    // Toggle Stream (0.5s interval)
    const btnToggleStream = document.getElementById('btnToggleStream');
    if (btnToggleStream) {
        btnToggleStream.addEventListener('click', async () => {
            if (isStreaming) {
                await window.api.stopStream();
                isStreaming = false;
                btnToggleStream.innerHTML = '<span>⏸️ Live: Off</span>';
            } else {
                await window.api.startStream();
                isStreaming = true;
                btnToggleStream.innerHTML = '<span>⚡ Live: On</span>';
            }
        });
    }

    // Relaunch as Admin
    const btnRelaunchAdmin = document.getElementById('btnRelaunchAdmin');
    if (btnRelaunchAdmin) {
        btnRelaunchAdmin.addEventListener('click', () => {
            window.api.relaunchAsAdmin();
        });
    }

    // Admin Badge Click
    const adminBadge = document.getElementById('adminBadge');
    if (adminBadge) {
        adminBadge.addEventListener('click', () => {
            if (!systemData?.overview?.isAdmin) {
                window.api.relaunchAsAdmin();
            }
        });
    }

    // Export Report
    const btnExport = document.getElementById('btnExport');
    if (btnExport) {
        btnExport.addEventListener('click', async () => {
            if (!systemData) return;
            const res = await window.api.exportReport('html', systemData);
            if (res.success) {
                alert(`Report successfully saved to:\n${res.filePath}`);
            } else if (!res.canceled) {
                alert('Export failed: ' + (res.error || 'Unknown error'));
            }
        });
    }

    // SMART Search Input
    const smartSearchInput = document.getElementById('smartSearchInput');
    if (smartSearchInput) {
        smartSearchInput.addEventListener('input', (e) => {
            const query = e.target.value.toLowerCase().trim();
            filterSmartTable(query);
        });
    }

    // About Page Links
    const linkGithub = document.getElementById('linkGithub');
    if (linkGithub) {
        linkGithub.addEventListener('click', (e) => {
            e.preventDefault();
            const url = 'https://github.com/Mithun-S-0071/System-Details.git';
            if (window.api && window.api.openExternal) {
                window.api.openExternal(url);
            } else {
                window.open(url, '_blank');
            }
        });
    }

    const linkLicenses = document.getElementById('linkLicenses');
    if (linkLicenses) {
        linkLicenses.addEventListener('click', (e) => {
            e.preventDefault();
            const url = 'https://github.com/Mithun-S-0071/System-Details/blob/main/LICENSE';
            if (window.api && window.api.openExternal) {
                window.api.openExternal(url);
            } else {
                window.open(url, '_blank');
            }
        });
    }

    const linkReportIssue = document.getElementById('linkReportIssue');
    if (linkReportIssue) {
        linkReportIssue.addEventListener('click', (e) => {
            e.preventDefault();
            const url = 'https://github.com/Mithun-S-0071/System-Details/issues/new';
            if (window.api && window.api.openExternal) {
                window.api.openExternal(url);
            } else {
                window.open(url, '_blank');
            }
        });
    }

    // Subscribe to Live Telemetry
    if (window.api && window.api.onLiveMetrics) {
        window.api.onLiveMetrics((metrics) => {
            handleLiveMetrics(metrics);
        });
    }
}

async function loadSystemInfo() {
    const overlay = document.getElementById('hardwareInitOverlay');
    const progressFill = document.getElementById('initProgressFill');
    const statusText = document.getElementById('initStatusText');
    const stepDots = document.querySelectorAll('.init-step-dot');

    function setInitStep(stepIdx, pct, text) {
        if (progressFill) progressFill.style.width = `${pct}%`;
        if (statusText) statusText.textContent = text;
        stepDots.forEach((dot, idx) => {
            if (idx < stepIdx) {
                dot.className = 'init-step-dot complete';
            } else if (idx === stepIdx) {
                dot.className = 'init-step-dot active';
            } else {
                dot.className = 'init-step-dot';
            }
        });
    }

    setInitStep(0, 5, 'Initializing Diagnostic Core & Operating System...');

    // Real-time progress updates from backend collector
    let unsubscribeProgress = null;
    if (window.api && window.api.onInitProgress) {
        unsubscribeProgress = window.api.onInitProgress((p) => {
            if (p && p._progress !== undefined) {
                const stepIdx = Math.min(4, Math.floor((p._progress / 100) * 5));
                setInitStep(stepIdx, p._progress, p._step || 'Fetching System Details...');
            }
        });
    }

    try {
        const result = await window.api.getSystemInfo();

        if (result.success && result.data) {
            systemData = result.data;
            renderSystemData(systemData);
        } else {
            console.error('Failed to get system info:', result.error);
        }
    } catch (e) {
        console.error('Error querying system info:', e);
    } finally {
        setInitStep(4, 100, 'Hardware Intelligence Dashboard Ready');
        if (unsubscribeProgress) unsubscribeProgress();

        setTimeout(() => {
            if (overlay) overlay.classList.add('fade-out');
            // Start real-time background stream only after initial snapshot completes
            if (window.api && window.api.startStream && isStreaming) {
                window.api.startStream();
            }
        }, 600);
    }
}

function renderSystemData(data) {
    const o = data.overview || {};
    const mb = data.motherboard || {};
    const b = data.bios || {};
    const c = data.cpu || {};
    const m = data.memory || {};
    const s = data.storage || {};
    const g = data.graphics || {};
    const t = data.thermals || {};
    const n = data.network || {};
    const p = data.peripherals || {};

    // 1. Header & Dynamic OEM/Chipset Logo (with Intel/AMD fallback for generic systems)
    const systemLogoInfo = LogoMapper.getSystemLogo(o.manufacturer, o.model, c.name, c.manufacturer, mb.manufacturer);
    const systemBrandLogo = document.getElementById('systemBrandLogo');
    if (systemBrandLogo && systemLogoInfo) {
        systemBrandLogo.src = systemLogoInfo.path;
        systemBrandLogo.alt = systemLogoInfo.name;
    }
    document.getElementById('headerBrandTitle').textContent = `${o.manufacturer || 'System'} ${o.model || ''}`.trim() || 'System Diagnostics';
    document.getElementById('headerSystemSubtitle').textContent = `${o.osName || 'Windows'} (${o.osArchitecture || 'x64'}) | ${c.name || 'Processor'}`;

    // Admin Status
    const adminBadge = document.getElementById('adminBadge');
    const adminNoticeBanner = document.getElementById('adminNoticeBanner');
    if (o.isAdmin) {
        adminBadge.innerHTML = '<span>🛡️ Administrator</span>';
        adminBadge.style.color = 'var(--accent-emerald)';
        adminBadge.style.borderColor = 'rgba(16, 185, 129, 0.4)';
        adminNoticeBanner.style.display = 'none';
    } else {
        adminBadge.innerHTML = '<span>🛡️ Standard User</span>';
        adminNoticeBanner.style.display = 'flex';
    }

    // 2. Overview Tab
    document.getElementById('overviewUptimeBadge').textContent = `Uptime: ${o.uptime || '--'}`;
    document.getElementById('badgeOsArch').textContent = o.osArchitecture || '64-bit';
    document.getElementById('valOsName').textContent = o.osName || '--';
    document.getElementById('valOsVersion').textContent = `${o.osVersion || ''} (Build ${o.osBuild || ''})`;
    const elOverviewCpu = document.getElementById('valOverviewCpu');
    if (elOverviewCpu) elOverviewCpu.textContent = c.name || '--';
    const elOverviewCpuCodeName = document.getElementById('valOverviewCpuCodeName');
    if (elOverviewCpuCodeName) elOverviewCpuCodeName.textContent = c.codeName || 'Standard';
    document.getElementById('valComputerName').textContent = o.computerName || '--';
    document.getElementById('valRegisteredUser').textContent = o.registeredUser || '--';
    document.getElementById('valInstallDate').textContent = o.installDate || '--';
    document.getElementById('valBootTime').textContent = o.lastBootUpTime || '--';

    document.getElementById('badgeBootMode').textContent = b.bootMode || 'UEFI';
    document.getElementById('valSystemManufacturer').textContent = o.manufacturer || '--';
    document.getElementById('valSystemModel').textContent = o.model || '--';
    document.getElementById('valMoboProduct').textContent = `${mb.manufacturer || ''} ${mb.product || ''}`.trim() || '--';
    document.getElementById('valMoboSerial').textContent = mb.serialNumber || 'N/A';
    const elMoboChipset = document.getElementById('valMoboChipset');
    if (elMoboChipset) elMoboChipset.textContent = mb.chipset || 'Integrated SoC';
    document.getElementById('valBiosVendor').textContent = b.vendor || '--';
    document.getElementById('valBiosVersion').textContent = b.version || '--';
    document.getElementById('valSmbiosVersion').textContent = b.smbiosVersion || '--';
    document.getElementById('valBiosDate').textContent = b.releaseDate || '--';

    // Overview Motherboard & BIOS Card OEM Branding Showcase
    const moboLogo = document.getElementById('overviewMoboLogo');
    if (moboLogo && systemLogoInfo) {
        moboLogo.src = systemLogoInfo.path;
        moboLogo.alt = systemLogoInfo.name || 'System Logo';
    }
    const moboBrandTitle = document.getElementById('overviewMoboBrandTitle');
    if (moboBrandTitle) {
        const vendor = o.manufacturer || mb.manufacturer || 'System Hardware';
        const model = o.model ? ` • ${o.model}` : '';
        moboBrandTitle.textContent = `${vendor}${model}`;
    }
    const moboBrandSub = document.getElementById('overviewMoboBrandSub');
    if (moboBrandSub && systemLogoInfo) {
        moboBrandSub.textContent = `${systemLogoInfo.name || 'AUTHENTIC OEM'} HARDWARE PLATFORM`;
    }

    // Secure Boot & TPM in Motherboard & BIOS
    const elSecureBoot = document.getElementById('valSecureBoot');
    if (elSecureBoot) {
        const isSb = b.secureBootEnabled || b.secureBoot === 'Enabled';
        elSecureBoot.innerHTML = `<span class="card-badge" style="background: ${isSb ? 'rgba(16, 185, 129, 0.2)' : 'rgba(239, 68, 68, 0.15)'}; color: ${isSb ? '#34d399' : '#f87171'};">${b.secureBoot || 'Disabled'}</span>`;
    }
    const elTpm = document.getElementById('valTpmStatus');
    if (elTpm) {
        const tpm = b.tpm || {};
        if (tpm.present) {
            elTpm.innerHTML = `<span style="color: var(--accent-cyan); font-weight: 600;">${tpm.version || 'TPM 2.0'}</span> <span style="color: var(--text-muted); font-size: 0.82rem;">(${tpm.status || 'Active'})</span>`;
        } else {
            elTpm.innerHTML = `<span style="color: var(--text-muted);">Not Detected / Disabled</span>`;
        }
    }

    // Gauges (CPU, GPU, RAM, Storage)
    GaugeRenderer.updateGauge('gaugeCpu', c.overallUtilization || 0, 100, '%');
    const primaryGpuLoad = (g.gpus && g.gpus[0] && g.gpus[0].load !== undefined) ? g.gpus[0].load : 0;
    GaugeRenderer.updateGauge('gaugeGpu', primaryGpuLoad, 100, '%');
    GaugeRenderer.updateGauge('gaugeMemory', m.percentUsed || 0, 100, '%');

    // Primary Volume Usage for Gauge
    const primaryVol = (s.volumes || []).find(v => v.driveLetter === 'C:') || (s.volumes || [])[0];
    const diskPct = primaryVol ? primaryVol.percentUsed : 0;
    GaugeRenderer.updateGauge('gaugeStorage', diskPct, 100, '%');

    // Quick Telemetry Chips under Gauges
    const chipCpu = document.getElementById('chipCpuTemp');
    if (chipCpu) {
        chipCpu.textContent = t.cpuPackageTemp !== null ? `${t.cpuPackageTemp} °C` : '-- °C';
    }
    const chipGpu = document.getElementById('chipGpuTemp');
    if (chipGpu) {
        chipGpu.textContent = t.gpuTemp !== null ? `${t.gpuTemp} °C` : '-- °C';
    }
    const chipRam = document.getElementById('chipRamUsed');
    if (chipRam) {
        chipRam.textContent = m.usedFormatted || '--';
    }
    const chipDisk = document.getElementById('chipDiskTemp');
    if (chipDisk) {
        chipDisk.textContent = (t.driveTemps && t.driveTemps.length > 0) ? `${t.driveTemps[0].tempCelsius} °C` : (primaryVol ? `${primaryVol.freeFormatted} free` : '--');
    }

    // 3. CPU Tab
    document.getElementById('valCpuName').textContent = c.name || '--';
    document.getElementById('badgeCpuCores').textContent = `${c.physicalCores || 0} Cores / ${c.logicalThreads || 0} Threads`;
    const badgeCpuCodeName = document.getElementById('badgeCpuCodeName');
    if (badgeCpuCodeName) {
        badgeCpuCodeName.textContent = c.codeName ? `Code Name: ${c.codeName}` : 'Code Name: Standard';
    }
    const valCpuCodeName = document.getElementById('valCpuCodeName');
    if (valCpuCodeName) {
        valCpuCodeName.textContent = c.codeName || 'Standard';
    }
    const badgeCpuTemp = document.getElementById('badgeCpuTemp');
    if (badgeCpuTemp) {
        badgeCpuTemp.textContent = t.cpuPackageTemp !== null ? `Package Temp: ${t.cpuPackageTemp} °C` : 'Temp: ACPI Standby';
    }
    document.getElementById('valCpuBaseClock').textContent = `${c.baseClockMHz || 0} MHz`;
    document.getElementById('valCpuMaxClock').textContent = `${c.maxClockMHz || 0} MHz`;
    document.getElementById('valCpuSocket').textContent = c.socket || 'Integrated / BGA';
    document.getElementById('valCpuL2').textContent = `${c.l2CacheKB || 0} KB`;
    document.getElementById('valCpuL3').textContent = `${c.l3CacheKB || 0} KB`;
    const elCpuVirt = document.getElementById('valCpuVirt');
    if (elCpuVirt) {
        elCpuVirt.innerHTML = c.virtualizationFirmwareEnabled
            ? '<span style="color: var(--accent-emerald); font-weight: 600;">✓ Enabled in Firmware</span>'
            : '<span style="color: var(--text-muted);">Disabled in Firmware</span>';
    }

    const cpuLogoInfo = LogoMapper.getCpuLogo(c.name, c.manufacturer);
    const cpuBrandLogo = document.getElementById('cpuBrandLogo');
    if (cpuBrandLogo && cpuLogoInfo) {
        cpuBrandLogo.src = cpuLogoInfo.path;
    }

    try {
        renderCoresGrid(c.coreUtilization || []);
    } catch (err) {
        console.error('Error rendering CPU cores grid:', err);
    }

    try {
        renderNpuDetails(data.npu);
    } catch (err) {
        console.error('Error rendering NPU details:', err);
    }

    // 4. Memory Tab
    try {
        const elRamBadge = document.getElementById('badgeRamTotal');
        if (elRamBadge) elRamBadge.textContent = `${m.totalFormatted || '--'} Total`;
        setVal('valRamTotal', m.totalFormatted);
        setVal('valRamUsed', m.usedFormatted);
        setVal('valRamAvailable', m.availableFormatted);
        setVal('valRamPercent', `${m.percentUsed || 0}%`);
        setVal('valPageTotal', m.pageFileTotal);
        setVal('valPageUsed', m.pageFileUsed);
        renderMemoryModules(m.modules || []);
    } catch (err) {
        console.error('Error rendering Memory tab:', err);
    }

    // 5. Storage Tab
    try {
        renderStorageDisks(s.disks || []);
        renderVolumes(s.volumes || []);
        setupSmartTable(s.disks || []);
    } catch (err) {
        console.error('Error rendering Storage tab:', err);
    }

    // 6. Graphics Tab
    try {
        renderGraphics(g.gpus || [], g.displays || []);
    } catch (err) {
        console.error('Error rendering Graphics tab:', err);
    }

    // 7. Thermals Tab
    try {
        renderThermals(t);
    } catch (err) {
        console.error('Error rendering Thermals tab:', err);
    }

    // 8. Network Tab
    try {
        renderNetwork(n.interfaces || [], n.wifi);
    } catch (err) {
        console.error('Error rendering Network tab:', err);
    }

    // 9. Peripherals & Power
    try {
        renderPeripherals(p);
    } catch (err) {
        console.error('Error rendering Peripherals tab:', err);
    }
}

function renderNpuDetails(npu) {
    const npuCard = document.getElementById('npuCard');
    if (!npuCard) return;

    if (!npu || !npu.hasNpu) {
        // Not supported / no NPU on this PC: completely do not show that table
        npuCard.style.display = 'none';
        return;
    }

    // Supported NPU PC: display the table and populate details
    npuCard.style.display = 'block';
    setVal('valNpuName', npu.name || 'Neural Processing Unit');
    setVal('valNpuManufacturer', npu.manufacturer || 'Dedicated AI Accelerator');
    setVal('valNpuArch', npu.architecture || 'Dedicated Neural Engine');
    setVal('valNpuDriver', npu.driverVersion || 'System Managed');
    setVal('valNpuStatus', npu.status || 'OK (Active)');
    setVal('valNpuFramework', npu.computeCapability || 'DirectML / ONNX Runtime');
    setVal('valNpuPnpId', npu.pnpDeviceId || 'Hardware Accelerated AI Core');

    const badgeStatus = document.getElementById('badgeNpuStatus');
    if (badgeStatus) badgeStatus.textContent = npu.status || 'NPU Active';

    const load = npu.utilization || 0;
    const elLoad = document.getElementById('valNpuLoad');
    const elBar = document.getElementById('npuLoadBar');
    if (elLoad) elLoad.textContent = `${Math.round(load)}%`;
    if (elBar) elBar.style.width = `${Math.min(100, Math.max(0, load))}%`;
}

function renderCoresGrid(coreLoads) {
    const container = document.getElementById('coresGrid');
    if (!container) return;
    container.innerHTML = '';

    coreLoads.forEach((load, idx) => {
        const pct = Math.round(load);
        const col = pct > 80 ? 'var(--accent-rose)' : (pct > 60 ? 'var(--accent-amber)' : 'var(--accent-cyan)');
        const div = document.createElement('div');
        div.className = 'core-box';
        div.innerHTML = `
            <div class="core-box-header">
                <span>Core #${idx + 1}</span>
                <span style="color: ${col}; font-weight: 700;">${pct}%</span>
            </div>
            <div class="progress-bar-bg">
                <div class="progress-bar-fill" style="width: ${pct}%; background: ${col};"></div>
            </div>
        `;
        container.appendChild(div);
    });
}

function renderMemoryModules(modules) {
    const container = document.getElementById('memoryModulesList');
    const badge = document.getElementById('badgeModuleCount');
    if (!container) return;
    container.innerHTML = '';

    const totalSlots = systemData?.memory?.totalSlots || modules.length;
    if (badge) badge.textContent = `${modules.length} of ${totalSlots} Slots`;

    if (modules.length === 0) {
        container.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">No memory module details returned by BIOS.</div>';
        return;
    }

    modules.forEach((mod, idx) => {
        const div = document.createElement('div');
        div.className = 'card';
        div.innerHTML = `
            <div class="card-header">
                <span class="card-title">Slot: ${mod.deviceLocator || 'DIMM ' + idx}</span>
                <span class="card-badge">${mod.memoryType} @ ${mod.speedMHz} MHz</span>
            </div>
            <div class="spec-list">
                <div class="spec-row">
                    <span class="spec-label">Capacity</span>
                    <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${mod.capacityFormatted}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Manufacturer</span>
                    <span class="spec-val">${mod.manufacturer}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Part Number</span>
                    <span class="spec-val">${mod.partNumber || 'N/A'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Bank Label</span>
                    <span class="spec-val">${mod.bankLabel || 'Channel'}</span>
                </div>
            </div>
        `;
        container.appendChild(div);
    });
}

function renderStorageDisks(disks) {
    const container = document.getElementById('physicalDisksList');
    if (!container) return;
    container.innerHTML = '';

    disks.forEach((disk) => {
        const isSsd = disk.mediaType === 'SSD';
        const mediaClass = isSsd ? 'media-ssd' : 'media-hdd';
        const div = document.createElement('div');
        div.className = 'card disk-card';

        let telemetryHtml = '';
        let healthColor = 'var(--accent-emerald)';

        if (isSsd) {
            const hasHealthPct = disk.ssdHealthPercent !== null && disk.ssdHealthPercent !== undefined;
            const healthPct = hasHealthPct ? disk.ssdHealthPercent : 0;
            const wearPct = (disk.ssdWearPercent !== null && disk.ssdWearPercent !== undefined) ? disk.ssdWearPercent : (hasHealthPct ? Math.max(0, 100 - healthPct) : null);

            let healthGradient = 'linear-gradient(90deg, #059669, #10b981)';
            if (!hasHealthPct) {
                healthColor = 'var(--text-muted)';
            } else if (healthPct < 60) {
                healthColor = 'var(--accent-rose)';
                healthGradient = 'linear-gradient(90deg, #e11d48, #f43f5e)';
            } else if (healthPct < 85) {
                healthColor = 'var(--accent-amber)';
                healthGradient = 'linear-gradient(90deg, #d97706, #f59e0b)';
            }

            telemetryHtml = `
                <!-- SSD Health, TBW, Power-On Time, Power Cycles & Link Speed -->
                <div class="ssd-health-banner">
                    <div class="ssd-health-header">
                        <div class="ssd-health-title-group">
                            <span class="ssd-health-icon">🛡️</span>
                            <div class="ssd-health-label-col">
                                <span class="ssd-health-main-label">REMAINING HEALTH</span>
                                <span class="ssd-wear-tag">Wear Indicator: <strong>${wearPct !== null ? wearPct + '% wear' : 'N/A'}</strong></span>
                            </div>
                        </div>
                        <div class="ssd-health-score" style="color: ${healthColor};">
                            ${hasHealthPct ? healthPct + '%' : 'N/A'}
                        </div>
                    </div>
                    <div class="ssd-health-bar-track">
                        <div class="ssd-health-bar-fill" style="width: ${hasHealthPct ? healthPct : 0}%; background: ${healthGradient};"></div>
                    </div>
                    <div class="ssd-stats-row">
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">TOTAL WRITTEN (TBW)</span>
                            <span class="ssd-stat-val tbw-val">${disk.tbwFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">POWER-ON TIME</span>
                            <span class="ssd-stat-val">${disk.powerOnTimeFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">POWER CYCLES</span>
                            <span class="ssd-stat-val">${disk.powerCyclesFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">LINKED SPEED</span>
                            <span class="ssd-stat-val">${disk.linkedSpeed || 'N/A'}</span>
                        </div>
                    </div>
                </div>
            `;
        } else {
            const hddStatus = disk.health || 'Unknown';
            const hLow = hddStatus.toLowerCase();
            if (hLow === 'bad') {
                healthColor = 'var(--accent-rose, #ef4444)';
            } else if (hLow === 'caution') {
                healthColor = 'var(--accent-amber, #f59e0b)';
            } else if (hLow === 'good') {
                healthColor = 'var(--accent-emerald, #10b981)';
            } else {
                healthColor = 'var(--text-muted)';
            }

            const hasReal = disk.reallocatedSectors !== undefined && disk.reallocatedSectors !== null;
            const reallocatedColor = !hasReal
                ? 'var(--text-muted)'
                : (disk.reallocatedSectors > 0 ? (hLow === 'bad' ? 'var(--accent-rose, #ef4444)' : 'var(--accent-amber, #f59e0b)') : 'var(--accent-emerald, #10b981)');

            telemetryHtml = `
                <!-- HDD Telemetry: Good / Caution / Bad Health & Reallocated Sectors (No TBW / % Health) -->
                <div class="ssd-health-banner">
                    <div class="ssd-health-header">
                        <div class="ssd-health-title-group">
                            <span class="ssd-health-icon">💽</span>
                            <div class="ssd-health-label-col">
                                <span class="ssd-health-main-label">HDD HEALTH STATUS</span>
                                <span class="ssd-wear-tag">Based on SMART Reallocated Sectors</span>
                            </div>
                        </div>
                        <div class="ssd-health-score" style="color: ${healthColor}; font-size: 1.25rem;">
                            ${hddStatus}
                        </div>
                    </div>
                    <div class="ssd-stats-row">
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">REALLOCATED SECTORS</span>
                            <span class="ssd-stat-val" style="color: ${reallocatedColor}; font-weight: 700;">${disk.reallocatedSectorsFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">POWER-ON HOURS</span>
                            <span class="ssd-stat-val">${disk.powerOnTimeFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">POWER CYCLES</span>
                            <span class="ssd-stat-val">${disk.powerCyclesFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">ROTATION RATE</span>
                            <span class="ssd-stat-val">${disk.rotationRateFormatted || 'N/A'}</span>
                        </div>
                        <div class="ssd-stat-pill">
                            <span class="ssd-stat-label">LINKED SPEED</span>
                            <span class="ssd-stat-val">${disk.linkedSpeed || 'N/A'}</span>
                        </div>
                    </div>
                </div>
            `;
        }

        const rpmSpecRow = !isSsd
            ? `<div class="spec-row"><span class="spec-label">Rotation Rate</span><span class="spec-val">${disk.rotationRateFormatted || 'N/A'}</span></div>`
            : '';

        div.innerHTML = `
            <div class="card-header">
                <span class="card-title">Drive ${disk.index}: ${disk.model}</span>
                <span class="media-badge ${mediaClass}">${disk.mediaType || 'Storage'} • ${disk.busType || 'Internal'}</span>
            </div>
            ${telemetryHtml}
            <div class="spec-list">
                <div class="spec-row">
                    <span class="spec-label">Bus Interface</span>
                    <span class="spec-val">${disk.busType}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Link Speed</span>
                    <span class="spec-val">${disk.linkedSpeed || 'N/A'}</span>
                </div>
                ${rpmSpecRow}
                <div class="spec-row">
                    <span class="spec-label">Capacity</span>
                    <span class="spec-val" style="color: var(--text-primary); font-weight: 700;">${disk.sizeFormatted}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Serial Number</span>
                    <span class="spec-val">${disk.serialNumber || 'N/A'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Health Assessment</span>
                    <span class="spec-val" style="color: ${healthColor}; font-weight: 600;">${disk.health || 'Unknown'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Drive Temperature</span>
                    <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${disk.temperature !== null && disk.temperature !== undefined ? disk.temperature + ' °C' : 'N/A'}</span>
                </div>
            </div>
        `;
        container.appendChild(div);
    });
}

function renderVolumes(volumes) {
    const container = document.getElementById('volumesList');
    if (!container) return;
    container.innerHTML = '';

    volumes.forEach(vol => {
        const div = document.createElement('div');
        div.className = 'card';
        div.innerHTML = `
            <div class="card-header">
                <span class="card-title">${vol.driveLetter} (${vol.volumeName || 'Volume'})</span>
                <span class="card-badge">${vol.fileSystem} | ${vol.mediaType}</span>
            </div>
            <div class="spec-list">
                <div class="spec-row">
                    <span class="spec-label">Space Used</span>
                    <span class="spec-val">${vol.usedFormatted} / ${vol.totalFormatted} (${vol.percentUsed}%)</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Free Space</span>
                    <span class="spec-val">${vol.freeFormatted}</span>
                </div>
            </div>
            <div class="progress-bar-bg" style="margin-top: 10px; height: 8px;">
                <div class="progress-bar-fill" style="width: ${vol.percentUsed}%;"></div>
            </div>
        `;
        container.appendChild(div);
    });
}

let smartDisksList = [];
let selectedSmartDriveIndex = null; // null = 'all', or numeric disk.index

function setupSmartTable(disks) {
    smartDisksList = disks || [];
    allSmartAttributes = [];

    smartDisksList.forEach(d => {
        if (d.smartAttributes && d.smartAttributes.length > 0) {
            d.smartAttributes.forEach(attr => {
                allSmartAttributes.push({
                    driveIndex: d.index,
                    driveModel: d.model,
                    ...attr
                });
            });
        }
    });

    // Default to the first drive so each drive's SMART table is cleanly separated
    if (smartDisksList.length > 0) {
        const stillExists = smartDisksList.some(d => d.index === selectedSmartDriveIndex);
        if (!stillExists && selectedSmartDriveIndex !== 'all') {
            selectedSmartDriveIndex = smartDisksList[0].index;
        }
    } else {
        selectedSmartDriveIndex = null;
    }

    renderSmartDriveTabs();

    const searchInput = document.getElementById('smartSearchInput');
    const query = searchInput ? searchInput.value.toLowerCase().trim() : '';
    renderSmartTablesForSelection(query);
}

function renderSmartDriveTabs() {
    const tabsEl = document.getElementById('smartDriveTabs');
    if (!tabsEl) return;
    tabsEl.innerHTML = '';

    if (smartDisksList.length === 0) return;

    smartDisksList.forEach(d => {
        const count = (d.smartAttributes || []).length;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'smart-drive-tab' + (selectedSmartDriveIndex === d.index ? ' active' : '');
        btn.textContent = `Drive ${d.index}: ${d.model} (${d.mediaType} • ${count})`;
        btn.addEventListener('click', () => {
            selectedSmartDriveIndex = d.index;
            renderSmartDriveTabs();
            const q = (document.getElementById('smartSearchInput')?.value || '').toLowerCase().trim();
            renderSmartTablesForSelection(q);
        });
        tabsEl.appendChild(btn);
    });

    if (smartDisksList.length > 1) {
        const allBtn = document.createElement('button');
        allBtn.type = 'button';
        allBtn.className = 'smart-drive-tab' + (selectedSmartDriveIndex === 'all' ? ' active' : '');
        allBtn.textContent = `All Drives (${allSmartAttributes.length})`;
        allBtn.addEventListener('click', () => {
            selectedSmartDriveIndex = 'all';
            renderSmartDriveTabs();
            const q = (document.getElementById('smartSearchInput')?.value || '').toLowerCase().trim();
            renderSmartTablesForSelection(q);
        });
        tabsEl.appendChild(allBtn);
    }
}

function buildSmartTableHtml(attributes, emptyMsg) {
    let rowsHtml = '';
    if (!attributes || attributes.length === 0) {
        rowsHtml = `
            <tr>
                <td colspan="8" style="text-align: center; color: var(--text-muted); padding: 20px;">
                    ${emptyMsg || 'No SMART registers returned for this drive.'}
                </td>
            </tr>
        `;
    } else {
        rowsHtml = attributes.map(attr => {
            const statusClass = attr.status === 'OK' ? 'status-ok' : (attr.status === 'Warning' ? 'status-warn' : 'status-crit');
            return `
                <tr>
                    <td>${attr.id}</td>
                    <td><code>${attr.idHex}</code></td>
                    <td><strong>${attr.name}</strong></td>
                    <td>${attr.current}</td>
                    <td>${attr.worst}</td>
                    <td>${attr.threshold}</td>
                    <td><code>${attr.raw}</code></td>
                    <td><span class="status-tag ${statusClass}">${attr.status}</span></td>
                </tr>
            `;
        }).join('');
    }

    return `
        <div class="smart-table-container">
            <table class="smart-table">
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Hex</th>
                        <th>Attribute Name</th>
                        <th>Current</th>
                        <th>Worst</th>
                        <th>Threshold</th>
                        <th>Raw Value</th>
                        <th>Status</th>
                    </tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
            </table>
        </div>
    `;
}

function renderSmartTablesForSelection(query) {
    const noticeEl = document.getElementById('smartTableNotice');
    const container = document.getElementById('smartTablesContainer');
    if (!container) return;
    container.innerHTML = '';

    const targetDisks = selectedSmartDriveIndex === 'all'
        ? smartDisksList
        : smartDisksList.filter(d => d.index === selectedSmartDriveIndex);

    if (targetDisks.length === 0) {
        if (noticeEl) noticeEl.innerHTML = '<span style="color: var(--accent-amber);">⚠️ No physical drives detected.</span>';
        container.innerHTML = buildSmartTableHtml([], 'No SMART data loaded yet');
        return;
    }

    const totalDecoded = targetDisks.reduce((sum, d) => sum + (d.smartAttributes || []).length, 0);
    if (noticeEl) {
        if (totalDecoded === 0) {
            noticeEl.innerHTML = `<span style="color: var(--accent-amber);">⚠️ ${targetDisks[0].smartNotice || 'No SMART attributes decoded. Run as Administrator to query low-level sector tables.'}</span>`;
        } else if (targetDisks.length === 1) {
            const d = targetDisks[0];
            noticeEl.innerHTML = `<span style="color: var(--accent-emerald); font-weight: 600;">✓ Decoded ${(d.smartAttributes || []).length} SMART registers for Drive ${d.index}: ${d.model}</span>`;
        } else {
            noticeEl.innerHTML = `<span style="color: var(--accent-emerald); font-weight: 600;">✓ Decoded ${totalDecoded} SMART registers across ${targetDisks.length} drives (grouped per drive).</span>`;
        }
    }

    targetDisks.forEach(d => {
        const rawAttrs = d.smartAttributes || [];
        const filtered = query
            ? rawAttrs.filter(a =>
                a.name.toLowerCase().includes(query) ||
                String(a.id).includes(query) ||
                a.idHex.toLowerCase().includes(query) ||
                (d.model && d.model.toLowerCase().includes(query))
            )
            : rawAttrs;

        const section = document.createElement('div');
        section.className = 'smart-drive-section';

        const headerHtml = targetDisks.length > 1
            ? `<div class="smart-drive-section-header">
                    <span>Drive ${d.index}: ${d.model} (${d.mediaType} • ${d.busType})</span>
                    <span class="card-badge">${filtered.length} attributes</span>
               </div>`
            : '';

        const emptyMsg = rawAttrs.length === 0
            ? (d.smartNotice || 'No SMART registers returned for this drive.')
            : 'No SMART attributes match your search filter.';

        section.innerHTML = headerHtml + buildSmartTableHtml(filtered, emptyMsg);
        container.appendChild(section);
    });
}

function filterSmartTable(query) {
    renderSmartTablesForSelection(query);
}

function renderGraphics(gpus, displays) {
    const gpuContainer = document.getElementById('gpuCardsList');
    const badgeGpuTemp = document.getElementById('badgeGpuTemp');
    const gTemp = systemData?.thermals?.gpuTemp;
    if (badgeGpuTemp) {
        badgeGpuTemp.textContent = (gTemp !== null && gTemp !== undefined) ? `Core Temp: ${gTemp} °C` : 'Temp: Standby';
    }

    if (gpuContainer) {
        gpuContainer.innerHTML = '';
        gpus.forEach((gpu, idx) => {
            const gpuLogo = LogoMapper.getGpuLogo(gpu.name, gpu.vendor);
            const isPrimaryHw = gpu.isPrimaryHardware !== false && !gpu.isVirtual;
            const gpuIdx = (gpu.gpuIndex !== undefined && gpu.gpuIndex !== null) ? gpu.gpuIndex : idx;
            const roleBadge = !isPrimaryHw
                ? '<span class="card-badge" style="margin-left: 6px; opacity: 0.85;">Secondary / Virtual</span>'
                : '';
            const cardTemp = (gpu.temperature !== null && gpu.temperature !== undefined)
                ? gpu.temperature
                : (isPrimaryHw && idx === 0 && gTemp !== null && gTemp !== undefined ? gTemp : null);
            const div = document.createElement('div');
            div.className = 'card';
            div.innerHTML = `
                <div class="card-header">
                    <span class="card-title">
                        ${gpuLogo ? `<img src="${gpuLogo.path}" style="height: 20px; vertical-align: middle; margin-right: 6px;">` : ''}
                        GPU ${gpuIdx}: ${gpu.name}${roleBadge}
                    </span>
                    <span class="card-badge">${gpu.resolution}</span>
                </div>
                <div class="spec-list">
                    <div class="spec-row">
                        <span class="spec-label">Current 3D Engine Load</span>
                        <span class="spec-val" id="gpuLoadVal-${gpuIdx}" style="color: var(--accent-purple); font-weight: 700;">${gpu.load !== undefined ? gpu.load + '%' : '0.0%'}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">GPU Temperature</span>
                        <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${cardTemp !== null ? `${cardTemp} °C` : (isPrimaryHw ? 'Standby' : 'N/A')}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Video Memory (VRAM)</span>
                        <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${gpu.vramFormatted}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Driver Version</span>
                        <span class="spec-val">${gpu.driverVersion || 'N/A'}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Driver Date</span>
                        <span class="spec-val">${gpu.driverDate || 'N/A'}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Refresh Rate</span>
                        <span class="spec-val">${gpu.refreshRate}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Device Status</span>
                        <span class="spec-val" style="color: var(--accent-emerald);">${gpu.status}</span>
                    </div>
                </div>
            `;
            gpuContainer.appendChild(div);
        });
    }

    const dispContainer = document.getElementById('displaysList');
    if (dispContainer) {
        dispContainer.innerHTML = '';
        displays.forEach(d => {
            const div = document.createElement('div');
            div.className = 'card';
            const isInternal = d.isInternal === true;
            const typeBadge = d.displayType || (isInternal ? 'Internal Panel' : 'External Display');
            const badgeStyle = isInternal
                ? 'background: rgba(56, 189, 248, 0.14); color: var(--accent-cyan); border-color: rgba(56, 189, 248, 0.35);'
                : 'background: rgba(16, 185, 129, 0.14); color: var(--accent-emerald); border-color: rgba(16, 185, 129, 0.35);';
            const modelLabel = isInternal ? 'Panel Name' : 'Display Model';
            const modelVal = d.panelName || d.name || 'N/A';

            div.innerHTML = `
                <div class="card-header">
                    <span class="card-title">${isInternal ? '💻' : '🖥️'} ${isInternal ? 'Internal Panel' : (d.name || modelVal)}</span>
                    <span class="card-badge" style="${badgeStyle}">${typeBadge}</span>
                </div>
                <div class="spec-list">
                    <div class="spec-row">
                        <span class="spec-label">${modelLabel}</span>
                        <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${modelVal}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Manufacturer</span>
                        <span class="spec-val">${d.manufacturer || 'Unknown'}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Connection Interface</span>
                        <span class="spec-val">${d.connectionType || typeBadge}</span>
                    </div>
                    <div class="spec-row">
                        <span class="spec-label">Native Resolution</span>
                        <span class="spec-val">${d.resolution || 'N/A'}</span>
                    </div>
                    ${d.refreshRate ? `
                    <div class="spec-row">
                        <span class="spec-label">Refresh Rate</span>
                        <span class="spec-val" style="color: var(--accent-cyan); font-weight: 600;">${d.refreshRate}</span>
                    </div>` : ''}
                    ${d.screenSize ? `
                    <div class="spec-row">
                        <span class="spec-label">Physical Screen Size</span>
                        <span class="spec-val">${d.screenSize}</span>
                    </div>` : ''}
                    ${d.panelId && d.panelId !== 'N/A' ? `
                    <div class="spec-row">
                        <span class="spec-label">EDID Hardware ID</span>
                        <span class="spec-val"><code>${d.panelId}</code></span>
                    </div>` : ''}
                </div>
            `;
            dispContainer.appendChild(div);
        });
    }
}

function renderThermals(thermals) {
    const tGrid = document.getElementById('thermalsGrid');
    if (!tGrid) return;
    tGrid.innerHTML = '';

    const items = [];
    if (thermals.cpuPackageTemp !== null) {
        items.push({ name: 'CPU Package', temp: thermals.cpuPackageTemp });
    }
    (thermals.cpuCores || []).forEach(c => {
        items.push({ name: c.name, temp: c.tempCelsius });
    });
    if (thermals.gpuTemp !== null) {
        items.push({ name: 'GPU Core', temp: thermals.gpuTemp });
    }
    (thermals.driveTemps || []).forEach(d => {
        items.push({ name: d.name, temp: d.tempCelsius });
    });
    (thermals.thermalZones || []).forEach(tz => {
        items.push({ name: tz.name, temp: tz.tempCelsius });
    });

    if (items.length === 0) {
        tGrid.innerHTML = `
            <div style="grid-column: 1 / -1; color: var(--text-muted); font-size: 13px; padding: 12px;">
                No hardware thermal zones exposed by ACPI in standard user mode.<br>
                Run as Administrator to enable low-level kernel driver thermal reading.
            </div>
        `;
    } else {
        items.forEach(item => {
            const temp = item.temp;
            const tempClass = temp > 75 ? 'temp-hot' : (temp > 55 ? 'temp-warm' : 'temp-cool');
            const div = document.createElement('div');
            div.className = 'thermal-card';
            div.innerHTML = `
                <div>
                    <div style="font-size: 13px; font-weight: 600; color: var(--text-primary);">${item.name}</div>
                    <div style="font-size: 11px; color: var(--text-muted);">Sensor Probe</div>
                </div>
                <div class="temp-badge ${tempClass}">${temp} °C</div>
            `;
            tGrid.appendChild(div);
        });
    }

    const fansGrid = document.getElementById('fansGrid');
    const badgeFansCount = document.getElementById('badgeFansCount');
    if (fansGrid) {
        fansGrid.innerHTML = '';
        const fans = thermals.fanSpeeds || [];
        if (badgeFansCount) {
            badgeFansCount.textContent = fans.length > 0 ? `${fans.length} Active Fan${fans.length > 1 ? 's' : ''}` : '0 Fans Detected';
        }
        if (fans.length === 0) {
            fansGrid.innerHTML = `
                <div style="grid-column: 1 / -1; color: var(--text-muted); font-size: 13px; padding: 14px; background: rgba(255,255,255,0.02); border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); line-height: 1.5;">
                    🌀 <strong>ACPI Standby / Embedded Controller Fan Mode</strong><br>
                    No tachometer fan speed sensors are directly exposed via standard WMI/ACPI counters on this hardware.<br>
                    Proprietary OEM fan controllers (Lenovo Vantage, ASUS Armoury Crate, Dell Alienware Command Center, HP OMEN Hub) manage fan curves directly inside the Embedded Controller (EC) firmware.
                </div>
            `;
        } else {
            fans.forEach(fan => {
                const div = document.createElement('div');
                div.className = 'thermal-card';
                let valDisplay = '';
                if (typeof fan.rpm === 'number') {
                    valDisplay = fan.unit === '%' ? `${fan.rpm}%` : `${fan.rpm.toLocaleString()} ${fan.unit || 'RPM'}`;
                } else {
                    valDisplay = String(fan.rpm || 'Active');
                }
                const subText = fan.source ? (fan.status ? `${fan.source} • ${fan.status}` : fan.source) : (fan.status || 'Cooling Fan');
                div.innerHTML = `
                    <div style="display: flex; align-items: center; gap: 12px;">
                        <span class="spin-anim" style="font-size: 1.5rem;">🌀</span>
                        <div>
                            <div style="font-size: 13px; font-weight: 600; color: var(--text-primary);">${fan.name}</div>
                            <div style="font-size: 11px; color: var(--text-muted);">${subText}</div>
                        </div>
                    </div>
                    <div class="temp-badge temp-cool">${valDisplay}</div>
                `;
                fansGrid.appendChild(div);
            });
        }
    }
}

function renderNetwork(interfaces, wifi) {
    if (wifi) {
        const wifiTitleEl = document.getElementById('wifiCardTitle');
        if (wifiTitleEl) {
            const wifiLogo = LogoMapper.getNetworkLogo(wifi.description || wifi.interface, wifi.manufacturer, wifi.driverProvider, wifi.pnpDeviceId);
            wifiTitleEl.innerHTML = wifiLogo
                ? `<img src="${wifiLogo.path}" alt="${wifiLogo.name}" class="net-vendor-logo"> Wi-Fi Live Telemetry & Data Usage`
                : `📡 Wi-Fi Live Telemetry & Data Usage`;
        }
        const valTotal = document.getElementById('valWifiTotalData');
        if (valTotal) valTotal.textContent = wifi.totalFormatted || '--';
        const valRecv = document.getElementById('valWifiRecvData');
        if (valRecv) valRecv.textContent = wifi.recvFormatted || '--';
        const valSent = document.getElementById('valWifiSentData');
        if (valSent) valSent.textContent = wifi.sentFormatted || '--';
        const valRecvPackets = document.getElementById('valWifiRecvPackets');
        if (valRecvPackets) valRecvPackets.textContent = `${(wifi.packetsRecv || 0).toLocaleString()} packets`;
        const valSentPackets = document.getElementById('valWifiSentPackets');
        if (valSentPackets) valSentPackets.textContent = `${(wifi.packetsSent || 0).toLocaleString()} packets`;
        const valSpeed = document.getElementById('valWifiLinkSpeed');
        if (valSpeed) valSpeed.textContent = `${wifi.speedMbps || 0} Mbps`;
        const badgeSpeed = document.getElementById('badgeWifiSpeed');
        if (badgeSpeed) badgeSpeed.textContent = `${wifi.speedMbps || 0} Mbps`;
        const badgeState = document.getElementById('badgeWifiState');
        if (badgeState) badgeState.textContent = wifi.connected ? 'Connected' : 'Disconnected';
        const valLinkState = document.getElementById('valWifiLinkState');
        if (valLinkState) valLinkState.textContent = wifi.connected ? 'Active' : 'Disconnected';
        const valAdapter = document.getElementById('valWifiAdapterName');
        if (valAdapter) valAdapter.textContent = wifi.interface || 'Wi-Fi';

        const ssidDisplay = wifi.ssid ? (wifi.signalPercent ? `${wifi.ssid} (${wifi.signalPercent})` : wifi.ssid) : 'Disconnected';
        setVal('valWifiSsidSignal', ssidDisplay, '--');
        setVal('valWifiProtocol', wifi.protocol, 'N/A');
        setVal('valWifiSecurity', wifi.securityType, 'N/A');
        setVal('valWifiBandwidth', wifi.currentBandwidth, 'N/A');

        const rowSupProto = document.getElementById('rowWifiSupportedProtocols');
        if (rowSupProto) {
            if (wifi.supportedProtocols) {
                rowSupProto.style.display = 'flex';
                setVal('valWifiSupportedProtocols', wifi.supportedProtocols);
            } else {
                rowSupProto.style.display = 'none';
            }
        }
        const rowSupBands = document.getElementById('rowWifiSupportedBands');
        if (rowSupBands) {
            if (wifi.supportedBandwidths) {
                rowSupBands.style.display = 'flex';
                setVal('valWifiSupportedBands', wifi.supportedBandwidths);
            } else {
                rowSupBands.style.display = 'none';
            }
        }
    }

    const hwList = document.getElementById('hardwareNetworkAdaptersList');
    const virtList = document.getElementById('virtualNetworkAdaptersList');
    const virtCard = document.getElementById('virtualAdaptersCard');
    const badgeHwCount = document.getElementById('badgeHwAdaptersCount');
    const badgeVirtCount = document.getElementById('badgeVirtAdaptersCount');

    const hwAdapters = (interfaces || []).filter(nic => !nic.isVirtual);
    const virtAdapters = (interfaces || []).filter(nic => nic.isVirtual);

    if (badgeHwCount) badgeHwCount.textContent = `${hwAdapters.length} Adapter${hwAdapters.length === 1 ? '' : 's'}`;
    if (badgeVirtCount) badgeVirtCount.textContent = `${virtAdapters.length} Adapter${virtAdapters.length === 1 ? '' : 's'}`;
    if (virtCard) virtCard.style.display = virtAdapters.length > 0 ? '' : 'none';

    const buildAdapterCard = (nic) => {
        const div = document.createElement('div');
        div.className = 'card';
        const isConn = nic.connected === true;
        const logo = LogoMapper.getNetworkLogo(nic.description, nic.manufacturer, nic.driverProvider, nic.pnpDeviceId);
        const iconHtml = logo
            ? `<img src="${logo.path}" alt="${logo.name}" class="net-vendor-logo">`
            : `<span style="margin-right: 6px;">${nic.isVirtual ? '🧩' : '📶'}</span>`;

        const badgeText = isConn ? (nic.dhcpEnabled ? 'Connected • DHCP' : 'Connected • Static') : 'Disconnected';
        const badgeStyle = isConn
            ? 'background: rgba(16, 185, 129, 0.14); color: var(--accent-emerald); border-color: rgba(16, 185, 129, 0.35);'
            : 'background: rgba(148, 163, 184, 0.12); color: var(--text-muted); border-color: rgba(148, 163, 184, 0.25);';

        const ctrlSpeedRow = nic.controllerMaxSpeed
            ? `<div class="spec-row"><span class="spec-label">Controller Max Speed</span><span class="spec-val" style="color: var(--accent-emerald); font-weight: 600;">${nic.controllerMaxSpeed}</span></div>`
            : '';

        let bodyRows = '';
        if (isConn) {
            const linkSpeedRow = nic.currentLinkSpeed
                ? `<div class="spec-row"><span class="spec-label">Current Link Speed</span><span class="spec-val" style="color: var(--accent-cyan); font-weight: 600;">${nic.currentLinkSpeed}</span></div>`
                : '';
            const trafficRow = nic.traffic && nic.traffic.totalFormatted
                ? `<div class="spec-row"><span class="spec-label">Session Traffic (RX / TX)</span><span class="spec-val">${nic.traffic.recvFormatted} / ${nic.traffic.sentFormatted}</span></div>`
                : '';
            bodyRows = `
                ${ctrlSpeedRow}
                ${linkSpeedRow}
                <div class="spec-row">
                    <span class="spec-label">IPv4 Address</span>
                    <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${nic.ipv4 || 'N/A'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">MAC Address</span>
                    <span class="spec-val"><code>${nic.macAddress || 'N/A'}</code></span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Subnet Mask</span>
                    <span class="spec-val">${nic.subnetMask || 'N/A'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Default Gateway</span>
                    <span class="spec-val">${nic.defaultGateway || 'N/A'}</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">DNS Servers</span>
                    <span class="spec-val">${(nic.dnsServers || []).join(', ') || 'N/A'}</span>
                </div>
                ${trafficRow}
            `;
        } else {
            bodyRows = `
                ${ctrlSpeedRow}
                <div class="spec-row">
                    <span class="spec-label">Connection Status</span>
                    <span class="spec-val" style="color: var(--text-muted); font-weight: 600;">Disconnected</span>
                </div>
                <div class="spec-row">
                    <span class="spec-label">Interface</span>
                    <span class="spec-val">${nic.adapterName || (nic.isVirtual ? 'Virtual Adapter' : 'Network Adapter')}</span>
                </div>
                ${nic.macAddress && nic.macAddress !== 'N/A' ? `
                <div class="spec-row">
                    <span class="spec-label">MAC Address</span>
                    <span class="spec-val"><code>${nic.macAddress}</code></span>
                </div>` : ''}
            `;
        }

        div.innerHTML = `
            <div class="card-header">
                <span class="card-title" style="display: flex; align-items: center;">${iconHtml}<span>${nic.description}</span></span>
                <span class="card-badge" style="${badgeStyle}">${badgeText}</span>
            </div>
            <div class="spec-list">
                ${bodyRows}
            </div>
        `;
        return div;
    };

    if (hwList) {
        hwList.innerHTML = '';
        if (hwAdapters.length === 0) {
            hwList.innerHTML = '<div style="color: var(--text-muted); padding: 12px;">No hardware network adapters detected.</div>';
        } else {
            hwAdapters.forEach(nic => hwList.appendChild(buildAdapterCard(nic)));
        }
    }

    if (virtList) {
        virtList.innerHTML = '';
        virtAdapters.forEach(nic => virtList.appendChild(buildAdapterCard(nic)));
    }
}

function renderPeripherals(p) {
    const bat = p.battery || {};
    const hasBattery = bat.hasBattery !== false && (bat.percent > 0 || bat.designCapacityMWh > 0);

    // Battery Dashboard Status
    const badgeBat = document.getElementById('badgeBatteryStatus');
    if (badgeBat) badgeBat.textContent = bat.status || (bat.powerPlugged ? 'Plugged In (AC)' : 'Discharging');

    const badgeBatHealth = document.getElementById('badgeBatteryHealth');
    if (badgeBatHealth) {
        badgeBatHealth.textContent = bat.healthPercent ? `Health: ${bat.healthPercent}%` : (hasBattery ? 'Health: 100%' : 'Desktop AC Power');
        if (bat.healthPercent && bat.healthPercent < 75) {
            badgeBatHealth.style.color = 'var(--accent-amber)';
        } else {
            badgeBatHealth.style.color = 'var(--accent-emerald)';
        }
    }

    // Live State of Charge Meter
    const valBatPercent = document.getElementById('valBatteryPercent');
    if (valBatPercent) valBatPercent.textContent = hasBattery ? `${bat.percent || 0}%` : 'AC Direct';

    const barFill = document.getElementById('batteryBarFill');
    if (barFill) {
        const pct = bat.percent || 0;
        barFill.style.width = `${pct}%`;
        if (pct <= 20) {
            barFill.style.background = 'linear-gradient(90deg, #f43f5e, #f59e0b)';
        } else if (pct <= 45) {
            barFill.style.background = 'linear-gradient(90deg, #f59e0b, #38bdf8)';
        } else {
            barFill.style.background = 'linear-gradient(90deg, #10b981, #38bdf8)';
        }
    }

    const valBatSource = document.getElementById('valBatterySource');
    if (valBatSource) valBatSource.textContent = bat.status || (bat.powerPlugged ? 'Plugged In (AC Line)' : 'Battery Power (DC)');

    const valBatRuntime = document.getElementById('valBatteryRuntime');
    if (valBatRuntime) {
        if (bat.estimatedRuntime && bat.estimatedRuntime !== 'N/A') {
            valBatRuntime.textContent = `${bat.estimatedRuntime} estimated remaining`;
        } else if (bat.powerPlugged) {
            valBatRuntime.textContent = 'AC Connected (Full / Sustained Power)';
        } else {
            valBatRuntime.textContent = 'Battery Power Active';
        }
    }

    // Health & Wear Meter
    const valHealthPct = document.getElementById('valBatteryHealthPct');
    if (valHealthPct) valHealthPct.textContent = bat.healthPercent ? `${bat.healthPercent}%` : (hasBattery ? '100%' : 'N/A');

    const healthFill = document.getElementById('batteryHealthFill');
    if (healthFill) {
        healthFill.style.width = `${bat.healthPercent || (hasBattery ? 100 : 0)}%`;
    }

    const valHealthAssess = document.getElementById('valBatteryHealthAssessment');
    if (valHealthAssess) {
        valHealthAssess.textContent = bat.healthAssessment || (hasBattery ? 'Healthy' : 'N/A');
    }

    const valWear = document.getElementById('valBatteryWear');
    if (valWear) {
        if (bat.healthPercent) {
            const wear = Math.max(0, (100 - bat.healthPercent)).toFixed(1);
            valWear.textContent = `Wear Level: ${wear}% degradation`;
        } else {
            valWear.textContent = 'Wear Level: 0.0%';
        }
    }

    // Detailed 3-Column Telemetry
    setVal('valBatManufacturer', bat.manufacturer);
    setVal('valBatDeviceName', bat.deviceName);
    setVal('valBatSerial', bat.serialNumber);
    setVal('valBatUniqueId', bat.uniqueId);
    setVal('valBatChemistry', bat.chemistry);

    setVal('valBatDesignCap', bat.designCapacity);
    setVal('valBatFullCap', bat.fullChargeCapacity);
    setVal('valBatRemainingCap', bat.remainingCapacity);
    setVal('valBatVoltage', bat.voltage);
    setVal('valBatDesignVoltage', bat.designVoltage);
    setVal('valBatPowerRate', bat.powerRateFormatted || 'N/A');

    setVal('valBatCycleCount', bat.cycleCountDisplay || (bat.cycleCount !== null && bat.cycleCount !== undefined ? `${bat.cycleCount} Cycles` : 'N/A'));
    setVal('valBatTemp', bat.temperature);
    setVal('valBatActiveRuntimeEst', bat.activeRuntimeEstimate || 'N/A');
    setVal('valBatEnergyDrained', bat.totalEnergyDischargedFormatted || 'N/A');
    setVal('valBatManufactureDate', bat.manufactureDate);
    setVal('valBatFirstUseDate', bat.firstUseDate);
    setVal('valBatStatusDesc', `${bat.status || 'Active'} (${bat.powerPlugged ? 'AC Connected' : 'Battery Power'})`);

    // Smart Charging & Conservation Mode Banner (Vendor-neutral, shows Supported or Not Supported across all modern OEMs & Windows 11)
    const cm = bat.conservationMode || {};
    const bannerCm = document.getElementById('batteryThresholdBanner');
    if (bannerCm) {
        if (!hasBattery) {
            bannerCm.style.display = 'none';
        } else {
            bannerCm.style.display = 'flex';
            const elName = document.getElementById('valThresholdFeatureName');
            if (elName) elName.textContent = cm.featureName || 'Smart Charging & Battery Conservation';

            const badgeSup = document.getElementById('badgeThresholdSupported');
            if (badgeSup) {
                badgeSup.textContent = cm.supported ? 'Supported' : 'Not Supported';
                badgeSup.style.background = cm.supported ? 'rgba(16, 185, 129, 0.2)' : 'rgba(100, 116, 139, 0.2)';
                badgeSup.style.color = cm.supported ? '#34d399' : '#94a3b8';
            }

            const badgeStat = document.getElementById('badgeThresholdStatus');
            if (badgeStat) {
                badgeStat.style.display = 'none';
            }

            const elDetails = document.getElementById('valThresholdDetails');
            if (elDetails) {
                elDetails.textContent = cm.details || (cm.supported
                    ? 'Smart Charging and hardware battery conservation thresholds are supported on this machine.'
                    : 'Smart Charging or hardware battery conservation threshold is not supported on this device.');
            }
        }
    }

    // Bluetooth Radio & Specifications
    const btContainer = document.getElementById('btAdaptersContainer');
    const btVerBadge = document.getElementById('badgeBluetoothVersion');
    const btStateBadge = document.getElementById('badgeBluetoothState');
    const btData = p.bluetooth || {};
    const btAdapters = btData.adapters || [];

    if (btAdapters.length > 0) {
        const primaryBt = btAdapters[0];
        if (btVerBadge) btVerBadge.textContent = primaryBt.bluetoothVersion || 'Bluetooth';
        if (btStateBadge) {
            const st = primaryBt.radioState || 'OK';
            btStateBadge.textContent = `Radio: ${st}`;
            const isOn = ['on', 'ok'].includes(st.toLowerCase());
            btStateBadge.style.background = isOn ? 'rgba(5, 150, 105, 0.1)' : 'rgba(245, 158, 11, 0.1)';
            btStateBadge.style.color = isOn ? 'var(--accent-emerald)' : 'var(--accent-amber)';
        }
        if (btContainer) {
            btContainer.innerHTML = '';
            btAdapters.forEach((bt, idx) => {
                const wrap = document.createElement('div');
                if (idx > 0) {
                    wrap.style.marginTop = '16px';
                    wrap.style.paddingTop = '16px';
                    wrap.style.borderTop = '1px solid var(--border-subtle)';
                }
                const featChips = (bt.features || []).map(f => `<span class="bt-feature-chip">${f}</span>`).join('');
                const profChips = (bt.profiles || []).map(pr => `<span class="bt-feature-chip bt-profile-chip">${pr}</span>`).join('');
                wrap.innerHTML = `
                    <div class="spec-list">
                        <div class="spec-row">
                            <span class="spec-label">Bluetooth Controller</span>
                            <span class="spec-val" style="font-weight: 700;">${bt.name || 'Bluetooth Adapter'}</span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">Bluetooth Standard Version</span>
                            <span class="spec-val" style="color: var(--accent-cyan); font-weight: 700;">${bt.bluetoothVersion || 'N/A'}</span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">Manufacturer / Radio Vendor</span>
                            <span class="spec-val">${bt.manufacturer || 'Unknown'}</span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">LMP Version / Subversion</span>
                            <span class="spec-val" style="font-family: var(--font-mono);">LMP ${bt.lmpVersion || 'N/A'}</span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">HCI Version / Revision</span>
                            <span class="spec-val" style="font-family: var(--font-mono);">HCI ${bt.hciVersion || 'N/A'}</span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">Radio MAC Address</span>
                            <span class="spec-val"><code>${bt.macAddress || 'N/A'}</code></span>
                        </div>
                        <div class="spec-row">
                            <span class="spec-label">Driver Version</span>
                            <span class="spec-val">${bt.driverVersion || 'N/A'}${bt.driverProvider && bt.driverProvider !== 'N/A' ? ` (${bt.driverProvider})` : ''}</span>
                        </div>
                        ${bt.maxAdPayloadBytes ? `
                        <div class="spec-row">
                            <span class="spec-label">Max Extended Ad Payload</span>
                            <span class="spec-val">${bt.maxAdPayloadBytes} bytes</span>
                        </div>` : ''}
                    </div>
                    ${featChips ? `
                    <div class="bt-section-block">
                        <div class="bt-section-title">Supported Bluetooth Capabilities & Features</div>
                        <div class="bt-feature-chips">${featChips}</div>
                    </div>` : ''}
                    ${profChips ? `
                    <div class="bt-section-block">
                        <div class="bt-section-title">Active Windows Profiles & Services</div>
                        <div class="bt-feature-chips">${profChips}</div>
                    </div>` : ''}
                `;
                btContainer.appendChild(wrap);
            });
        }
    } else {
        if (btVerBadge) btVerBadge.textContent = 'Not Detected';
        if (btStateBadge) {
            btStateBadge.textContent = 'Unavailable';
            btStateBadge.style.background = 'rgba(100, 116, 139, 0.1)';
            btStateBadge.style.color = 'var(--text-muted)';
        }
        if (btContainer) {
            btContainer.innerHTML = '<div style="font-size: 13px; color: var(--text-muted); padding: 8px 0;">No Bluetooth radio adapter detected on this system.</div>';
        }
    }

    // Audio
    const audioContainer = document.getElementById('audioDevicesList');
    if (audioContainer) {
        audioContainer.innerHTML = '';
        (p.soundDevices || []).forEach(snd => {
            const row = document.createElement('div');
            row.className = 'spec-row';
            row.innerHTML = `
                <span class="spec-label">🔊 ${snd.name}</span>
                <span class="spec-val">${snd.manufacturer || 'Audio Endpoint'}</span>
            `;
            audioContainer.appendChild(row);
        });
    }

    // USB
    const usbContainer = document.getElementById('usbDevicesList');
    if (usbContainer) {
        usbContainer.innerHTML = '';
        (p.usbDevices || []).forEach(dev => {
            const div = document.createElement('div');
            div.className = 'card';
            div.innerHTML = `
                <div class="card-header">
                    <span class="card-title">🔌 ${dev.name}</span>
                    <span class="card-badge">${dev.status}</span>
                </div>
                <div style="font-size: 11px; font-family: var(--font-mono); color: var(--text-muted); word-break: break-all;">
                    ${dev.deviceId}
                </div>
            `;
            usbContainer.appendChild(div);
        });
    }
}

function handleLiveMetrics(metrics) {
    if (!metrics) return;

    // CPU Live update (0.5s)
    if (metrics.cpu) {
        const cpuOverall = Math.round(metrics.cpu.overall || 0);
        GaugeRenderer.updateGauge('gaugeCpu', cpuOverall, 100, '%');
        if (sparklineCpu) sparklineCpu.push(cpuOverall);

        const badgeOverall = document.getElementById('badgeOverallCpuLoad');
        if (badgeOverall) badgeOverall.textContent = `Total: ${cpuOverall}%`;

        if (metrics.cpu.cores && metrics.cpu.cores.length > 0) {
            renderCoresGrid(metrics.cpu.cores);
        }
    }

    // GPU Live update (0.5s)
    if (metrics.gpu) {
        const gpuLoad = Math.round(metrics.gpu.load || 0);
        GaugeRenderer.updateGauge('gaugeGpu', gpuLoad, 100, '%');
        if (sparklineGpu) sparklineGpu.push(gpuLoad);

        const badgeGpu = document.getElementById('badgeGpuLive');
        if (badgeGpu) badgeGpu.textContent = `Load: ${metrics.gpu.load}%`;

        const luidMap = metrics.gpu.loadsByLuid || {};
        (systemData?.graphics?.gpus || []).forEach((gpu, idx) => {
            const gpuIdx = (gpu.gpuIndex !== undefined && gpu.gpuIndex !== null) ? gpu.gpuIndex : idx;
            const el = document.getElementById(`gpuLoadVal-${gpuIdx}`);
            if (el && gpu.luid && luidMap[gpu.luid] !== undefined) {
                el.textContent = `${luidMap[gpu.luid]}%`;
            }
        });
    }

    // Memory Live update (0.5s)
    if (metrics.memory) {
        const memPct = Math.round(metrics.memory.percentUsed || 0);
        GaugeRenderer.updateGauge('gaugeMemory', memPct, 100, '%');
        if (sparklineRam) sparklineRam.push(memPct);

        const valRamUsed = document.getElementById('valRamUsed');
        if (valRamUsed && metrics.memory.usedFormatted) {
            valRamUsed.textContent = metrics.memory.usedFormatted;
        }
        const valRamPercent = document.getElementById('valRamPercent');
        if (valRamPercent) valRamPercent.textContent = `${memPct}%`;
    }

    // Thermals Live update (0.5s)
    if (metrics.thermals) {
        renderThermals(metrics.thermals);
        const t = metrics.thermals;
        if (t.cpuPackageTemp !== null) {
            const chipCpu = document.getElementById('chipCpuTemp');
            if (chipCpu) chipCpu.textContent = `${t.cpuPackageTemp} °C`;
            const badgeCpu = document.getElementById('badgeCpuTemp');
            if (badgeCpu) badgeCpu.textContent = `Package Temp: ${t.cpuPackageTemp} °C`;
        }
        if (t.gpuTemp !== null) {
            const chipGpu = document.getElementById('chipGpuTemp');
            if (chipGpu) chipGpu.textContent = `${t.gpuTemp} °C`;
            const badgeGpu = document.getElementById('badgeGpuTemp');
            if (badgeGpu) badgeGpu.textContent = `Core Temp: ${t.gpuTemp} °C`;
        }
    }

    // Battery Live update (0.5s)
    if (metrics.battery) {
        const b = metrics.battery;
        const valPct = document.getElementById('valBatteryPercent');
        if (valPct) {
            valPct.textContent = b.hasBattery !== false && b.percent > 0 ? `${b.percent}%` : (b.powerPlugged ? 'AC Direct' : `${b.percent || 0}%`);
        }
        const barFill = document.getElementById('batteryBarFill');
        if (barFill) {
            const pct = b.hasBattery !== false && b.percent > 0 ? b.percent : 100;
            barFill.style.width = `${pct}%`;
            if (pct <= 20) {
                barFill.style.background = 'linear-gradient(90deg, #f43f5e, #f59e0b)';
            } else if (pct <= 45) {
                barFill.style.background = 'linear-gradient(90deg, #f59e0b, #38bdf8)';
            } else {
                barFill.style.background = 'linear-gradient(90deg, #10b981, #38bdf8)';
            }
        }
        const valSrc = document.getElementById('valBatterySource');
        if (valSrc) valSrc.textContent = b.status || (b.powerPlugged ? 'Plugged In (AC Line)' : 'Battery Power (DC)');
        const badgeStat = document.getElementById('badgeBatteryStatus');
        if (badgeStat) badgeStat.textContent = b.status || (b.powerPlugged ? 'Plugged In (AC)' : 'Discharging');
        const valVolt = document.getElementById('valBatVoltage');
        if (valVolt && b.voltage) valVolt.textContent = b.voltage;
        const valRem = document.getElementById('valBatRemainingCap');
        if (valRem && b.remainingCapacity) valRem.textContent = b.remainingCapacity;
        const valRate = document.getElementById('valBatPowerRate');
        if (valRate && b.powerRateFormatted) valRate.textContent = b.powerRateFormatted;
        const valStatusDesc = document.getElementById('valBatStatusDesc');
        if (valStatusDesc && b.status) valStatusDesc.textContent = `${b.status} (${b.powerPlugged ? 'AC Connected' : 'Battery Power'})`;
        const valRuntime = document.getElementById('valBatteryRuntime');
        if (valRuntime) {
            if (b.estimatedRuntime) {
                valRuntime.textContent = `${b.estimatedRuntime} estimated remaining`;
            } else if (b.powerPlugged) {
                valRuntime.textContent = 'AC Connected (Full / Sustained Power)';
            } else {
                valRuntime.textContent = 'Battery Power Active';
            }
        }
    }

    // NPU Live Telemetry update (0.5s)
    if (metrics.npuLoad !== undefined) {
        const elNpuLoad = document.getElementById('valNpuLoad');
        const elNpuBar = document.getElementById('npuLoadBar');
        if (elNpuLoad) elNpuLoad.textContent = `${Math.round(metrics.npuLoad)}%`;
        if (elNpuBar) elNpuBar.style.width = `${Math.min(100, Math.max(0, metrics.npuLoad))}%`;
    }

    // Wi-Fi Live Telemetry update (0.5s)
    if (metrics.network && metrics.network.wifi) {
        const w = metrics.network.wifi;
        const valTotal = document.getElementById('valWifiTotalData');
        if (valTotal && w.totalFormatted) valTotal.textContent = w.totalFormatted;
        const valRecv = document.getElementById('valWifiRecvData');
        if (valRecv && w.recvFormatted) valRecv.textContent = w.recvFormatted;
        const valSent = document.getElementById('valWifiSentData');
        if (valSent && w.sentFormatted) valSent.textContent = w.sentFormatted;
        const valRecvPackets = document.getElementById('valWifiRecvPackets');
        if (valRecvPackets && w.packetsRecv !== undefined) valRecvPackets.textContent = `${w.packetsRecv.toLocaleString()} packets`;
        const valSentPackets = document.getElementById('valWifiSentPackets');
        if (valSentPackets && w.packetsSent !== undefined) valSentPackets.textContent = `${w.packetsSent.toLocaleString()} packets`;
        const badgeSpeed = document.getElementById('badgeWifiSpeed');
        if (badgeSpeed && w.speedMbps) badgeSpeed.textContent = `${w.speedMbps} Mbps`;
    }
}
