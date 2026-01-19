#!/bin/bash
set -e

echo "=== Local STT Linux Installer ==="

# Get the directory where the script is located
INSTALL_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
PYTHON_BIN="$INSTALL_DIR/.venv/bin/python"

if [ ! -f "$PYTHON_BIN" ]; then
    echo "Error: Virtual environment not found at $INSTALL_DIR/.venv"
    echo "Please run 'python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt' first."
    exit 1
fi

# Create systemd user directory if it doesn't exist
mkdir -p "$HOME/.config/systemd/user"

# Generate the service file
SERVICE_FILE="$HOME/.config/systemd/user/stt.service"
echo "Generating $SERVICE_FILE..."

cat <<EOF > "$SERVICE_FILE"
[Unit]
Description=Local Speech-To-Text Daemon
After=network.target sound.target graphical-session.target pulseaudio.service pipewire.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStartPre=/bin/sleep 5
ExecStart="$PYTHON_BIN" -m stt.main
WorkingDirectory=$INSTALL_DIR
Environment=PYTHONUNBUFFERED=1
Environment=DISPLAY=$DISPLAY
Environment=XAUTHORITY=$XAUTHORITY
Environment=XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR
Restart=on-failure
RestartSec=10

[Install]
WantedBy=graphical-session.target
EOF

# Reload systemd and enable service
echo "Reloading systemd user daemon..."
systemctl --user daemon-reload
systemctl --user enable stt

echo ""
echo "Success! The STT daemon is installed and will start automatically."
echo "You can start it now with:"
echo "  systemctl --user start stt"
echo ""
echo "To monitor logs: journalctl --user -u stt -f"
