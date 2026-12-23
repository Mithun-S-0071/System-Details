/**
 * Maps hardware vendors and manufacturers to corresponding SVG logos.
 * Includes smart fallback to Intel/AMD chipsets for generic/custom systems.
 */
const LogoMapper = {
    logos: {
        lenovo: 'logo/lenovo-2.svg',
        dell: 'logo/dell.svg',
        hp: 'logo/hp.svg',
        hewlett: 'logo/hp.svg',
        asus: 'logo/asus.svg',
        asustek: 'logo/asus.svg',
        acer: 'logo/acer.svg',
        msi: 'logo/msi.svg',
        microstar: 'logo/msi.svg',
        gigabyte: 'logo/gigabyte.svg',
        asrock: 'logo/asrock.svg',
        sony: 'logo/sony.svg',
        toshiba: 'logo/toshiba.svg',
        dynabook: 'logo/dynabooklogo.svg',
        fujitsu: 'logo/fujitsu-siemens.svg',
        samsung: 'logo/samsung.svg',
        lg: 'logo/lg.svg',
        surface: 'logo/microsoft-surface.svg',
        microsoft: 'logo/microsoft-surface.svg',
        steam: 'logo/steamdeck.svg',
        valve: 'logo/steamdeck.svg',
        ibm: 'logo/ibm.svg',
        hitachi: 'logo/hitachi.svg',
        compaq: 'logo/compaq.svg',
        intel: 'logo/intel.svg',
        amd: 'logo/amd.svg',
        nvidia: 'logo/nvidia.svg',
        realtek: 'logo/realtek.svg',
        mediatek: 'logo/mediatek.svg',
        atheros: 'logo/atheros.svg',
        qualcomm: 'logo/atheros.svg',
        broadcom: 'logo/broadcom.svg'
    },

    getSystemLogo(manufacturer, model, cpuName, cpuManufacturer, moboManufacturer) {
        const text = `${manufacturer || ''} ${model || ''}`.toLowerCase();
        
        // Ignore generic placeholder strings
        const isGeneric = !manufacturer || 
                          text.includes('to be filled') || 
                          text.includes('system manufacturer') || 
                          text.includes('default string') || 
                          text.includes('generic') || 
                          text.includes('unknown') ||
                          text.includes('all series') ||
                          text.includes('standard pc');

        if (!isGeneric) {
            for (const [key, path] of Object.entries(this.logos)) {
                if (key === 'intel' || key === 'amd' || key === 'nvidia') continue;
                if (text.includes(key)) {
                    return { path, name: key.toUpperCase() };
                }
            }
        }

        // Check motherboard vendor next
        if (moboManufacturer) {
            const moboText = moboManufacturer.toLowerCase();
            for (const [key, path] of Object.entries(this.logos)) {
                if (key === 'intel' || key === 'amd' || key === 'nvidia') continue;
                if (moboText.includes(key)) {
                    return { path, name: key.toUpperCase() };
                }
            }
        }

        // Fallback to CPU brand (AMD or Intel)
        const cpuInfo = this.getCpuLogo(cpuName, cpuManufacturer);
        if (cpuInfo) {
            return cpuInfo;
        }

        // Default fallback
        return { path: this.logos.intel, name: 'INTEL' };
    },

    getCpuLogo(cpuName, manufacturer) {
        const text = `${cpuName || ''} ${manufacturer || ''}`.toLowerCase();
        if (text.includes('amd') || text.includes('ryzen') || text.includes('radeon') || text.includes('athlon') || text.includes('threadripper')) {
            return { path: this.logos.amd, name: 'AMD' };
        }
        if (text.includes('intel') || text.includes('core') || text.includes('xeon') || text.includes('celeron') || text.includes('pentium')) {
            return { path: this.logos.intel, name: 'INTEL' };
        }
        return null;
    },

    getGpuLogo(gpuName, vendor) {
        const text = `${gpuName || ''} ${vendor || ''}`.toLowerCase();
        if (text.includes('nvidia') || text.includes('geforce') || text.includes('quadro') || text.includes('rtx') || text.includes('gtx')) {
            return { path: this.logos.nvidia, name: 'NVIDIA' };
        }
        if (text.includes('amd') || text.includes('radeon') || text.includes('vega')) {
            return { path: this.logos.amd, name: 'AMD' };
        }
        if (text.includes('intel') || text.includes('iris') || text.includes('arc') || text.includes('uhd')) {
            return { path: this.logos.intel, name: 'INTEL' };
        }
        return null;
    },

    getNetworkLogo(description, manufacturer, driverProvider, pnpDeviceId) {
        const text = `${description || ''} ${manufacturer || ''} ${driverProvider || ''}`.toLowerCase();
        const pnp = (pnpDeviceId || '').toUpperCase();

        if (text.includes('realtek') || pnp.includes('VEN_10EC')) {
            return { path: this.logos.realtek, name: 'Realtek' };
        }
        if (text.includes('mediatek') || text.includes('mt79') || text.includes('mt76') || pnp.includes('VEN_14C3')) {
            return { path: this.logos.mediatek, name: 'MediaTek' };
        }
        if (text.includes('atheros') || text.includes('qualcomm') || text.includes('qca') || pnp.includes('VEN_168C') || pnp.includes('VEN_1969')) {
            return { path: this.logos.atheros, name: 'Qualcomm Atheros' };
        }
        if (text.includes('broadcom') || text.includes('bcm') || pnp.includes('VEN_14E4')) {
            return { path: this.logos.broadcom, name: 'Broadcom' };
        }
        if (text.includes('intel') || pnp.includes('VEN_8086')) {
            return { path: this.logos.intel, name: 'Intel' };
        }
        if (text.includes('amd') || text.includes('rz6') || pnp.includes('VEN_1022')) {
            return { path: this.logos.amd, name: 'AMD' };
        }
        return null;
    }
};

window.LogoMapper = LogoMapper;
