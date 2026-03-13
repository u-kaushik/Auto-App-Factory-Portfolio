FROM python:3.11-slim

WORKDIR /app

# Copy everything first so pip install . can read pyproject.toml + source
COPY . .

RUN pip install --no-cache-dir .

# Create non-root user with uid 1001 to match host volume ownership (utkarsh=1001)
# (Claude CLI refuses --dangerously-skip-permissions as root)
RUN groupadd -g 1001 appuser && useradd -u 1001 -g appuser -d /home/appuser -m appuser

# Create runtime directories with correct ownership
RUN mkdir -p state/projects state/locks outputs && \
    chown -R appuser:appuser state outputs /home/appuser

USER appuser

EXPOSE 8000

CMD ["uvicorn", "dashboard.app:app", "--host", "0.0.0.0", "--port", "8000"]
