const { app, BrowserWindow, ipcMain, dialog, Menu, shell } = require('electron');
const path = require('path');
const { spawn, exec } = require('child_process');
const fs = require('fs');

// Windows 7 compatibility switches
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion');
// Optional software rendering fallback if needed
// app.commandLine.appendSwitch('disable-gpu-sandbox');

// Completely disable default application menu (File, Edit, View, Window, Help)
Menu.setApplicationMenu(null);

let mainWindow = null;
let streamProcess = null;
let currentStreamInterval = 0.5;

// Find suitable Python executable & backend script
function getScriptPath() {
    if (app.isPackaged) {
        const p = path.join(process.resourcesPath, 'backend', 'sysinfo_collector.py');
        if (fs.existsSync(p)) return p;
    }
    return path.join(__dirname, 'backend', 'sysinfo_collector.py');
}

function getBackendCwd() {
    if (app.isPackaged) {
        const p = path.join(process.resourcesPath, 'backend');
        if (fs.existsSync(p)) return p;
    }
    return __dirname;
}

function getPythonCommand() {
    // 1. Check bundled portable Python in resources
    if (app.isPackaged) {
        const bundled = path.join(process.resourcesPath, 'python', 'python.exe');
        if (fs.existsSync(bundled)) return bundled;
    }
    // 2. Check local bundled python in project root
    const localBundled = path.join(__dirname, 'python', 'python.exe');
    if (fs.existsSync(localBundled)) return localBundled;

    // 3. Fallback to WindowsApps or system PATH
    const localAppData = process.env.LOCALAPPDATA || '';
    const winAppsPython = path.join(localAppData, 'Microsoft', 'WindowsApps', 'python.exe');
    if (fs.existsSync(winAppsPython)) {
        return winAppsPython;
    }
    return 'python';
}

function createWindow() {
    mainWindow = new BrowserWindow({
        width: 1240,
        height: 860,
        minWidth: 1000,
        minHeight: 680,
        title: 'Hardware Intelligence & System Diagnostics',
        icon: path.join(__dirname, 'src', 'assets', 'icon.png'),
        backgroundColor: '#0a0d14',
        show: true,
        autoHideMenuBar: true,
        webPreferences: {
            preload: path.join(__dirname, 'preload.js'),
            contextIsolation: true,
            nodeIntegration: false,
            sandbox: false
        }
    });

    mainWindow.setMenuBarVisibility(false);
    mainWindow.removeMenu();

    mainWindow.loadFile(path.join(__dirname, 'src', 'index.html'));

    mainWindow.on('closed', () => {
        mainWindow = null;
        stopStreaming();
    });
}

// IPC Handlers
ipcMain.handle('get-system-info', async () => {
    return new Promise((resolve, reject) => {
        const pyCmd = getPythonCommand();
        const scriptPath = getScriptPath();
        const cwd = getBackendCwd();
        
        const proc = spawn(pyCmd, [scriptPath], {
            cwd: cwd,
            windowsHide: true
        });

        let stdoutData = '';
        let stderrData = '';

        proc.stdout.on('data', (data) => {
            stdoutData += data.toString('utf-8');
        });

        proc.stderr.on('data', (data) => {
            const str = data.toString('utf-8');
            const lines = str.split('\n');
            for (const line of lines) {
                const trimmed = line.trim();
                if (trimmed.startsWith('{"_progress":')) {
                    try {
                        const parsed = JSON.parse(trimmed);
                        if (mainWindow && !mainWindow.isDestroyed()) {
                            mainWindow.webContents.send('init-progress', parsed);
                        }
                    } catch (e) {}
                } else if (trimmed) {
                    stderrData += line + '\n';
                }
            }
        });

        proc.on('close', (code) => {
            if (code === 0 && stdoutData.trim()) {
                try {
                    const parsed = JSON.parse(stdoutData.trim());
                    resolve({ success: true, data: parsed });
                } catch (e) {
                    reject({ success: false, error: 'Failed to parse JSON: ' + e.message, raw: stdoutData });
                }
            } else {
                reject({ success: false, error: stderrData || `Python exited with code ${code}` });
            }
        });

        proc.on('error', (err) => {
            reject({ success: false, error: 'Failed to launch Python (' + pyCmd + '): ' + err.message });
        });
    });
});

function startStreamingProcess() {
    if (streamProcess) return;

    const pyCmd = getPythonCommand();
    const scriptPath = getScriptPath();
    const cwd = getBackendCwd();

    streamProcess = spawn(pyCmd, [scriptPath, '--stream', `--interval=${currentStreamInterval}`], {
        cwd: cwd,
        windowsHide: true
    });

    let buffer = '';

    streamProcess.stdout.on('data', (chunk) => {
        buffer += chunk.toString('utf-8');
        const lines = buffer.split('\n');
        buffer = lines.pop();

        for (const line of lines) {
            if (line.trim()) {
                try {
                    const metric = JSON.parse(line.trim());
                    if (mainWindow && !mainWindow.isDestroyed()) {
                        mainWindow.webContents.send('live-metrics', metric);
                    }
                } catch (e) {}
            }
        }
    });

    streamProcess.on('close', () => {
        streamProcess = null;
    });
}

ipcMain.handle('start-stream', (event) => {
    if (streamProcess) {
        return { success: true, message: 'Already streaming' };
    }
    startStreamingProcess();
    return { success: true };
});

function stopStreaming() {
    if (streamProcess) {
        try {
            streamProcess.kill();
        } catch (e) {}
        streamProcess = null;
    }
}

ipcMain.handle('stop-stream', () => {
    stopStreaming();
    return { success: true };
});

ipcMain.handle('set-stream-interval', (event, interval) => {
    const val = Number(interval);
    if (!isNaN(val) && val > 0) {
        currentStreamInterval = val;
    }
    if (streamProcess && streamProcess.stdin && !streamProcess.stdin.destroyed) {
        try {
            streamProcess.stdin.write(`interval:${currentStreamInterval}\n`);
            return { success: true, interval: currentStreamInterval };
        } catch (e) {}
    }
    // Fallback: restart stream with the new interval parameter
    if (streamProcess) {
        stopStreaming();
        startStreamingProcess();
    }
    return { success: true, interval: currentStreamInterval };
});

function checkProcessElevated() {
    return new Promise((resolve) => {
        exec('fltmc', (err) => {
            resolve(!err);
        });
    });
}

function checkUserIsAdminAccount() {
    return new Promise((resolve) => {
        // whoami /groups returns S-1-5-32-544 for any user belonging to Administrators
        exec('whoami /groups', (err, stdout) => {
            if (!err && stdout) {
                resolve(stdout.includes('S-1-5-32-544'));
            } else {
                resolve(false);
            }
        });
    });
}

function relaunchElevated(onFailed) {
    const isPackaged = app.isPackaged;
    const exe = process.env.PORTABLE_EXECUTABLE_FILE || process.execPath;
    let psScript;
    if (isPackaged) {
        psScript = `Start-Process -FilePath '${exe.replace(/'/g, "''")}' -Verb RunAs`;
    } else {
        const appPath = app.getAppPath();
        psScript = `Start-Process -FilePath '${exe.replace(/'/g, "''")}' -ArgumentList '${appPath.replace(/'/g, "''")}' -Verb RunAs`;
    }

    const encoded = Buffer.from(psScript, 'utf16le').toString('base64');
    exec(`powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand ${encoded}`, (err) => {
        if (!err) {
            app.quit();
        } else {
            if (typeof onFailed === 'function') onFailed();
        }
    });
}

ipcMain.handle('relaunch-as-admin', () => {
    relaunchElevated(() => {});
});

ipcMain.handle('open-external', async (event, url) => {
    if (url && (url.startsWith('https://') || url.startsWith('http://'))) {
        try {
            await shell.openExternal(url);
            return { success: true };
        } catch (err) {
            return { success: false, error: err.message };
        }
    }
    return { success: false };
});

ipcMain.handle('export-report', async (event, { format, data }) => {
    if (!mainWindow) return { success: false };

    const filters = format === 'json'
        ? [{ name: 'JSON Files', extensions: ['json'] }]
        : [{ name: 'Text Diagnostic Files', extensions: ['txt'] }];

    const { canceled, filePath } = await dialog.showSaveDialog(mainWindow, {
        title: 'Export System Report',
        defaultPath: path.join(app.getPath('documents'), `system-report-${Date.now()}.${format}`),
        filters
    });

    if (canceled || !filePath) {
        return { success: false, canceled: true };
    }

    try {
        let content = '';
        if (format === 'json') {
            content = JSON.stringify(data, null, 2);
        } else {
            // Formatted text report
            content = generateTextReport(data);
        }
        fs.writeFileSync(filePath, content, 'utf-8');
        return { success: true, filePath };
    } catch (err) {
        return { success: false, error: err.message };
    }
});

function generateTextReport(data) {
    const o = data.overview || {};
    const mb = data.motherboard || {};
    const b = data.bios || {};
    const c = data.cpu || {};
    const m = data.memory || {};
    const s = data.storage || {};
    const g = data.graphics || {};

    let lines = [
        '================================================================================',
        'SYSTEM HARDWARE & DIAGNOSTIC REPORT',
        'Publisher: Mithun-S-0071',
        `Generated: ${data.timestamp || new Date().toISOString()}`,
        '================================================================================',
        '',
        '[SYSTEM OVERVIEW]',
        `Computer Name:     ${o.computerName || 'N/A'}`,
        `OS Name:           ${o.osName || 'N/A'}`,
        `OS Version/Build:  ${o.osVersion || ''} (Build ${o.osBuild || ''})`,
        `Architecture:      ${o.osArchitecture || 'N/A'}`,
        `Manufacturer:      ${o.manufacturer || 'N/A'}`,
        `Model:             ${o.model || 'N/A'}`,
        `System SKU:        ${o.systemSKU || 'N/A'}`,
        `Uptime:            ${o.uptime || 'N/A'}`,
        `Last Boot Time:    ${o.lastBootUpTime || 'N/A'}`,
        '',
        '[MOTHERBOARD & BIOS]',
        `Motherboard:       ${mb.manufacturer || ''} ${mb.product || ''} (Serial: ${mb.serialNumber || 'N/A'})`,
        `BIOS Vendor:       ${b.vendor || 'N/A'}`,
        `BIOS Version:      ${b.version || 'N/A'}`,
        `SMBIOS Version:    ${b.smbiosVersion || 'N/A'}`,
        `BIOS Date:         ${b.releaseDate || 'N/A'}`,
        `Boot Mode:         ${b.bootMode || 'N/A'}`,
        '',
        '[PROCESSOR (CPU)]',
        `Model:             ${c.name || 'N/A'}`,
        `Cores / Threads:   ${c.physicalCores || 0} Cores / ${c.logicalThreads || 0} Threads`,
        `Base / Max Clock:  ${c.baseClockMHz || 0} MHz / ${c.maxClockMHz || 0} MHz`,
        `L2 / L3 Cache:     ${c.l2CacheKB || 0} KB / ${c.l3CacheKB || 0} KB`,
        `Virtualization:    ${c.virtualizationFirmwareEnabled ? 'Enabled' : 'Disabled'}`,
    ];

    if (data.npu && data.npu.hasNpu) {
        lines.push('');
        lines.push('[NEURAL PROCESSING UNIT (NPU)]');
        lines.push(`Accelerator:       ${data.npu.name || 'Dedicated AI NPU'}`);
        lines.push(`Manufacturer:      ${data.npu.manufacturer || 'N/A'}`);
        lines.push(`Architecture:      ${data.npu.architecture || 'N/A'}`);
        lines.push(`Driver Version:    ${data.npu.driverVersion || 'N/A'}`);
        lines.push(`Hardware Status:   ${data.npu.status || 'Active'}`);
        lines.push(`Framework Support: ${data.npu.computeCapability || 'DirectML / ONNX'}`);
    }

    lines.push('');
    lines.push('[MEMORY (RAM)]');
    lines.push(`Total RAM:         ${m.totalFormatted || 'N/A'}`);
    lines.push(`Used RAM:          ${m.usedFormatted || 'N/A'} (${m.percentUsed || 0}%)`);
    lines.push(`Available RAM:     ${m.availableFormatted || 'N/A'}`);
    lines.push(`Page File:         ${m.pageFileTotal || 'N/A'} (Used: ${m.pageFileUsed || 'N/A'})`);
    lines.push('Memory Modules:');

    (m.modules || []).forEach((mod, i) => {
        lines.push(`  [Slot ${i}] ${mod.deviceLocator}: ${mod.capacityFormatted} ${mod.memoryType} @ ${mod.speedMHz} MHz (${mod.manufacturer} ${mod.partNumber})`);
    });

    lines.push('');
    lines.push('[STORAGE DISKS & DRIVES]');
    (s.disks || []).forEach((d) => {
        lines.push(`  Disk ${d.index}: ${d.model} | Type: ${d.mediaType} | Bus: ${d.busType} | Size: ${d.sizeFormatted} | Status: ${d.status}`);
        if (d.smartAttributes && d.smartAttributes.length > 0) {
            lines.push('    SMART Attributes:');
            d.smartAttributes.forEach(attr => {
                lines.push(`      ID ${attr.idHex} (${attr.id}): ${attr.name.padEnd(32)} Curr: ${String(attr.current).padStart(3)} Worst: ${String(attr.worst).padStart(3)} Raw: ${String(attr.raw).padStart(8)} [${attr.status}]`);
            });
        }
    });

    lines.push('');
    lines.push('[VOLUMES / PARTITIONS]');
    (s.volumes || []).forEach((v) => {
        lines.push(`  ${v.driveLetter} (${v.volumeName || 'Local Disk'}) [${v.mediaType} - ${v.fileSystem}]: ${v.usedFormatted} used of ${v.totalFormatted} (${v.percentUsed}% used)`);
    });

    const t = data.thermals || {};
    const bat = (data.peripherals && data.peripherals.battery) || data.battery || {};

    lines.push('');
    lines.push('[THERMALS & HARDWARE SENSORS]');
    lines.push(`Sensor Source:     ${t.sensorSource || 'ACPI / Hardware Sensors'}`);
    lines.push(`CPU Package Temp:  ${t.cpuPackageTemp !== null ? t.cpuPackageTemp + ' °C' : 'N/A'}`);
    lines.push(`GPU Core Temp:     ${t.gpuTemp !== null ? t.gpuTemp + ' °C' : 'N/A'}`);
    (t.cpuCores || []).forEach(c => {
        lines.push(`  ${c.name}: ${c.tempCelsius} °C`);
    });
    (t.driveTemps || []).forEach(d => {
        lines.push(`  ${d.name}: ${d.tempCelsius} °C`);
    });

    lines.push('');
    lines.push('[BATTERY DIAGNOSTICS & HEALTH]');
    if (bat.hasBattery) {
        lines.push(`Status:            ${bat.status || 'Active'} (${bat.powerPlugged ? 'AC Connected' : 'Battery Power'})`);
        lines.push(`Current Charge:    ${bat.percent || 0}%`);
        lines.push(`Battery Health:    ${bat.healthPercent ? bat.healthPercent + '%' : 'N/A'} (${bat.healthAssessment || 'Normal'})`);
        lines.push(`Manufacturer:      ${bat.manufacturer || 'N/A'}`);
        lines.push(`Device / Model:    ${bat.deviceName || 'N/A'}`);
        lines.push(`Serial Number:     ${bat.serialNumber || 'N/A'}`);
        lines.push(`Unique ID:         ${bat.uniqueId || 'N/A'}`);
        lines.push(`Chemistry:         ${bat.chemistry || 'N/A'}`);
        lines.push(`Cycle Count:       ${bat.cycleCount !== null ? bat.cycleCount : 'N/A'}`);
        lines.push(`Design Capacity:   ${bat.designCapacity || 'N/A'}`);
        lines.push(`Full Charge Cap:   ${bat.fullChargeCapacity || 'N/A'}`);
        lines.push(`Remaining Cap:     ${bat.remainingCapacity || 'N/A'}`);
        lines.push(`Terminal Voltage:  ${bat.voltage || 'N/A'} (Design: ${bat.designVoltage || 'N/A'})`);
        lines.push(`Temperature:       ${bat.temperature || 'N/A'}`);
        lines.push(`Manufacture Date:  ${bat.manufactureDate || 'N/A'}`);
        lines.push(`First Use Date:    ${bat.firstUseDate || 'N/A'}`);
        lines.push(`Estimated Runtime: ${bat.estimatedRuntime || 'N/A'}`);
        if (bat.conservationMode) {
            lines.push(`Smart Charging / Conservation: ${bat.conservationMode.supported ? 'Supported' : 'Not Supported'}${bat.conservationMode.detectedMethod ? ' (' + bat.conservationMode.detectedMethod + ')' : ''}`);
        }
    } else {
        lines.push('No Battery Detected (Desktop AC Power Supply)');
    }

    lines.push('');
    lines.push('================================================================================');
    lines.push('END OF REPORT');
    lines.push('================================================================================');

    return lines.join('\r\n');
}

app.whenReady().then(async () => {
    // If user account is administrator, always run in administrator mode
    // If user account is standard account, always run without admin access
    const isElevated = await checkProcessElevated();
    if (!isElevated && !process.argv.includes('--no-elevate')) {
        const isAdminAccount = await checkUserIsAdminAccount();
        if (isAdminAccount) {
            relaunchElevated(() => {
                // If user cancels UAC prompt, continue as unelevated
                createWindow();
            });
            return;
        }
    }

    createWindow();

    app.on('activate', () => {
        if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
});

app.on('window-all-closed', () => {
    stopStreaming();
    if (process.platform !== 'darwin') app.quit();
});
