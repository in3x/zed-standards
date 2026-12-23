---
name: hypervisor-doc-pattern
description: Standards, structural rules, and emotional posture for authoring hypervisor-specific setup guides and VM provisioning runbooks across TrueNAS SCALE, XCP-ng, Proxmox, and KVM.
---

# Hypervisor Setup Guide Documentation Pattern

This skill defines the authoring standards, required sections, and emotional posture for creating hypervisor-specific documentation (e.g. `docs/truenas-setup.md`, `docs/xcpng-setup.md`, `docs/proxmox-setup.md`).

---

## 1. Core Philosophy: The "Anxious / Distracted Operator" Principle

When an operator opens a hypervisor setup guide, assume they are:
* **Distracted, pressed for time, or operating under incident stress.**
* **Anxious about breaking production storage pools, network bridges, or hypervisor connectivity.**

### Authoring Rules:
1. **Never bury critical actions in prose**: Use numbered steps, bold headings, and standalone code blocks.
2. **Warn before danger**: Place operational gotchas prominently *before* the command that triggers them (e.g., TrueNAS Web UI network bridge rollback, XCP-ng VNC console latency).
3. **Calm, direct, reassuring tone**: Provide exact expected outputs so the operator knows immediately whether a step succeeded.
4. **Zero guesswork**: Specify exact paths, usernames, permission bits (`chmod 600`), and protocol ports.
5. **No hardcoded private infrastructure values**: Never use real IP addresses, specific private subnets, or personal server hostnames in documentation. Use descriptive symbolic placeholders in angle brackets (e.g. `<working-vm-host>`, `<truenas-host-ip>`, `<nfs-storage-host>`). See Section 5.

---

## 2. Standard Document Structure (5 Mandatory Sections)

Every hypervisor-specific guide must follow this exact logical progression:

```text
1. Prerequisites & Components Needed to Start
   ├── A. Workstation Tools (WSL / Local)
   ├── B. Hypervisor Storage Layout (Pools, Datasets, SRs)
   ├── C. Authentication & Service Accounts (RBAC, API Keys)
   └── D. Host Network Plumbing (Bridges, Uplinks, VLANs)
2. Minimal Site Profile Configuration
   ├── A. Profile Initialization
   ├── B. Credentials Setup (api-token)
   └── C. Minimal vm-provisioner.conf (Bare essentials only)
3. Step-by-Step Walkthrough (Building Operator Confidence)
4. Full VM Development Lifecycle
   ├── Step 1: Data Setup & Validation
   ├── Step 2: Automated Provision & Boot
   ├── Step 3: Verification & Access
   ├── Step 4: Ephemeral Development / Destroy Cycle
   └── Step 5: Clean-Slate Scrub (Starting Fresh)
5. Transitioning to the Production Path (2/3-Layer Model)
```

---

## 3. Section-by-Section Specifications

### Section 1: Prerequisites & Components Needed to Start
Clearly state all prerequisites before asking the operator to touch configuration files:
* **Workstation Tools**: Specify package manager commands for local dependencies (e.g. `sudo apt-get install -y xorriso python3`).
* **Storage Location**: Explicitly explain *where* virtual disks and ISOs will live on the hypervisor (e.g. `tank/vms` for TrueNAS zvols, or `"Local storage"` / `TrueNAS-VMs` for XCP-ng SRs).
* **Service Accounts & RBAC**: Explain whether a dedicated service account is recommended, the exact permissions required, and how to generate the API token.
* **Network Plumbing**: Document bridge configuration (e.g. `br0` on TrueNAS, `xenbr0` on XCP-ng). If a web UI is prone to network disconnects during bridge creation, explicitly provide the out-of-band console menu procedure.

### Section 2: Minimal Site Profile Configuration
* **Assume Minimal Config**: Show the absolute bare minimum TOML profile required to get a running, network-accessible VM. Do not clutter the guide with advanced identity providers, autofs mounts, or firewall customizations.
* **External State & Secrets (XDG Standard)**: Profiles and credentials live outside the repository under `~/.config/vm-provisioner/site-conf/<site>/` and `~/.config/vm-provisioner/secrets/<site>.toml`. Always reference `vm-provisioner edit <site>` and `vm-provisioner edit <site> --secrets`.
* **Refer to Exhaustive Documentation**: Explicitly link to `docs/design.md` and `conf/vm-provisioner.conf` for the full breakdown of all configuration keys and when to use them.

### Section 3: Step-by-Step Walkthrough
* **Remind the Reader**: Briefly remind the operator that the prerequisites in Section 1 have been completed.
* **Step-by-step**:
  1. `admin/site-profile.sh <site>`
  2. Setting credentials in `~/.config/vm-provisioner/secrets/<site>.toml` with `chmod 600` (or via `vm-provisioner edit <site> --secrets`).
  3. Validating syntax with `vm-provisioner validate-site <site>`.

### Section 4: Full VM Development Lifecycle
Illustrate the complete, repeatable engineering lifecycle using `vm-provisioner` commands:
1. **Data Setup & Validation**: `validate-site` and `render-iso --render-only` (dry run).
2. **Single-Command Creation**: `create <site> --stream --wait` (automated zvol/VDI creation, image streaming, seed delivery, boot, and SSH discovery).
3. **Verification & Access**: SSH key connection (`ssh admin@<ip>`) and status checks (`vm-provisioner status <site>`).
4. **Ephemeral Development / Destroy Cycle**: `vm-provisioner destroy <site>` (explain data retention behavior, e.g. zvol preservation vs VDI removal).
5. **Clean-Slate Scrub**: Exact steps to completely wipe the zvol/dataset and recycled SSH host keys to test clean-slate re-installation.

### Section 5: Transitioning to the Production Path
Demonstrate how an ephemeral development VM transitions to a production node using the **2/3-Layer Deployment Model**:
* **Layer 1 (Host Machine)**: Base provisioning handled by `vm-provisioner`.
* **Layer 2 (Application Payload)**: Automated deployment scripts (`admin/deploy.sh`) deploying software to `/opt/<app>/`.
* **Layer 3 (Production Fleet Maintenance)**: Installing `updates-notify` on production nodes for background unattended security patching, mobile push notifications via `ntfy`, and conditional reboot coordination (omitted during rapid development and on air-gapped nodes).
* **Hardening Promotion**: Locking down passwords, enforcing SSH key-only access or Diceware proof-of-capture ceremonies, and scheduling storage snapshots.

---

## 4. Division of Responsibility: Guide vs. Main README

To keep documentation clean, scannable, and maintainable:
* **Hypervisor Setup Guides (`docs/<hypervisor>-setup.md`)**:
  Focus strictly on host-specific storage, networking, service accounts, and the minimal profile walkthrough.
* **Main `README.md`**:
  Maintains the global workstation setup, unified quickstart, and the **exhaustive Command & CLI Reference** covering every single subcommand and every available flag currently in the codebase.

---

## 5. Symbolic Placeholders Pattern (`<descriptive-name>`)

Never include hardcoded private IP addresses, environment-specific hostnames, or private subnets in documentation examples unless explicitly instructed. The only literal IPs ever allowed are RFC 5737 documentation ranges (e.g. `203.0.113.0/24` TEST-NET-3); even in "prohibited antipattern" example columns, use clearly fake values such as `203.0.113.10` or `<example-host>`.

### The Rule:
Always use uppercase or kebab-case symbolic reference names enclosed in angle brackets **`<...>`**.

### Standard Reference Names:
| Infrastructure Element | Standard Placeholder Syntax | Prohibited Antipattern |
| :--- | :--- | :--- |
| Hypervisor API endpoint | `<working-vm-host>` or `<hypervisor-ip>` | `203.0.113.10`, `<example-host>` |
| TrueNAS management host | `<truenas-host-ip>` | `203.0.113.20`, `<example-nas>` |
| Storage export host | `<nfs-storage-host>` | `203.0.113.20` |
| Gateway / Router IP | `<gateway-ip>` | `203.0.113.1` |
| Assigned / dynamic VM IP | `<assigned-ip>` | `203.0.113.106` |
| Network Subnet / CIDR | `<subnet-cidr>` | `203.0.113.0/24` |
| Physical network uplink | `<physical-nic>` | `<example-nic>`, `<example-nic-2>` |
| ZFS Storage Pool | `<pool>` | `<example-pool>`, `<example-host>` |

### Why This Pattern is Mandatory:
1. **Operator Clarity**: The angle brackets `<...>` immediately signal to a distracted reader that this value must be replaced with their own environment's actual configuration.
2. **Privacy & Security Hygiene**: Prevents accidental exposure of private home-lab, corporate, or staging network topologies in version-controlled documentation.
3. **Copy-Paste Safety**: An accidental copy-paste of `<working-vm-host>` will fail cleanly and immediately in terminal commands, rather than silently routing commands or API requests to a stale, unintended, or dead IP address.
