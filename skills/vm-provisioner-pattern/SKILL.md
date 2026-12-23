---
name: vm-provisioner-pattern
description: Architecture, invocation patterns, and pre-flight dependency protocols for creating and managing virtual machines via vm-provisioner across TrueNAS SCALE, XCP-ng, and Linux hypervisors.
---

# VM Provisioner Pattern Standard

`vm-provisioner` provides declarative, hypervisor-modular Linux virtual machine provisioning from an operator's local workstation (WSL) over the network. It decouples machine lifecycle and hardware configuration from application payloads and fleet patch management.

---

## 1. The 2/3-Layer Deployment Model

Deployments follow a clean separation between **Development Velocity** and **Production Governance**:

```text
               ┌──────────────────────────────┐
               │    Layer 1: Host Machine     │
               │      (vm-provisioner)        │
               └──────────────┬───────────────┘
                              │
               ┌──────────────▼───────────────┐
               │    Layer 2: Application      │  ◄── Core Dev / Debug Loop
               │ (e.g. xcp-ng-borg-backup)    │      (Fast, lean, ephemeral)
               └──────────────┬───────────────┘
                              │
             =================▼=================
                  PRODUCTION TRANSITION ONLY
             =================┬=================
                              │
               ┌──────────────▼───────────────┐
               │  Optional Fleet Maintenance  │  ◄── Production Path
               │       (updates-notify)       │      (Security patches, ntfy, reboots)
               └──────────────────────────────┘
```

### The Separation of Concerns
1. **Layer 1: Machine Provisioning (`vm-provisioner`)**
   - Allocates ZFS storage (thin-provisioned sparse zvols on TrueNAS SCALE).
   - Automatically streams verified base cloud images (`debian-12-generic-amd64.raw`).
   - Generates and uploads NoCloud Cloud-Init seeds (`cidata.iso`).
   - Configures hardware: Disk (`bootindex: 1`), CD-ROM (`bootindex: 2`), Virtual NIC bound to `br0` with MAC address matching, and SPICE display.
   - Powers on the VM and delivers a running, SSH-accessible host.
2. **Layer 2: Application Deployment (`app-repo/admin/deploy.sh`)**
   - Connects over SSH (`admin@<vm-ip>`) using authorized public keys.
   - Deploys application binaries into `/opt/<app>/`, configures systemd services/timers, and mounts storage repositories.
   - Owns application upgrades without recreating the underlying machine.
3. **Layer 3: Production Fleet Maintenance (`updates-notify`) (Optional / Production-Only)**
   - Installed *only* when promoting a VM to production.
   - Manages background CVE security patches via `unattended-upgrades`, dispatches mobile push notifications with one-tap upgrade buttons via `ntfy`, and coordinates conditional maintenance reboots.
   - **Never run during development/debug cycles**, and completely omitted on air-gapped systems (such as an offline Root CA).

---

## 2. Pre-Flight Dependency Protocol for Application Deployers

Application deployment scripts (Layer 2) should always include a pre-flight assertion check before proceeding:

```bash
#!/usr/bin/env bash
set -euo pipefail

TARGET_HOST="${1:-}"
if [[ -z "$TARGET_HOST" ]]; then
    echo "Usage: $(basename "$0") <target-ip-or-site>" >&2
    exit 1
fi

# 1. Pre-flight check: Is Layer 1 complete?
if ! ssh -o BatchMode=yes -o ConnectTimeout=3 -o StrictHostKeyChecking=accept-new "admin@$TARGET_HOST" "true" 2>/dev/null; then
    echo "[-] Error: Target host '$TARGET_HOST' is unreachable on port 22." >&2
    echo "    Layer 1 (VM Provisioning) must be completed before running application deployment." >&2
    echo "" >&2
    echo "    To provision the virtual machine, execute Layer 1:" >&2
    echo "      1. Configure Site : admin/site-profile.sh <site>" >&2
    echo "      2. Set Config     : Edit site-conf/<site>/vm-provisioner.conf & api-token" >&2
    echo "      3. Provision Host : vm-provisioner create <site> --stream --wait" >&2
    echo "" >&2
    exit 1
fi

echo "[+] Target host '$TARGET_HOST' verified accessible. Proceeding with application deployment..."
# 2. Proceed with Layer 2 application installation:
```

---

## 3. Public CLI Interface (`vm-provisioner`)

The `vm-provisioner` standalone executable (`~/.local/bin/vm-provisioner`) acts as the public façade / gateway for all machine operations:

| Command | Purpose |
| :--- | :--- |
| `vm-provisioner create <site> [--wait] [--keep-cidata] [--grub-timeout N] [--console-log]` | Automated pipeline: creates disks, uploads image with synchronous task-polling, seeds NoCloud, and boots VM. |
| `vm-provisioner cleanup-seed <site>` | Hot-unplugs and destroys the ephemeral NoCloud seed disk (`userdevice: 1`) and wipes its VDI from storage. |
| `vm-provisioner status <site>` | Queries hypervisor live execution state (`running`, `stopped`, or `absent`). |
| `vm-provisioner destroy <site>` | Stops and removes the VM definition from hypervisor (zvol disk is preserved). |
| `vm-provisioner stream-image <site>` | Ensures ZFS dataset/zvol exist and streams the verified base image over SSH. |
| `vm-provisioner validate-site <site>` | Verifies profile syntax, endpoint reachability, token, and MAC collisions. |
| `vm-provisioner generate-mac [--prefix PREFIX]` | Generates a collision-free MAC address (default prefix `52:54:00`). |
| `vm-provisioner get-image-hash <site> [--update]` | Queries distribution mirrors (Debian/Ubuntu) for official SHA256/SHA512 checksums. |

---

## 4. Key Engineering Invariants

1. **Deterministic Site Resolution:**
   - Site profiles live in `site-conf/<site>/`.
   - Never deduce sites from hostnames or environment variables. CLI argument first, interactive menu fallback.
2. **Netplan MAC Address Matching:**
   - Netplan v2 configuration matches virtual interfaces strictly by **MAC address** (`match: { macaddress: "..." }`).
   - Never match on predictable kernel interface names (`enp0s3` vs `eth0`), ensuring identical behavior across KVM, Xen, and bare metal.
3. **Thin-Provisioned Sparse Zvols & Fast Clones:**
   - Always create zvols with `"sparse": true` on TrueNAS SCALE. This saves ~62 GiB of physical pool space per VM while giving the guest its full 64 GiB ceiling.
   - On XCP-ng, prefer Golden Templates on `TrueNAS-VMs` / local storage; copy-on-write `VM.clone` instantiates child VMs in under 500ms without Wi-Fi transfers.
4. **Secondary Virtual Disk Seeding (No Optical CD Quirks):**
   - On XCP-ng, seed data is delivered via secondary disk (`/dev/xvdb`, `userdevice: 1`, `type: Disk`, `unpluggable: True`), avoiding ATAPI emulation bugs and red warnings in XenCenter.
   - Automatically hot-unplugged and destroyed upon verified boot to wipe bootstrap secrets from storage.
5. **Debian Generic Kernel Requirement:**
   - Use `debian-12-generic-amd64.raw` (NOT `genericcloud`). The `generic` image includes the SATA AHCI drivers required for KVM CD-ROM drives (`cidata.iso`).
5. **Pure SSH-Key-Only Security:**
   - By default, set `default_password = ""` and `disable_password_auth = true`.
   - Disables `root` (`disable_root: true`, `passwd -l root`), disables password authentication in sshd, and locks all shadow entries. Only `admin` with authorized SSH keys can connect.
