// App Factory Dashboard - Shared utilities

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
