---
name: libvirt-vm
description: |
  Use for local KVM/libvirt VMs on archlinux-notebook: codesys-lab, alpha-lab,
  siemens-lab, win11. Triggers on: виртуалка, ВМ, VM, libvirt, virsh,
  virt-manager, virt-viewer, запустить VM, остановить VM, снапшот VM,
  стенд АСУТП, codesys-lab, alpha-lab, siemens-lab, win11.
---

# Libvirt VM stand (archlinux-notebook)

Host: `archlinux-notebook` (KVM/libvirt, `qemu:///system`), network `default`
NAT `192.168.122.0/24`, gateway `192.168.122.1`, fixed DHCP reservations.

## VMs (all normally shut off, autostart disable)

| VM | RAM/vCPU | IP | Role |
|---|---|---|---|
| `codesys-lab` | 6 GB / 4 | `192.168.122.146` | CODESYS + soft-PLC, ABAC configurator |
| `alpha-lab` | 6 GB / 4 | `192.168.122.68` | Alpha.SCADA stack |
| `siemens-lab` | 8 GB / 4 | `192.168.122.50` | TIA Portal V17 + PLCSIM |
| `win11` | 8 GB / 4 | DHCP | Windows 11 |

Disks: `/mnt/data/libvirt/images/<name>.qcow2` (~145 GB total).
Snapshots exist on lab VMs (e.g. `clean`, `abak-tools`, `tia-ready`).
**Max 2 VMs at once** (3 = OOM on 23 GB host, happened 2026-12-11).

## Commands

```bash
virsh -c qemu:///system list --all
virsh -c qemu:///system start codesys-lab
virsh -c qemu:///system shutdown codesys-lab   # graceful (ACPI)
virsh -c qemu:///system snapshot-list codesys-lab
virsh -c qemu:///system snapshot-create-as codesys-lab <name>
virsh -c qemu:///system snapshot-revert codesys-lab <name>
virsh -c qemu:///system domifaddr codesys-lab
virsh -c qemu:///system net-dhcp-leases default
virt-viewer --connect qemu:///system codesys-lab
```

Pools: `default`, `isos-1`, `nvram`, `SIKN1520SCADA` (stale `astra`, `isos`,
`opencode` removed 2026-12-21; `run_onchange_cleanup-libvirt-pools.sh` cleans
the last two if their target dirs disappear on other machines too). `dmidecode`
installed to silence libvirtd warning.

## Sources of truth

- VM stand details/accounts: `~/projects/study/asutp-machobinskoe/17_Стек_и_поле/13_VM_стенд.md`
  and `~/projects/study/asutp-machobinskoe/16_Практика/00_Стенд.md`.
- Lab passwords are in those notes only; do not duplicate them in skills or chat.
- Before destructive operations on a VM, create a snapshot or check existing one.
