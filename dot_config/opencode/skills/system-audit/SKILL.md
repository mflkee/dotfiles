---
name: system-audit
description: |
  Use for a full Linux system audit / cleanup of a workstation or fleet node:
  disk and cache usage, systemd failures, journals and coredumps, package
  updates/orphans/missing utilities, home directory clutter, VM/libvirt, sync
  health. Triggers on: аудит системы, системный аудит, почистить систему,
  освободить место, что с диском, кэши, journal, coredump, systemd failed,
  pacman cache, orphans, обновления, полезные утилиты, system audit, cleanup.
---

# System Audit

Full read-mostly audit first, then safe fixes. Report findings with sizes and
paths; ask before deleting personal files or anything that could be missed.

## Workflow

- A system fix made on one machine must be codified in `~/dotfiles` so it
  reaches the rest of the fleet through git + dsync: user files as `dot_*`,
  packages in `run_onchange_install-*.sh.tmpl`, `/etc`/systemd changes in
  idempotent `run_onchange_*.sh.tmpl` with host gating from
  `.chezmoidata/machines.yaml`. Then commit + push and run `dsync push`;
  verify `dsync status` shows `dotfiles: pull ok` on the machines.

1. Disk: `df -h`, `du -sh ~/* ~/.[!.]* | sort -h`, `du -sh ~/.cache/*`,
   `du -sh ~/.local/share/*`, `/var/cache/pacman/pkg`, `/var/log`,
   `/var/lib/systemd/coredump`.
2. systemd: `systemctl --failed`, `systemctl --user --failed`,
   `journalctl -p err -b`, `journalctl --user -p err -b`,
   `systemd-analyze critical-chain`, `systemd-coredump`/`coredumpctl`.
   Repeated core dumps: identify the crashing service, stop it if not needed,
   then clean `/var/lib/systemd/coredump` and vacuum journal.
3. Packages: `checkupdates`, `pacman -Qdtq` (orphans are not auto-removable
   without checking), `paru -Qua`, missing tools check. Useful extras:
   `dmidecode nvme-cli smartmontools sysstat iotop ethtool mtr whois socat
   qpdf yq just shellcheck git-lfs python-pipx git-delta duf ncdu`.
4. Home cleanup: use skill `home-cleanup`; check XDG dirs, stale clones,
   duplicate ISOs/PDFs, old salvage dumps, broken pool paths.
5. VMs: `virsh -c qemu:///system list --all`, `snapshot-list`, pool list/XML;
   use skill `libvirt-vm`.
6. Sync: `dsync status`, `dsync doctor`, Syncthing REST folders; use skill
   `sync-ops`. Known doc/root paths are in `obs_main/🖥 servers/mesh-map.md`.
7. Services/timers: `systemctl --user list-timers --all`; check scripts exist
   and last failures.

## Safe cleanup patterns

- `paccache -rk1` + `paccache -ruk0` (needs root; `paccache.service` only keeps 3).
- `paru -Sc` or removing `~/.cache/paru/clone/*` (re-downloadable).
- `go clean -cache`, `uv cache prune`, `pnpm store prune`, `pip cache purge`,
  `conda clean --all -y`, `npm cache clean --force`.
- Delete exact duplicates only after verifying hash/size; keep at least one copy.
- Old `~/projects/dotfiles` clone: verify `git -C ~/dotfiles merge-base
  --is-ancestor <old-head> HEAD` and clean worktree before removing.
- Move ISOs / salvage dumps off the root filesystem to `/mnt/data` instead of
  deleting personal data; delete only verified duplicates.
- Do not touch `/boot` fstab options or active bootloader config unless sure.

## Report

Save a session note in `obs_main/🧠 opencode-memory/📜 sessions/YYYY-MM-DD-*.md`
with done / found / sudo-needed / next commands. Update tasks index.
