#!/bin/bash
set -e

echo "=== Autonomous App Factory Setup ==="

# 1. Check Python
if ! command -v python3 &>/dev/null; then
  echo "Installing Python 3.11..."
  sudo apt-get update -qq && sudo apt-get install -y python3 python3-pip python3-venv
fi
echo "Python: $(python3 --version)"

# 2. Create venv and install deps
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e .
echo "Dependencies installed."

# 3. Check Claude CLI
if ! command -v claude &>/dev/null; then
  echo ""
  echo "Claude CLI not found. Installing..."
  curl -fsSL https://claude.ai/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "Claude CLI: $(claude --version 2>/dev/null || echo 'installed, needs auth')"

# 4. Create runtime dirs
mkdir -p state/projects state/locks outputs

# 5. Check if already authenticated
if ! claude --print --model claude-haiku-4-5-20251001 "hi" &>/dev/null; then
  echo ""
  echo "=== ACTION REQUIRED: Authenticate Claude CLI ==="
  echo "Run: claude"
  echo "Log in via the browser prompt, then re-run this script."
  exit 1
fi

# 6. Start with tmux (keeps running after you disconnect)
if ! command -v tmux &>/dev/null; then
  sudo apt-get install -y tmux
fi

# Kill existing sessions if any
tmux kill-session -t app-factory 2>/dev/null || true

tmux new-session -d -s app-factory -x 220 -y 50

# Pane 0: dashboard
tmux send-keys -t app-factory "source .venv/bin/activate && python3 -m uvicorn dashboard.app:app --host 0.0.0.0 --port 8000" Enter

# Pane 1: orchestrator
tmux split-window -t app-factory -v
tmux send-keys -t app-factory "source .venv/bin/activate && python3 -m orchestrator.main" Enter

echo ""
echo "=== Running! ==="
echo "Dashboard: http://$(hostname -I | awk '{print $1}'):8000"
echo ""
echo "To watch logs:  tmux attach -t app-factory"
echo "To stop:        tmux kill-session -t app-factory"
