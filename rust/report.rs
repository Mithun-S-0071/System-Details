use serde_json::Value;

fn escape_html(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#039;"),
            _ => out.push(ch),
        }
    }
    out
}

fn str_field<'a>(obj: &'a Value, key: &str, default: &'a str) -> &'a str {
    obj.get(key)
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
        .unwrap_or(default)
}

fn val_str(obj: &Value, key: &str, default: &str) -> String {
    match obj.get(key) {
        Some(Value::String(s)) if !s.is_empty() => s.clone(),
        Some(Value::Number(n)) => n.to_string(),
        Some(Value::Bool(b)) => b.to_string(),
        _ => default.to_string(),
    }
}

fn num_i64(obj: &Value, key: &str, default: i64) -> i64 {
    obj.get(key).and_then(|v| v.as_i64()).unwrap_or(default)
}

fn num_f64(obj: &Value, key: &str) -> Option<f64> {
    obj.get(key).and_then(|v| v.as_f64())
}

fn bool_field(obj: &Value, key: &str) -> bool {
    obj.get(key).and_then(|v| v.as_bool()).unwrap_or(false)
}

fn empty_obj() -> Value {
    Value::Object(Default::default())
}

fn get_obj<'a>(root: &'a Value, key: &str, fallback: &'a Value) -> &'a Value {
    root.get(key).filter(|v| v.is_object()).unwrap_or(fallback)
}

fn get_arr<'a>(root: &'a Value, key: &str) -> &'a [Value] {
    root.get(key)
        .and_then(|v| v.as_array())
        .map(|v| v.as_slice())
        .unwrap_or(&[])
}

pub fn generate_html_report(data: &Value) -> String {
    let empty = empty_obj();
    let o = get_obj(data, "overview", &empty);
    let mb = get_obj(data, "motherboard", &empty);
    let b = get_obj(data, "bios", &empty);
    let c = get_obj(data, "cpu", &empty);
    let m = get_obj(data, "memory", &empty);
    let s = get_obj(data, "storage", &empty);
    let g = get_obj(data, "graphics", &empty);
    let t = get_obj(data, "thermals", &empty);
    let n = get_obj(data, "network", &empty);
    let p = get_obj(data, "peripherals", &empty);
    let bat = p
        .get("battery")
        .filter(|v| v.is_object())
        .unwrap_or_else(|| get_obj(data, "battery", &empty));
    let npu = get_obj(data, "npu", &empty);

    // Memory rows
    let mut memory_rows = String::new();
    for (i, mod_val) in get_arr(m, "modules").iter().enumerate() {
        let cap = {
            let fmt = str_field(mod_val, "capacityFormatted", "");
            if !fmt.is_empty() {
                fmt.to_string()
            } else if let Some(mb_sz) = num_f64(mod_val, "sizeMB") {
                if mb_sz >= 1024.0 {
                    format!("{:.2} GB", mb_sz / 1024.0)
                } else {
                    format!("{} MB", mb_sz)
                }
            } else {
                "N/A".to_string()
            }
        };
        let m_type = {
            let mt = str_field(mod_val, "memoryType", "");
            if !mt.is_empty() {
                mt
            } else {
                str_field(mod_val, "type", "DDR5/DDR4")
            }
        };
        let locator = {
            let dl = str_field(mod_val, "deviceLocator", "");
            if !dl.is_empty() {
                dl.to_string()
            } else {
                let sl = str_field(mod_val, "slot", "");
                if !sl.is_empty() {
                    sl.to_string()
                } else {
                    format!("DIMM {}", i)
                }
            }
        };
        let speed = match mod_val.get("speedMHz").and_then(|v| v.as_u64()) {
            Some(sp) if sp > 0 => format!("{} MT/s", sp),
            _ => "N/A".to_string(),
        };
        memory_rows.push_str(&format!(
            "<tr>
            <td><strong>Slot {} ({})</strong></td>
            <td><span class=\"badge badge-accent\">{}</span></td>
            <td><strong>{}</strong></td>
            <td>{}</td>
            <td>{}</td>
            <td><code>{}</code></td>
            <td><code>{}</code></td>
        </tr>",
            i + 1,
            escape_html(&locator),
            escape_html(m_type),
            escape_html(&cap),
            escape_html(&speed),
            escape_html(str_field(mod_val, "manufacturer", "Unknown")),
            escape_html(str_field(mod_val, "partNumber", "N/A")),
            escape_html(str_field(mod_val, "serialNumber", "N/A")),
        ));
    }
    if memory_rows.is_empty() {
        memory_rows = "<tr><td colspan=\"7\" style=\"text-align:center; color:#94a3b8;\">No individual memory modules exposed by SMBIOS</td></tr>".to_string();
    }

    // GPU cards
    let mut gpu_cards = String::new();
    let gpus = get_arr(g, "gpus");
    for (idx, gpu) in gpus.iter().enumerate() {
        let vendor = str_field(gpu, "vendor", "GPU");
        let gpu_idx = gpu.get("gpuIndex").and_then(|v| v.as_u64()).unwrap_or(idx as u64);
        let role = str_field(gpu, "role", "");
        let v_upper = vendor.to_uppercase();
        let badge_color = if v_upper.contains("NVIDIA") {
            "#10b981"
        } else if v_upper.contains("AMD") {
            "#ef4444"
        } else if v_upper.contains("INTEL") {
            "#38bdf8"
        } else {
            "#94a3b8"
        };
        let load_str = match gpu.get("load") {
            Some(v) if !v.is_null() => format!("{}%", v),
            _ => "0.0%".to_string(),
        };
        let temp_str = match gpu.get("temperature") {
            Some(v) if !v.is_null() && v.as_f64().unwrap_or(0.0) != 0.0 => format!("{} °C", v),
            _ => if role.contains("Secondary") { "N/A".to_string() } else { "Standby / Optimus".to_string() },
        };
        gpu_cards.push_str(&format!(
            "<div class=\"card subcard\">
            <div class=\"card-header\">
                <span class=\"card-title\">🎮 GPU {}: {}</span>
                <span class=\"badge\" style=\"background: rgba(255,255,255,0.06); color: {color}; border: 1px solid {color}40;\">{}</span>
            </div>
            <div class=\"spec-grid\">
                <div class=\"spec-row\"><span class=\"label\">Dedicated VRAM</span><span class=\"val\"><strong>{}</strong></span></div>
                <div class=\"spec-row\"><span class=\"label\">Active Engine Load</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Core Temperature</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Driver Version</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Display Output</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Refresh Rate</span><span class=\"val\">{}</span></div>
            </div>
        </div>",
            gpu_idx,
            escape_html(str_field(gpu, "name", "")),
            escape_html(if role.contains("Secondary") { "Secondary / Virtual" } else { vendor }),
            escape_html(str_field(gpu, "vramFormatted", "Dynamic")),
            escape_html(&load_str),
            escape_html(&temp_str),
            escape_html(str_field(gpu, "driverVersion", "N/A")),
            escape_html(str_field(gpu, "resolution", "N/A")),
            escape_html(str_field(gpu, "refreshRate", "N/A")),
            color = badge_color
        ));
    }
    if gpu_cards.is_empty() {
        gpu_cards = "<div style=\"color:#94a3b8;\">No display adapters found</div>".to_string();
    }

    // Fan cards
    let mut fan_cards = String::new();
    for f in get_arr(t, "fanSpeeds") {
        let rpm_val = f.get("rpm");
        let is_num = rpm_val.map(|v| v.is_number()).unwrap_or(false);
        let rpm_display = if let Some(n_val) = rpm_val.and_then(|v| v.as_f64()) {
            let unit = str_field(f, "unit", "RPM");
            format!("{} {}", n_val, unit)
        } else {
            rpm_val
                .and_then(|v| v.as_str())
                .unwrap_or("N/A")
                .to_string()
        };
        let src = str_field(f, "source", "");
        let src_html = if !src.is_empty() {
            format!(
                "<div style=\"font-size: 0.75rem; color: #94a3b8; margin-top: 4px;\">{}</div>",
                escape_html(src)
            )
        } else {
            String::new()
        };
        fan_cards.push_str(&format!(
            "<div class=\"metric-box\">
            <div class=\"metric-label\">🌀 {}</div>
            <div class=\"metric-val\" style=\"color: #38bdf8; font-size: {};\">{}</div>
            {}
        </div>",
            escape_html(str_field(f, "name", "Fan")),
            if is_num { "1.3rem" } else { "1.0rem" },
            escape_html(&rpm_display),
            src_html
        ));
    }
    if fan_cards.is_empty() {
        fan_cards = "<div style=\"grid-column: 1 / -1; color: #94a3b8; font-size: 0.9rem; padding: 8px;\">Standard ACPI Cooling Policy Active (Fan tachometers managed by Embedded Controller firmware)</div>".to_string();
    }

    // Disk rows
    let mut disk_rows = String::new();
    for d in get_arr(s, "disks") {
        let is_ssd = str_field(d, "mediaType", "").eq_ignore_ascii_case("SSD");
        let health_display = if is_ssd {
            if let Some(hp) = d.get("ssdHealthPercent").and_then(|v| v.as_f64()) {
                let wear = d
                    .get("ssdWearPercent")
                    .and_then(|v| v.as_f64())
                    .unwrap_or(0.0);
                format!("{}% ({}% wear)", hp, wear)
            } else {
                str_field(d, "health", "N/A").to_string()
            }
        } else {
            str_field(d, "health", "Unknown").to_string()
        };

        let endurance_or_reallocated = if is_ssd {
            let fmt = str_field(d, "tbwFormatted", "N/A");
            if fmt != "N/A" {
                fmt.to_string()
            } else if let Some(v) = num_f64(d, "tbwVal") {
                format!("{:.2} TBW", v)
            } else {
                "N/A".to_string()
            }
        } else {
            format!(
                "Reallocated: {}",
                str_field(d, "reallocatedSectorsFormatted", "N/A")
            )
        };
        let linked_speed = str_field(d, "linkedSpeed", "N/A");
        let poh = {
            let fmt = str_field(d, "powerOnTimeFormatted", "N/A");
            if fmt != "N/A" {
                fmt.to_string()
            } else if let Some(h) = d.get("powerOnHours").and_then(|v| v.as_u64()) {
                format!("{} Hours", h)
            } else {
                "N/A".to_string()
            }
        };
        let cycles = {
            let fmt = str_field(d, "powerCyclesFormatted", "N/A");
            if fmt != "N/A" {
                fmt.to_string()
            } else if let Some(cyc) = d.get("powerCycleCount").and_then(|v| v.as_u64()) {
                format!("{} Cycles", cyc)
            } else {
                "N/A".to_string()
            }
        };
        let status = str_field(d, "status", "OK");
        let status_cls = if status == "OK" { "badge-ok" } else { "badge-warn" };
        let health_cls = if health_display.eq_ignore_ascii_case("Bad") {
            "badge-warn"
        } else if health_display.eq_ignore_ascii_case("Caution") {
            "badge-warn"
        } else {
            "badge-ok"
        };

        disk_rows.push_str(&format!(
            "<tr>
            <td><strong>Disk {}</strong></td>
            <td>{}</td>
            <td><span class=\"badge badge-accent\">{} • {}</span></td>
            <td>{}</td>
            <td><strong>{}</strong></td>
            <td><span class=\"badge {}\">{}</span></td>
            <td><span style=\"color: #38bdf8; font-weight: 600;\">{}</span></td>
            <td>{}</td>
            <td>{}</td>
            <td><span class=\"badge {}\">{}</span></td>
        </tr>",
            val_str(d, "index", "0"),
            escape_html(str_field(d, "model", "")),
            escape_html(str_field(d, "mediaType", "Disk")),
            escape_html(str_field(d, "busType", "Internal")),
            escape_html(linked_speed),
            escape_html(str_field(d, "sizeFormatted", "N/A")),
            health_cls,
            escape_html(&health_display),
            escape_html(&endurance_or_reallocated),
            escape_html(&poh),
            escape_html(&cycles),
            status_cls,
            escape_html(status),
        ));
    }

    // Volume rows
    let mut vol_rows = String::new();
    for v in get_arr(s, "volumes") {
        let pct = num_f64(v, "percentUsed").unwrap_or(0.0);
        vol_rows.push_str(&format!(
            "<tr>
            <td><strong>{}</strong> ({})</td>
            <td>{}</td>
            <td>{} / {}</td>
            <td>{}</td>
            <td>
                <div class=\"progress-bar\"><div class=\"progress-fill\" style=\"width: {}%;\"></div></div>
                <span style=\"font-size: 0.8rem; color: #94a3b8;\">{}%</span>
            </td>
        </tr>",
            escape_html(str_field(v, "driveLetter", "")),
            escape_html(str_field(v, "volumeName", "Volume")),
            escape_html(str_field(v, "fileSystem", "NTFS")),
            escape_html(str_field(v, "usedFormatted", "")),
            escape_html(str_field(v, "totalFormatted", "")),
            escape_html(str_field(v, "freeFormatted", "")),
            pct,
            pct
        ));
    }

    let tpm_str = if let Some(tpm) = b.get("tpm").filter(|v| v.is_object()) {
        format!(
            "{} ({})",
            str_field(tpm, "version", ""),
            str_field(tpm, "status", "")
        )
    } else {
        "Not Detected".to_string()
    };

    let npu_html = if bool_field(npu, "hasNpu") {
        format!(
            "<div class=\"card\" style=\"margin-bottom: 20px;\">
        <div class=\"card-header\">
            <span class=\"card-title\">🧠 Neural Processing Unit (NPU / AI Acceleration)</span>
            <span class=\"badge badge-ok\">{}</span>
        </div>
        <div class=\"spec-grid\" style=\"grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px;\">
            <div class=\"spec-row\"><span class=\"label\">Hardware Device</span><span class=\"val\"><strong>{}</strong></span></div>
            <div class=\"spec-row\"><span class=\"label\">Manufacturer</span><span class=\"val\">{}</span></div>
            <div class=\"spec-row\"><span class=\"label\">Architecture & TOPS</span><span class=\"val\"><strong style=\"color: var(--accent-cyan);\">{}</strong></span></div>
            <div class=\"spec-row\"><span class=\"label\">Framework Acceleration</span><span class=\"val\">{}</span></div>
            <div class=\"spec-row\"><span class=\"label\">Driver & Status</span><span class=\"val\">{} • <span class=\"badge badge-ok\">{}</span></span></div>
        </div>
    </div>",
            escape_html(str_field(npu, "architecture", "AI Accelerator")),
            escape_html(str_field(npu, "name", "Dedicated NPU")),
            escape_html(str_field(npu, "manufacturer", "OEM")),
            escape_html(str_field(npu, "architecture", "NPU Accelerator")),
            escape_html(str_field(npu, "computeCapability", "DirectML / ONNX")),
            escape_html(str_field(npu, "driverVersion", "Active")),
            escape_html(str_field(npu, "status", "OK")),
        )
    } else {
        String::new()
    };

    let cpu_temp_str = match t.get("cpuPackageTemp").and_then(|v| v.as_f64()) {
        Some(temp) => format!("{} °C", temp),
        None => "Standby".to_string(),
    };

    let virt_html = if bool_field(c, "virtualizationFirmwareEnabled") {
        "<span class=\"badge badge-ok\">Enabled in Firmware</span>"
    } else {
        "<span class=\"badge badge-warn\">Disabled</span>"
    };

    let has_battery = bool_field(bat, "hasBattery");
    let bat_health_pct = num_f64(bat, "healthPercent");
    let bat_badge_cls = if bat_health_pct.map(|v| v >= 80.0).unwrap_or(false) {
        "badge-ok"
    } else {
        "badge-accent"
    };
    let bat_badge_txt = if has_battery {
        format!(
            "Health: {}%",
            bat_health_pct.map(|v| v.to_string()).unwrap_or_else(|| "100".to_string())
        )
    } else {
        "AC Connected".to_string()
    };

    let bat_body = if has_battery {
        let cm = get_obj(bat, "conservationMode", &empty);
        let cm_html = if bool_field(cm, "supported") {
            format!(
                "<span class=\"badge badge-ok\">Supported ({})</span>",
                escape_html(str_field(cm, "featureName", "Conservation Mode"))
            )
        } else {
            "<span class=\"badge badge-accent\">Standard ACPI</span>".to_string()
        };
        let cycle_display = {
            let disp = str_field(bat, "cycleCountDisplay", "");
            if !disp.is_empty() {
                disp.to_string()
            } else {
                val_str(bat, "cycleCount", "N/A")
            }
        };
        format!(
            "<div class=\"metrics-row\" style=\"margin-bottom: 12px;\">
                <div class=\"metric-box\"><div class=\"metric-label\">State of Charge</div><div class=\"metric-val\" style=\"color: #10b981;\">{}%</div></div>
                <div class=\"metric-box\"><div class=\"metric-label\">Health Percentage</div><div class=\"metric-val\" style=\"color: #38bdf8;\">{}%</div></div>
                <div class=\"metric-box\"><div class=\"metric-label\">Cycle Count</div><div class=\"metric-val\" style=\"font-size: 1.05rem;\">{}</div></div>
            </div>
            <div class=\"spec-grid\">
                <div class=\"spec-row\"><span class=\"label\">Operational Status</span><span class=\"val\">{} ({})</span></div>
                <div class=\"spec-row\"><span class=\"label\">Power Rate (Charge/Drain)</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Design Capacity</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Full Charge Capacity</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Remaining Capacity</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Battery Health Assessment</span><span class=\"val\"><strong>{}</strong></span></div>
                <div class=\"spec-row\"><span class=\"label\">Manufacturer / Device</span><span class=\"val\">{} ({})</span></div>
                <div class=\"spec-row\"><span class=\"label\">Battery Serial Number</span><span class=\"val\"><code>{}</code></span></div>
                <div class=\"spec-row\"><span class=\"label\">Chemistry / Voltage</span><span class=\"val\">{} • {} (Design: {})</span></div>
                <div class=\"spec-row\"><span class=\"label\">Battery Temperature</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">OS Active Runtime Est.</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Total Energy Discharged</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Manufacture Date / First Use</span><span class=\"val\">{} / {}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Smart Charging / Threshold</span><span class=\"val\">{}</span></div>
            </div>",
            val_str(bat, "percent", "0"),
            val_str(bat, "healthPercent", "100"),
            escape_html(&cycle_display),
            escape_html(str_field(bat, "status", "Active")),
            if bool_field(bat, "powerPlugged") { "AC Connected" } else { "Battery" },
            escape_html(str_field(bat, "powerRateFormatted", "N/A")),
            escape_html(str_field(bat, "designCapacity", "N/A")),
            escape_html(str_field(bat, "fullChargeCapacity", "N/A")),
            escape_html(str_field(bat, "remainingCapacity", "N/A")),
            escape_html(str_field(bat, "healthAssessment", "Normal")),
            escape_html(str_field(bat, "manufacturer", "OEM")),
            escape_html(str_field(bat, "deviceName", "Battery")),
            escape_html(str_field(bat, "serialNumber", "N/A")),
            escape_html(str_field(bat, "chemistry", "Li-ion")),
            escape_html(str_field(bat, "voltage", "N/A")),
            escape_html(str_field(bat, "designVoltage", "N/A")),
            escape_html(str_field(bat, "temperature", "N/A")),
            escape_html(str_field(bat, "activeRuntimeEstimate", "N/A")),
            escape_html(str_field(bat, "totalEnergyDischargedFormatted", "N/A")),
            escape_html(str_field(bat, "manufactureDate", "N/A")),
            escape_html(str_field(bat, "firstUseDate", "N/A")),
            cm_html
        )
    } else {
        "<div style=\"color: #94a3b8; padding: 12px;\">Desktop AC Power Supply detected (No rechargeable battery present)</div>".to_string()
    };

    let bt = get_obj(p, "bluetooth", &empty);
    let bt_adapters = get_arr(bt, "adapters");
    let bt_html = if !bt_adapters.is_empty() {
        let mut cards = String::new();
        for ad in bt_adapters {
            let feats: Vec<String> = get_arr(ad, "features")
                .iter()
                .filter_map(|v| v.as_str().map(escape_html))
                .collect();
            let profs: Vec<String> = get_arr(ad, "profiles")
                .iter()
                .filter_map(|v| v.as_str().map(escape_html))
                .collect();
            let feat_row = if !feats.is_empty() {
                format!("<div class=\"spec-row\"><span class=\"label\">Supported Features</span><span class=\"val\">{}</span></div>", feats.join(", "))
            } else {
                String::new()
            };
            let prof_row = if !profs.is_empty() {
                format!("<div class=\"spec-row\"><span class=\"label\">Supported Profiles</span><span class=\"val\">{}</span></div>", profs.join(", "))
            } else {
                String::new()
            };
            cards.push_str(&format!(
                "<div class=\"spec-grid\" style=\"margin-bottom: 12px;\">
                    <div class=\"spec-row\"><span class=\"label\">Adapter</span><span class=\"val\"><strong>{}</strong></span></div>
                    <div class=\"spec-row\"><span class=\"label\">Bluetooth Version</span><span class=\"val\"><strong>{}</strong></span></div>
                    <div class=\"spec-row\"><span class=\"label\">Manufacturer</span><span class=\"val\">{}</span></div>
                    <div class=\"spec-row\"><span class=\"label\">LMP / HCI Version</span><span class=\"val\">LMP {} • HCI {}</span></div>
                    <div class=\"spec-row\"><span class=\"label\">MAC Address</span><span class=\"val\"><code>{}</code></span></div>
                    <div class=\"spec-row\"><span class=\"label\">Driver Version</span><span class=\"val\">{}</span></div>
                    {}{}
                </div>",
                escape_html(str_field(ad, "name", "Bluetooth Adapter")),
                escape_html(str_field(ad, "bluetoothVersion", "N/A")),
                escape_html(str_field(ad, "manufacturer", "Unknown")),
                escape_html(str_field(ad, "lmpVersion", "N/A")),
                escape_html(str_field(ad, "hciVersion", "N/A")),
                escape_html(str_field(ad, "macAddress", "N/A")),
                escape_html(str_field(ad, "driverVersion", "N/A")),
                feat_row,
                prof_row
            ));
        }
        format!(
            "<div class=\"card\" style=\"margin-bottom: 20px;\">
                <div class=\"card-header\">
                    <span class=\"card-title\">📶 Bluetooth Radio & Specifications</span>
                    <span class=\"badge badge-ok\">{}</span>
                </div>
                {}
            </div>",
            escape_html(str_field(&bt_adapters[0], "bluetoothVersion", "Detected")),
            cards
        )
    } else {
        String::new()
    };

    let wifi = n.get("wifi").filter(|v| v.is_object());
    let wifi_connected = wifi.map(|w| bool_field(w, "connected")).unwrap_or(false);
    let wifi_html = if let Some(w) = wifi {
        let speed_str = match w.get("speedMbps").and_then(|v| v.as_u64()) {
            Some(sp) if sp > 0 => format!("{} Mbps", sp),
            _ => "Active".to_string(),
        };
        let sup_proto = str_field(w, "supportedProtocols", "");
        let sup_bands = str_field(w, "supportedBandwidths", "");
        let extra_wifi = format!(
            "{}{}",
            if !sup_proto.is_empty() {
                format!("<div class=\"spec-row\"><span class=\"label\">Supported Protocols</span><span class=\"val\">{}</span></div>", escape_html(sup_proto))
            } else { String::new() },
            if !sup_bands.is_empty() {
                format!("<div class=\"spec-row\"><span class=\"label\">Supported Bands</span><span class=\"val\">{}</span></div>", escape_html(sup_bands))
            } else { String::new() }
        );
        format!(
            "<div class=\"metrics-row\" style=\"margin-bottom: 12px;\">
                <div class=\"metric-box\"><div class=\"metric-label\">Wi-Fi Transferred</div><div class=\"metric-val\" style=\"color: #38bdf8;\">{}</div></div>
                <div class=\"metric-box\"><div class=\"metric-label\">Downloaded (Recv)</div><div class=\"metric-val\" style=\"color: #10b981;\">{}</div></div>
                <div class=\"metric-box\"><div class=\"metric-label\">Uploaded (Sent)</div><div class=\"metric-val\" style=\"color: #a855f7;\">{}</div></div>
            </div>
            <div class=\"spec-grid\">
                <div class=\"spec-row\"><span class=\"label\">Interface Name</span><span class=\"val\"><strong>{}</strong></span></div>
                <div class=\"spec-row\"><span class=\"label\">Protocol</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Security Type</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Current Bandwidth</span><span class=\"val\">{}</span></div>
                <div class=\"spec-row\"><span class=\"label\">Link Speed</span><span class=\"val\">{}</span></div>
                {}
            </div>",
            escape_html(str_field(w, "totalFormatted", "--")),
            escape_html(str_field(w, "recvFormatted", "--")),
            escape_html(str_field(w, "sentFormatted", "--")),
            escape_html(str_field(w, "interface", "Wi-Fi")),
            escape_html(str_field(w, "protocol", "N/A")),
            escape_html(str_field(w, "securityType", "N/A")),
            escape_html(str_field(w, "currentBandwidth", "N/A")),
            escape_html(&speed_str),
            extra_wifi,
        )
    } else {
        String::new()
    };

    let mut nic_rows = String::new();
    for nic in get_arr(n, "interfaces") {
        let ctrl_spd = str_field(nic, "controllerMaxSpeed", "");
        let link_spd = str_field(nic, "currentLinkSpeed", "");
        let spd_extra = if !ctrl_spd.is_empty() || !link_spd.is_empty() {
            format!(
                " • Max: {} • Link: {}",
                if ctrl_spd.is_empty() { "N/A" } else { ctrl_spd },
                if link_spd.is_empty() { "N/A" } else { link_spd }
            )
        } else {
            String::new()
        };
        nic_rows.push_str(&format!(
            "<div class=\"spec-row\"><span class=\"label\">{}</span><span class=\"val\"><code>{}</code> ({}){}</span></div>",
            escape_html(str_field(nic, "description", "")),
            escape_html(str_field(nic, "ipv4", "")),
            escape_html(str_field(nic, "macAddress", "")),
            escape_html(&spd_extra),
        ));
    }

    let sb = str_field(b, "secureBoot", "Disabled");
    let sb_cls = if sb == "Enabled" { "badge-ok" } else { "badge-warn" };
    let mod_len = get_arr(m, "modules").len();

    format!(
        r#"<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Hardware Intelligence & Diagnostics Report - {comp_name}</title>
    <style>
        :root {{
            --bg-body: #07090e;
            --bg-card: #0f141f;
            --bg-card-sub: #161c2b;
            --border: rgba(255, 255, 255, 0.08);
            --text: #f1f5f9;
            --text-muted: #94a3b8;
            --accent-cyan: #38bdf8;
            --accent-emerald: #10b981;
            --accent-indigo: #6366f1;
            --accent-amber: #f59e0b;
            --accent-rose: #f43f5e;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background-color: var(--bg-body);
            color: var(--text);
            line-height: 1.5;
            padding: 30px 20px;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{
            background: linear-gradient(135deg, #111827 0%, #1e293b 100%);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 24px 30px;
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
        }}
        .header-title h1 {{ font-size: 1.6rem; font-weight: 700; color: #fff; margin-bottom: 4px; }}
        .header-title p {{ font-size: 0.95rem; color: var(--accent-cyan); }}
        .header-meta {{ text-align: right; }}
        .header-meta .publisher {{ display: inline-block; padding: 4px 12px; background: rgba(56, 189, 248, 0.15); border: 1px solid rgba(56, 189, 248, 0.3); border-radius: 20px; font-size: 0.85rem; font-weight: 600; color: var(--accent-cyan); margin-bottom: 6px; }}
        .header-meta .timestamp {{ font-size: 0.8rem; color: var(--text-muted); }}
        .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 20px; margin-bottom: 20px; }}
        .card {{
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 4px 12px rgba(0,0,0,0.3);
        }}
        .card-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; border-bottom: 1px solid var(--border); padding-bottom: 12px; }}
        .card-title {{ font-size: 1.1rem; font-weight: 600; color: #fff; display: flex; align-items: center; gap: 8px; }}
        .spec-grid {{ display: grid; grid-template-columns: 1fr; gap: 8px; }}
        .spec-row {{ display: flex; justify-content: space-between; align-items: center; padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.03); font-size: 0.9rem; }}
        .spec-row:last-child {{ border-bottom: none; }}
        .label {{ color: var(--text-muted); }}
        .val {{ color: #f8fafc; text-align: right; }}
        .badge {{ display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.8rem; font-weight: 600; }}
        .badge-ok {{ background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.3); }}
        .badge-warn {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.3); }}
        .badge-accent {{ background: rgba(56, 189, 248, 0.15); color: #38bdf8; border: 1px solid rgba(56, 189, 248, 0.3); }}
        table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; margin-top: 8px; }}
        th {{ background: rgba(255,255,255,0.03); color: var(--text-muted); text-align: left; padding: 10px; font-weight: 600; border-bottom: 1px solid var(--border); }}
        td {{ padding: 10px; border-bottom: 1px solid rgba(255,255,255,0.04); color: var(--text); }}
        tr:hover td {{ background: rgba(255,255,255,0.02); }}
        .subcard {{ background: var(--bg-card-sub); margin-bottom: 12px; }}
        .metrics-row {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-top: 10px; }}
        .metric-box {{ background: var(--bg-card-sub); border: 1px solid var(--border); border-radius: 8px; padding: 12px; text-align: center; }}
        .metric-label {{ font-size: 0.75rem; text-transform: uppercase; color: var(--text-muted); margin-bottom: 4px; }}
        .metric-val {{ font-size: 1.3rem; font-weight: 700; color: #fff; }}
        .progress-bar {{ width: 100px; height: 6px; background: rgba(255,255,255,0.1); border-radius: 3px; display: inline-block; vertical-align: middle; margin-right: 6px; overflow: hidden; }}
        .progress-fill {{ height: 100%; background: linear-gradient(90deg, #38bdf8, #10b981); }}
        code {{ font-family: Consolas, Monaco, monospace; color: #cbd5e1; font-size: 0.85rem; }}
        .footer {{ text-align: center; padding: 24px 0; color: var(--text-muted); font-size: 0.85rem; border-top: 1px solid var(--border); margin-top: 24px; }}
        @media print {{
            body {{ background: #fff; color: #000; }}
            .card {{ background: #fff; border: 1px solid #ccc; box-shadow: none; }}
            .header {{ background: #f8fafc; border: 1px solid #ccc; }}
            .header-title h1, .card-title, .metric-val {{ color: #000; }}
            .subcard, .metric-box {{ background: #f8fafc; }}
        }}
    </style>
</head>
<body>
<div class="container">
    <div class="header">
        <div class="header-title">
            <h1>{mfg} {model}</h1>
            <p>{os_name} ({os_arch}) • {cpu_name}</p>
        </div>
        <div class="header-meta">
            <span class="publisher">🛡️ Publisher: Mithun-S-0071</span>
            <div class="timestamp">Generated: {timestamp}</div>
        </div>
    </div>

    <div class="grid">
        <div class="card">
            <div class="card-header">
                <span class="card-title">🖥️ System Overview</span>
                <span class="badge badge-accent">{boot_mode}</span>
            </div>
            <div class="spec-grid">
                <div class="spec-row"><span class="label">Computer Name</span><span class="val"><strong>{comp_name}</strong></span></div>
                <div class="spec-row"><span class="label">Operating System</span><span class="val">{os_name}</span></div>
                <div class="spec-row"><span class="label">Version / Build</span><span class="val">{os_ver} (Build {os_build})</span></div>
                <div class="spec-row"><span class="label">Install Date</span><span class="val">{install_date}</span></div>
                <div class="spec-row"><span class="label">System Uptime</span><span class="val">{uptime}</span></div>
                <div class="spec-row"><span class="label">System SKU</span><span class="val">{sys_sku}</span></div>
            </div>
        </div>

        <div class="card">
            <div class="card-header">
                <span class="card-title">⚙️ Motherboard & Security</span>
                <span class="badge {sb_cls}">Secure Boot: {sb}</span>
            </div>
            <div class="spec-grid">
                <div class="spec-row"><span class="label">Motherboard</span><span class="val"><strong>{mb_mfg} {mb_prod}</strong></span></div>
                <div class="spec-row"><span class="label">Motherboard Serial</span><span class="val"><code><strong>{mb_serial}</strong></code></span></div>
                <div class="spec-row"><span class="label">Chipset / SoC</span><span class="val">{mb_chipset}</span></div>
                <div class="spec-row"><span class="label">BIOS Vendor / Version</span><span class="val">{bios_vendor} {bios_ver}</span></div>
                <div class="spec-row"><span class="label">BIOS Release Date</span><span class="val">{bios_date}</span></div>
                <div class="spec-row"><span class="label">TPM Security Chip</span><span class="val">{tpm_str}</span></div>
            </div>
        </div>
    </div>

    <div class="card" style="margin-bottom: 20px;">
        <div class="card-header">
            <span class="card-title">⚡ Processor (CPU) Architecture</span>
            <span class="badge badge-accent">Code Name: {cpu_codename}</span>
        </div>
        <div class="metrics-row" style="margin-bottom: 16px;">
            <div class="metric-box"><div class="metric-label">Cores / Threads</div><div class="metric-val">{cores}C / {threads}T</div></div>
            <div class="metric-box"><div class="metric-label">Base Clock</div><div class="metric-val">{base_clk} <span style="font-size: 0.8rem; color:#94a3b8;">MHz</span></div></div>
            <div class="metric-box"><div class="metric-label">Max Boost Clock</div><div class="metric-val">{max_clk} <span style="font-size: 0.8rem; color:#94a3b8;">MHz</span></div></div>
            <div class="metric-box"><div class="metric-label">CPU Package Temp</div><div class="metric-val" style="color: #38bdf8;">{cpu_temp_str}</div></div>
            <div class="metric-box"><div class="metric-label">Active CPU Load</div><div class="metric-val" style="color: #10b981;">{cpu_util}%</div></div>
        </div>
        <div class="spec-grid" style="grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px;">
            <div class="spec-row"><span class="label">Processor Name</span><span class="val"><strong>{cpu_name}</strong></span></div>
            <div class="spec-row"><span class="label">Microarchitecture Code Name</span><span class="val"><strong style="color: var(--accent-cyan);">{cpu_codename}</strong></span></div>
            <div class="spec-row"><span class="label">Socket Designation</span><span class="val">{cpu_socket}</span></div>
            <div class="spec-row"><span class="label">L2 Cache / L3 Cache</span><span class="val">{l2} KB / {l3} KB</span></div>
            <div class="spec-row"><span class="label">Hardware Virtualization</span><span class="val">{virt_html}</span></div>
        </div>
    </div>

    {npu_html}

    <div class="card" style="margin-bottom: 20px;">
        <div class="card-header">
            <span class="card-title">🎮 Graphics Accelerators & Displays</span>
            <span class="badge badge-accent">{gpu_count} GPU Adapter(s) Detected</span>
        </div>
        <div class="grid" style="margin-bottom: 0;">
            {gpu_cards}
        </div>
    </div>

    <div class="card" style="margin-bottom: 20px;">
        <div class="card-header">
            <span class="card-title">🌀 Thermals & Active Cooling Fans</span>
            <span class="badge badge-accent">{sensor_src}</span>
        </div>
        <div class="metrics-row">
            {fan_cards}
        </div>
    </div>

    <div class="card" style="margin-bottom: 20px;">
        <div class="card-header">
            <span class="card-title">🧩 Physical Memory (RAM)</span>
            <span class="badge badge-accent">{ram_total} Total ({ram_form})</span>
        </div>
        <div class="metrics-row" style="margin-bottom: 14px;">
            <div class="metric-box"><div class="metric-label">Total Installed</div><div class="metric-val">{ram_total}</div></div>
            <div class="metric-box"><div class="metric-label">In Use</div><div class="metric-val" style="color: #38bdf8;">{ram_used} ({ram_pct}%)</div></div>
            <div class="metric-box"><div class="metric-label">Available Free</div><div class="metric-val" style="color: #10b981;">{ram_avail}</div></div>
            <div class="metric-box"><div class="metric-label">Slots Populated</div><div class="metric-val">{used_slots} / {total_slots}</div></div>
        </div>
        <table>
            <thead>
                <tr>
                    <th>Slot / Locator</th>
                    <th>Memory Generation</th>
                    <th>Capacity</th>
                    <th>Configured Speed</th>
                    <th>Manufacturer</th>
                    <th>Part Number</th>
                    <th>Serial Number</th>
                </tr>
            </thead>
            <tbody>
                {memory_rows}
            </tbody>
        </table>
    </div>

    <div class="card" style="margin-bottom: 20px;">
        <div class="card-header">
            <span class="card-title">💽 Storage Drives & Partitions</span>
        </div>
        <table>
            <thead>
                <tr>
                    <th>Disk</th>
                    <th>Model Name</th>
                    <th>Type / Bus</th>
                    <th>Link Speed</th>
                    <th>Capacity</th>
                    <th>Health</th>
                    <th>TBW / Reallocated</th>
                    <th>Power-On Time</th>
                    <th>Power Cycles</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                {disk_rows}
            </tbody>
        </table>
        <div style="margin-top: 16px;">
            <div class="label" style="margin-bottom: 8px; font-weight: 600;">Logical Volumes:</div>
            <table>
                <thead>
                    <tr>
                        <th>Drive / Volume</th>
                        <th>File System</th>
                        <th>Used / Total</th>
                        <th>Free Space</th>
                        <th>Usage</th>
                    </tr>
                </thead>
                <tbody>
                    {vol_rows}
                </tbody>
            </table>
        </div>
    </div>

    <div class="grid">
        <div class="card">
            <div class="card-header">
                <span class="card-title">🔋 Battery Health & Power</span>
                <span class="badge {bat_badge_cls}">{bat_badge_txt}</span>
            </div>
            {bat_body}
        </div>

        <div class="card">
            <div class="card-header">
                <span class="card-title">📡 Network & Wi-Fi Telemetry</span>
                <span class="badge badge-ok">{wifi_status}</span>
            </div>
            {wifi_html}
            <div style="margin-top: 10px;">
                {nic_rows}
            </div>
        </div>
    </div>

    {bt_html}

    <div class="footer">
        Hardware Intelligence & System Diagnostics • Generated for {comp_name} • Publisher: <strong>Mithun-S-0071</strong>
    </div>
</div>
</body>
</html>"#,
        comp_name = escape_html(str_field(o, "computerName", "System")),
        mfg = escape_html(str_field(o, "manufacturer", "System")),
        model = escape_html(str_field(o, "model", "")),
        os_name = escape_html(str_field(o, "osName", "Windows")),
        os_arch = escape_html(str_field(o, "osArchitecture", "x64")),
        cpu_name = escape_html(str_field(c, "name", "Processor")),
        timestamp = escape_html(str_field(data, "timestamp", "")),
        boot_mode = escape_html(str_field(b, "bootMode", "UEFI")),
        os_ver = escape_html(str_field(o, "osVersion", "")),
        os_build = escape_html(str_field(o, "osBuild", "")),
        install_date = escape_html(str_field(o, "installDate", "--")),
        uptime = escape_html(str_field(o, "uptime", "--")),
        sys_sku = escape_html(str_field(o, "systemSKU", "N/A")),
        sb_cls = sb_cls,
        sb = escape_html(sb),
        mb_mfg = escape_html(str_field(mb, "manufacturer", "")),
        mb_prod = escape_html(str_field(mb, "product", "")),
        mb_serial = escape_html(str_field(mb, "serialNumber", "N/A")),
        mb_chipset = escape_html(str_field(mb, "chipset", "Integrated SoC")),
        bios_vendor = escape_html(str_field(b, "vendor", "")),
        bios_ver = escape_html(str_field(b, "version", "")),
        bios_date = escape_html(str_field(b, "releaseDate", "--")),
        tpm_str = escape_html(&tpm_str),
        cpu_codename = escape_html(str_field(c, "codeName", "Standard")),
        cores = num_i64(c, "physicalCores", 0),
        threads = num_i64(c, "logicalThreads", 0),
        base_clk = num_i64(c, "baseClockMHz", 0),
        max_clk = num_i64(c, "maxClockMHz", 0),
        cpu_temp_str = escape_html(&cpu_temp_str),
        cpu_util = val_str(c, "overallUtilization", "0"),
        cpu_socket = escape_html(str_field(c, "socket", "Integrated BGA")),
        l2 = num_i64(c, "l2CacheKB", 0),
        l3 = num_i64(c, "l3CacheKB", 0),
        virt_html = virt_html,
        npu_html = npu_html,
        gpu_count = gpus.len(),
        gpu_cards = gpu_cards,
        sensor_src = escape_html(str_field(t, "sensorSource", "Hardware Telemetry")),
        fan_cards = fan_cards,
        ram_total = escape_html(str_field(m, "totalFormatted", "--")),
        ram_form = escape_html(str_field(m, "formFactor", "SO-DIMM")),
        ram_used = escape_html(str_field(m, "usedFormatted", "--")),
        ram_pct = val_str(m, "percentUsed", "0"),
        ram_avail = escape_html(str_field(m, "availableFormatted", "--")),
        used_slots = m.get("usedSlots").and_then(|v| v.as_u64()).unwrap_or(mod_len as u64),
        total_slots = m.get("totalSlots").and_then(|v| v.as_u64()).unwrap_or(2),
        memory_rows = memory_rows,
        disk_rows = if disk_rows.is_empty() {
            "<tr><td colspan=\"10\">No storage disks detected</td></tr>".to_string()
        } else {
            disk_rows
        },
        vol_rows = if vol_rows.is_empty() {
            "<tr><td colspan=\"5\">No volumes detected</td></tr>".to_string()
        } else {
            vol_rows
        },
        bat_badge_cls = bat_badge_cls,
        bat_badge_txt = escape_html(&bat_badge_txt),
        bat_body = bat_body,
        wifi_status = if wifi_connected { "Wi-Fi Connected" } else { "Network Active" },
        wifi_html = wifi_html,
        nic_rows = nic_rows,
        bt_html = bt_html,
    )
}

pub fn generate_text_report(data: &Value) -> String {
    let empty = empty_obj();
    let o = get_obj(data, "overview", &empty);
    let mb = get_obj(data, "motherboard", &empty);
    let b = get_obj(data, "bios", &empty);
    let c = get_obj(data, "cpu", &empty);
    let m = get_obj(data, "memory", &empty);
    let s = get_obj(data, "storage", &empty);
    let t = get_obj(data, "thermals", &empty);
    let p = get_obj(data, "peripherals", &empty);
    let bat = p
        .get("battery")
        .filter(|v| v.is_object())
        .unwrap_or_else(|| get_obj(data, "battery", &empty));
    let npu = get_obj(data, "npu", &empty);

    let mut lines: Vec<String> = vec![
        "================================================================================".into(),
        "SYSTEM HARDWARE & DIAGNOSTIC REPORT".into(),
        "Publisher: Mithun-S-0071".into(),
        format!("Generated: {}", str_field(data, "timestamp", "")),
        "================================================================================".into(),
        "".into(),
        "[SYSTEM OVERVIEW]".into(),
        format!("Computer Name:     {}", str_field(o, "computerName", "N/A")),
        format!("OS Name:           {}", str_field(o, "osName", "N/A")),
        format!("OS Version/Build:  {} (Build {})", str_field(o, "osVersion", ""), str_field(o, "osBuild", "")),
        format!("Architecture:      {}", str_field(o, "osArchitecture", "N/A")),
        format!("Manufacturer:      {}", str_field(o, "manufacturer", "N/A")),
        format!("Model:             {}", str_field(o, "model", "N/A")),
        format!("System SKU:        {}", str_field(o, "systemSKU", "N/A")),
        format!("Uptime:            {}", str_field(o, "uptime", "N/A")),
        format!("Last Boot Time:    {}", str_field(o, "lastBootUpTime", "N/A")),
        "".into(),
        "[MOTHERBOARD & BIOS]".into(),
        format!("Motherboard:       {} {} (Serial: {})", str_field(mb, "manufacturer", ""), str_field(mb, "product", ""), str_field(mb, "serialNumber", "N/A")),
        format!("BIOS Vendor:       {}", str_field(b, "vendor", "N/A")),
        format!("BIOS Version:      {}", str_field(b, "version", "N/A")),
        format!("SMBIOS Version:    {}", str_field(b, "smbiosVersion", "N/A")),
        format!("BIOS Date:         {}", str_field(b, "releaseDate", "N/A")),
        format!("Boot Mode:         {}", str_field(b, "bootMode", "N/A")),
        "".into(),
        "[PROCESSOR (CPU)]".into(),
        format!("Model:             {}", str_field(c, "name", "N/A")),
        format!("Code Name:         {}", str_field(c, "codeName", "N/A")),
        format!("Cores / Threads:   {} Cores / {} Threads", num_i64(c, "physicalCores", 0), num_i64(c, "logicalThreads", 0)),
        format!("Base / Max Clock:  {} MHz / {} MHz", num_i64(c, "baseClockMHz", 0), num_i64(c, "maxClockMHz", 0)),
        format!("L2 / L3 Cache:     {} KB / {} KB", num_i64(c, "l2CacheKB", 0), num_i64(c, "l3CacheKB", 0)),
        format!("Virtualization:    {}", if bool_field(c, "virtualizationFirmwareEnabled") { "Enabled" } else { "Disabled" }),
    ];

    if bool_field(npu, "hasNpu") {
        lines.push("".into());
        lines.push("[NEURAL PROCESSING UNIT (NPU)]".into());
        lines.push(format!("Accelerator:       {}", str_field(npu, "name", "Dedicated AI NPU")));
        lines.push(format!("Manufacturer:      {}", str_field(npu, "manufacturer", "N/A")));
        lines.push(format!("Architecture:      {}", str_field(npu, "architecture", "N/A")));
        lines.push(format!("Driver Version:    {}", str_field(npu, "driverVersion", "N/A")));
        lines.push(format!("Hardware Status:   {}", str_field(npu, "status", "Active")));
        lines.push(format!("Framework Support: {}", str_field(npu, "computeCapability", "DirectML / ONNX")));
    }

    lines.push("".into());
    lines.push("[MEMORY (RAM)]".into());
    lines.push(format!("Total RAM:         {}", str_field(m, "totalFormatted", "N/A")));
    lines.push(format!("Used RAM:          {} ({}%)", str_field(m, "usedFormatted", "N/A"), val_str(m, "percentUsed", "0")));
    lines.push(format!("Available RAM:     {}", str_field(m, "availableFormatted", "N/A")));
    lines.push(format!("Page File:         {} (Used: {})", str_field(m, "pageFileTotal", "N/A"), str_field(m, "pageFileUsed", "N/A")));
    lines.push("Memory Modules:".into());
    for (i, mod_val) in get_arr(m, "modules").iter().enumerate() {
        lines.push(format!(
            "  [Slot {}] {}: {} {} @ {} MHz ({} {})",
            i,
            str_field(mod_val, "deviceLocator", "DIMM"),
            str_field(mod_val, "capacityFormatted", "N/A"),
            str_field(mod_val, "memoryType", "RAM"),
            val_str(mod_val, "speedMHz", "0"),
            str_field(mod_val, "manufacturer", ""),
            str_field(mod_val, "partNumber", "")
        ));
    }

    lines.push("".into());
    lines.push("[STORAGE DISKS & DRIVES]".into());
    for d in get_arr(s, "disks") {
        let is_ssd = str_field(d, "mediaType", "").eq_ignore_ascii_case("SSD");
        lines.push(format!(
            "  Disk {}: {} | Type: {} | Bus: {} | Link Speed: {} | Size: {} | Status: {}",
            val_str(d, "index", "0"),
            str_field(d, "model", ""),
            str_field(d, "mediaType", ""),
            str_field(d, "busType", ""),
            str_field(d, "linkedSpeed", "N/A"),
            str_field(d, "sizeFormatted", ""),
            str_field(d, "status", "")
        ));
        if is_ssd {
            if let Some(hp) = d.get("ssdHealthPercent").and_then(|v| v.as_f64()) {
                let wear = d.get("ssdWearPercent").and_then(|v| v.as_f64()).unwrap_or(0.0);
                lines.push(format!("    Remaining Health:         {}% ({}% wear)", hp, wear));
            }
            let tbw = str_field(d, "tbwFormatted", "N/A");
            if tbw != "N/A" {
                lines.push(format!("    Total Host Written (TBW): {}", tbw));
            }
        } else {
            lines.push(format!("    HDD Health Status:        {}", str_field(d, "health", "Unknown")));
            lines.push(format!("    Reallocated Sectors:      {}", str_field(d, "reallocatedSectorsFormatted", "N/A")));
            let rpm = str_field(d, "rotationRateFormatted", "");
            if !rpm.is_empty() {
                lines.push(format!("    Rotation Rate:            {}", rpm));
            }
        }
        let poh = str_field(d, "powerOnTimeFormatted", "N/A");
        if poh != "N/A" {
            lines.push(format!("    Power-On Time:            {}", poh));
        }
        let cyc = str_field(d, "powerCyclesFormatted", "N/A");
        if cyc != "N/A" {
            lines.push(format!("    Power Cycle Count:        {}", cyc));
        }
        let smart_attrs = get_arr(d, "smartAttributes");
        if !smart_attrs.is_empty() {
            lines.push("    SMART Attributes:".into());
            for attr in smart_attrs {
                lines.push(format!(
                    "      ID {} ({}): {:<34} Curr: {:>3} Worst: {:>3} Raw: {:>10} [{}]",
                    str_field(attr, "idHex", ""),
                    val_str(attr, "id", ""),
                    str_field(attr, "name", ""),
                    val_str(attr, "current", ""),
                    val_str(attr, "worst", ""),
                    val_str(attr, "raw", ""),
                    str_field(attr, "status", "")
                ));
            }
        }
    }

    lines.push("".into());
    lines.push("[VOLUMES / PARTITIONS]".into());
    for v in get_arr(s, "volumes") {
        lines.push(format!(
            "  {} ({}) [{} - {}]: {} used of {} ({}% used)",
            str_field(v, "driveLetter", ""),
            str_field(v, "volumeName", "Local Disk"),
            str_field(v, "mediaType", ""),
            str_field(v, "fileSystem", ""),
            str_field(v, "usedFormatted", ""),
            str_field(v, "totalFormatted", ""),
            val_str(v, "percentUsed", "0")
        ));
    }

    lines.push("".into());
    lines.push("[THERMALS & HARDWARE SENSORS]".into());
    lines.push(format!("Sensor Source:     {}", str_field(t, "sensorSource", "ACPI / Hardware Sensors")));
    let cpu_temp = t.get("cpuPackageTemp").and_then(|v| v.as_f64()).map(|v| format!("{} °C", v)).unwrap_or_else(|| "N/A".into());
    let gpu_temp = t.get("gpuTemp").and_then(|v| v.as_f64()).map(|v| format!("{} °C", v)).unwrap_or_else(|| "N/A".into());
    lines.push(format!("CPU Package Temp:  {}", cpu_temp));
    lines.push(format!("GPU Core Temp:     {}", gpu_temp));
    for cc in get_arr(t, "cpuCores") {
        lines.push(format!("  {}: {} °C", str_field(cc, "name", ""), val_str(cc, "tempCelsius", "")));
    }
    for dt in get_arr(t, "driveTemps") {
        lines.push(format!("  {}: {} °C", str_field(dt, "name", ""), val_str(dt, "tempCelsius", "")));
    }
    for f in get_arr(t, "fanSpeeds") {
        let rpm_str = if let Some(n_val) = f.get("rpm").and_then(|v| v.as_f64()) {
            format!("{} {}", n_val, str_field(f, "unit", "RPM"))
        } else {
            val_str(f, "rpm", "N/A")
        };
        let src = str_field(f, "source", "");
        let src_part = if src.is_empty() { String::new() } else { format!(" [{}]", src) };
        lines.push(format!("  Fan: {}: {}{}", str_field(f, "name", ""), rpm_str, src_part));
    }

    lines.push("".into());
    lines.push("[BATTERY DIAGNOSTICS & HEALTH]".into());
    if bool_field(bat, "hasBattery") {
        lines.push(format!(
            "Status:            {} ({})",
            str_field(bat, "status", "Active"),
            if bool_field(bat, "powerPlugged") { "AC Connected" } else { "Battery Power" }
        ));
        lines.push(format!("Current Charge:    {}%", val_str(bat, "percent", "0")));
        let hp = bat.get("healthPercent").and_then(|v| v.as_f64()).map(|v| format!("{}%", v)).unwrap_or_else(|| "N/A".into());
        lines.push(format!("Battery Health:    {} ({})", hp, str_field(bat, "healthAssessment", "Normal")));
        lines.push(format!("Manufacturer:      {}", str_field(bat, "manufacturer", "N/A")));
        lines.push(format!("Device / Model:    {}", str_field(bat, "deviceName", "N/A")));
        lines.push(format!("Serial Number:     {}", str_field(bat, "serialNumber", "N/A")));
        lines.push(format!("Unique ID:         {}", str_field(bat, "uniqueId", "N/A")));
        lines.push(format!("Chemistry:         {}", str_field(bat, "chemistry", "N/A")));
        let cyc_txt = {
            let disp = str_field(bat, "cycleCountDisplay", "");
            if !disp.is_empty() {
                disp.to_string()
            } else {
                val_str(bat, "cycleCount", "N/A")
            }
        };
        lines.push(format!("Cycle Count:       {}", cyc_txt));
        lines.push(format!("Design Capacity:   {}", str_field(bat, "designCapacity", "N/A")));
        lines.push(format!("Full Charge Cap:   {}", str_field(bat, "fullChargeCapacity", "N/A")));
        lines.push(format!("Remaining Cap:     {}", str_field(bat, "remainingCapacity", "N/A")));
        lines.push(format!("Terminal Voltage:  {} (Design: {})", str_field(bat, "voltage", "N/A"), str_field(bat, "designVoltage", "N/A")));
        lines.push(format!("Power Rate:        {}", str_field(bat, "powerRateFormatted", "N/A")));
        lines.push(format!("Temperature:       {}", str_field(bat, "temperature", "N/A")));
        lines.push(format!("Manufacture Date:  {}", str_field(bat, "manufactureDate", "N/A")));
        lines.push(format!("First Use Date:    {}", str_field(bat, "firstUseDate", "N/A")));
        lines.push(format!("Estimated Runtime: {}", str_field(bat, "estimatedRuntime", "N/A")));
        lines.push(format!("OS Active Runtime: {}", str_field(bat, "activeRuntimeEstimate", "N/A")));
        lines.push(format!("Energy Discharged: {}", str_field(bat, "totalEnergyDischargedFormatted", "N/A")));
        if let Some(cm) = bat.get("conservationMode").filter(|v| v.is_object()) {
            let det = str_field(cm, "detectedMethod", "");
            let det_part = if det.is_empty() { String::new() } else { format!(" ({})", det) };
            lines.push(format!(
                "Smart Charging / Conservation: {}{}",
                if bool_field(cm, "supported") { "Supported" } else { "Not Supported" },
                det_part
            ));
        }
    } else {
        lines.push("No Battery Detected (Desktop AC Power Supply)".into());
    }

    let bt = get_obj(p, "bluetooth", &empty);
    let bt_adapters = get_arr(bt, "adapters");
    if !bt_adapters.is_empty() {
        lines.push("".into());
        lines.push("[BLUETOOTH RADIO & SPECIFICATIONS]".into());
        for ad in bt_adapters {
            lines.push(format!("Adapter:           {}", str_field(ad, "name", "Bluetooth Adapter")));
            lines.push(format!("Bluetooth Version: {}", str_field(ad, "bluetoothVersion", "N/A")));
            lines.push(format!("Manufacturer:      {}", str_field(ad, "manufacturer", "Unknown")));
            lines.push(format!("LMP / HCI Version: LMP {} / HCI {}", str_field(ad, "lmpVersion", "N/A"), str_field(ad, "hciVersion", "N/A")));
            lines.push(format!("MAC Address:       {}", str_field(ad, "macAddress", "N/A")));
            lines.push(format!("Driver Version:    {} ({})", str_field(ad, "driverVersion", "N/A"), str_field(ad, "driverProvider", "N/A")));
            lines.push(format!("Radio State:       {}", str_field(ad, "radioState", "OK")));
            let feats: Vec<&str> = get_arr(ad, "features").iter().filter_map(|v| v.as_str()).collect();
            if !feats.is_empty() {
                lines.push(format!("Capabilities:      {}", feats.join(", ")));
            }
            let profs: Vec<&str> = get_arr(ad, "profiles").iter().filter_map(|v| v.as_str()).collect();
            if !profs.is_empty() {
                lines.push(format!("Profiles/Services: {}", profs.join(", ")));
            }
        }
    }

    lines.push("".into());
    lines.push("================================================================================".into());
    lines.push("END OF REPORT".into());
    lines.push("================================================================================".into());

    lines.join("\r\n")
}
