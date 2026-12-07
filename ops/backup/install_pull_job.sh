#!/usr/bin/env bash
# Installs, or reinstalls, the Mac's daily backup pull as a launchd job (D44).
#
# launchd can't read scripts under ~/Desktop or ~/Documents without Full Disk Access, and
# the repo lives there, so this copies pull_backups.sh and settings.sh to ~/.yosan-pull and
# the job runs that copy. Run it again after changing either script.
#
# StartCalendarInterval runs the job once a day at noon, Mac time, well after the server's
# 02:15 backup and 02:45 deletion list as long as the two clocks are within a few hours of
# each other (Asia/Shanghai and WIB today). A Mac asleep at noon runs it on waking; a Mac
# switched off skips that day.
#
# Usage: install_pull_job.sh <pull settings file>, then run it once with
#   launchctl kickstart "gui/$(id -u)/local.yosan.backup-pull"
set -euo pipefail

SETTINGS_ARG="${1:?usage: install_pull_job.sh <pull settings file (pull.env.example)>}"
SETTINGS="$(cd "$(dirname "$SETTINGS_ARG")" && pwd)/$(basename "$SETTINGS_ARG")"
HERE="$(cd "$(dirname "$0")" && pwd)"
LABEL="local.yosan.backup-pull"
INSTALL_DIR="$HOME/.yosan-pull"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/yosan-backup-pull.log"
NOON=12

mkdir -p "$INSTALL_DIR" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp "$HERE/pull_backups.sh" "$HERE/settings.sh" "$INSTALL_DIR/"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>$INSTALL_DIR/pull_backups.sh</string></array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>AVA_BACKUP_ENV</key><string>$SETTINGS</string>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>$NOON</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST

# bootout fails when the job isn't loaded yet; that's the first install.
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "install_pull_job: installed $LABEL; it logs to $LOG"
