FROM python:3.11-slim

WORKDIR /app

# Copy everything first so pip install . can read pyproject.toml + source
COPY . .

RUN pip install --no-cache-dir .

# Install GitHub CLI for compile error feedback loop
RUN apt-get update && apt-get install -y --no-install-recommends curl gpg && \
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

EXPOSE 8000

CMD ["uvicorn", "dashboard.app:app", "--host", "0.0.0.0", "--port", "8000"]
