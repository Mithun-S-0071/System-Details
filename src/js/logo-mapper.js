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
        nvidia: 'logo/nvidia.svg'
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
    }
};

window.LogoMapper = LogoMapper;
