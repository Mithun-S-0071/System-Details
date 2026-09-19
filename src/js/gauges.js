/**
 * Lightweight SVG Gauge and Sparkline Graph Renderer
 */
class GaugeRenderer {
    static updateGauge(elementId, value, max = 100, unit = '%') {
        const container = document.getElementById(elementId);
        if (!container) return;

        const clamped = Math.max(0, Math.min(max, value || 0));
        const percent = clamped / max;
        const radius = 42;
        const circumference = 2 * Math.PI * radius;
        const offset = circumference * (1 - percent);

        // Determine color status
        let strokeClass = 'gauge-normal';
        if (percent > 0.8) {
            strokeClass = 'gauge-critical';
        } else if (percent > 0.65) {
            strokeClass = 'gauge-elevated';
        }

        container.innerHTML = `
            <svg viewBox="0 0 100 100" class="gauge-svg">
                <circle class="gauge-bg" cx="50" cy="50" r="${radius}" />
                <circle class="gauge-progress ${strokeClass}" 
                        cx="50" cy="50" r="${radius}" 
                        style="stroke-dasharray: ${circumference}; stroke-dashoffset: ${offset};" />
            </svg>
            <div class="gauge-text">
                <span class="gauge-value">${Math.round(clamped)}</span>
                <span class="gauge-unit">${unit}</span>
            </div>
        `;
    }
}

class SparklineHistory {
    constructor(canvasId, maxPoints = 30, strokeColor = '#38bdf8', fillColor = 'rgba(56, 189, 248, 0.15)') {
        this.canvas = document.getElementById(canvasId);
        this.ctx = this.canvas ? this.canvas.getContext('2d') : null;
        this.maxPoints = maxPoints;
        this.data = new Array(maxPoints).fill(0);
        this.strokeColor = strokeColor;
        this.fillColor = fillColor;
    }

    push(val) {
        this.data.push(val);
        if (this.data.length > this.maxPoints) {
            this.data.shift();
        }
        this.draw();
    }

    draw() {
        if (!this.ctx || !this.canvas) return;
        const w = this.canvas.width = this.canvas.clientWidth;
        const h = this.canvas.height = this.canvas.clientHeight;
        const ctx = this.ctx;

        ctx.clearRect(0, 0, w, h);

        if (this.data.length < 2) return;

        const maxVal = Math.max(100, ...this.data);
        const step = w / (this.maxPoints - 1);

        // Draw fill gradient
        ctx.beginPath();
        this.data.forEach((val, i) => {
            const x = i * step;
            const y = h - (val / maxVal) * (h - 6) - 3;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });

        ctx.lineTo(w, h);
        ctx.lineTo(0, h);
        ctx.closePath();
        ctx.fillStyle = this.fillColor;
        ctx.fill();

        // Draw stroke line
        ctx.beginPath();
        this.data.forEach((val, i) => {
            const x = i * step;
            const y = h - (val / maxVal) * (h - 6) - 3;
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = this.strokeColor;
        ctx.lineWidth = 2;
        ctx.stroke();
    }
}

window.GaugeRenderer = GaugeRenderer;
window.SparklineHistory = SparklineHistory;
