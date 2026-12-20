#!/usr/bin/env bash
# vim: ft=bash
# Remove two known stale libvirt storage pools when their target directories
# are gone: `isos` used to point at ~/isos, `opencode` at /tmp/opencode.
# Only touches inactive pools; safe on machines without libvirt.
set -uo pipefail

command -v virsh >/dev/null 2>&1 || exit 0

for pool in isos opencode; do
  path=$(virsh -c qemu:///system pool-dumpxml "$pool" 2>/dev/null \
    | sed -n 's:.*<path>\(.*\)</path>.*:\1:p' | head -n1)
  [ -n "$path" ] || continue
  [ -e "$path" ] && continue

  state=$(virsh -c qemu:///system pool-info "$pool" 2>/dev/null \
    | awk '/^State:/ {print $2; exit}')
  if [ "$state" = "inactive" ]; then
    if virsh -c qemu:///system pool-undefine "$pool" >/dev/null 2>&1; then
      echo "[libvirt] removed stale pool $pool (target $path missing)"
    fi
  fi
done
exit 0
