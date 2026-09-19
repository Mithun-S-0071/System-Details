const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('api', {
    getSystemInfo: () => ipcRenderer.invoke('get-system-info'),
    startStream: () => ipcRenderer.invoke('start-stream'),
    stopStream: () => ipcRenderer.invoke('stop-stream'),
    setStreamInterval: (interval) => ipcRenderer.invoke('set-stream-interval', interval),
    relaunchAsAdmin: () => ipcRenderer.invoke('relaunch-as-admin'),
    openExternal: (url) => ipcRenderer.invoke('open-external', url),
    exportReport: (format, data) => ipcRenderer.invoke('export-report', { format, data }),
    onLiveMetrics: (callback) => {
        const handler = (event, metrics) => callback(metrics);
        ipcRenderer.on('live-metrics', handler);
        return () => ipcRenderer.removeListener('live-metrics', handler);
    },
    onInitProgress: (callback) => {
        const handler = (event, progress) => callback(progress);
        ipcRenderer.on('init-progress', handler);
        return () => ipcRenderer.removeListener('init-progress', handler);
    }
});
