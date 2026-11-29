#!/usr/bin/env bash
# Включить dsync-web.service на ноутбуке (где живёт панель), если сборка есть.
set -uo pipefail

if [ "$(uname -n)" != "archlinux-notebook" ]; then
    exit 0
fi
if [ ! -f "$HOME/projects/dsync/web/.next/BUILD_ID" ]; then
    exit 0
fi

systemctl --user daemon-reload >/dev/null 2>&1 || true
systemctl --user enable --now dsync-web.service >/dev/null 2>&1 || true
