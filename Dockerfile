FROM python:3.11-slim

WORKDIR /app

# Copy everything first so pip install . can read pyproject.toml + source
COPY . .

RUN pip install --no-cache-dir .

# Install GitHub CLI + ffmpeg + Playwright browser deps for trend spy
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl gpg ffmpeg \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libxcomposite1 \
    libxdamage1 libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 && \
    curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | gpg --dearmor -o /usr/share/keyrings/githubcli-archive-keyring.gpg && \
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" > /etc/apt/sources.list.d/github-cli.list && \
    apt-get update && apt-get install -y --no-install-recommends gh && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Create non-root user with uid 1001 to match host volume ownership (utkarsh=1001)
# (Claude CLI refuses --dangerously-skip-permissions as root)
RUN groupadd -g 1001 appuser && useradd -u 1001 -g appuser -d /home/appuser -m appuser

# Create runtime directories with correct ownership
RUN mkdir -p state/projects state/locks outputs && \
    chown -R appuser:appuser state outputs /home/appuser

USER appuser

# Install Playwright browsers for TikTok-Api scraping
RUN playwright install chromium 2>/dev/null || true

EXPOSE 8000

CMD ["uvicorn", "dashboard.app:app", "--host", "0.0.0.0", "--port", "8000"]
