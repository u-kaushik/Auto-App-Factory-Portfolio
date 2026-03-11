// App Factory Dashboard - Shared utilities

// Orchestrator start/stop/status control (Alpine.js component)
function orchestratorControl() {
    return {
        running: false,
        loading: false,

        async init() {
            await this.refresh();
            setInterval(() => this.refresh(), 5000);
        },

        async refresh() {
            try {
                const r = await fetch('/api/orchestrator/status');
                const d = await r.json();
                this.running = d.running;
            } catch (e) {}
        },

        async start() {
            this.loading = true;
            try {
                await fetch('/api/orchestrator/start', { method: 'POST' });
                await new Promise(r => setTimeout(r, 1000));
                await this.refresh();
            } finally { this.loading = false; }
        },

        async stop() {
            this.loading = true;
            try {
                await fetch('/api/orchestrator/stop', { method: 'POST' });
                await new Promise(r => setTimeout(r, 800));
                await this.refresh();
            } finally { this.loading = false; }
        },

        async triggerReview() {
            this.loading = true;
            try {
                await fetch('/api/orchestrator/run-now', { method: 'POST' });
            } finally { this.loading = false; }
        },
    };
}

// Auto-refresh page when stats change significantly
let lastStatsHash = null;

async function checkForUpdates() {
    try {
        const resp = await fetch('/api/stats');
        const data = await resp.json();
        const hash = JSON.stringify(data);
        if (lastStatsHash && hash !== lastStatsHash) {
            // Stats changed, could trigger notification
            document.title = `(!) App Factory`;
            setTimeout(() => { document.title = document.title.replace('(!) ', ''); }, 5000);
        }
        lastStatsHash = hash;
    } catch (e) {}
}

// Check every 30s for title flash on changes
setInterval(checkForUpdates, 30000);
