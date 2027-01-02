# Architectural & Operational Anti-Patterns

This document logs rejected patterns, architectural traps, and false assumptions discovered across the `bag-of-skills` / `bag-of-parts` platform, along with the approved alternatives.

---

### 1. The Monolithic AGENTS.md Junk Drawer

- **The Anti-Pattern:** Dumping detailed build scripts, installer functions, and multi-step deployment algorithms into `AGENTS.md`.
- **Why It Fails:** `AGENTS.md` is loaded into the LLM context window on **every single interaction across all repositories**. Stuffing specialized packaging runbooks into it burns context tokens continuously and pollutes the model's working memory during unrelated tasks.
- **Approved Alternative:** Keep `AGENTS.md` strictly focused on **lean universal invariants** (naming conventions, `jj` workflows, WSL topology, linter paths). Encapsulate specialized execution bundles inside on-demand **Agent Skills** (`skills/*/SKILL.md`), which are only summoned when actively needed.

---

### 2. Mutating Configurations with Raw `sed` Interpolation

- **The Anti-Pattern:** Using `sed -i "s/KEY=.*/KEY=$USER_INPUT/" config.file` to inject passwords, tokens, or paths.
- **Why It Fails:** If the value contains delimiters (`/`, `|`), ampersands (`&`), backslashes (`\`), or regex capture escapes (`\1`), `sed` either crashes, corrupts the file, or injects unintended text replacements into production secrets.
- **Approved Alternative:** Use an inert, literal-writing helper (e.g. Python standard library file manipulation with exact string replacement or dedicated CLI helpers).

---

### 3. Guessing Target Sites from Hostnames or Environment Variables

- **The Anti-Pattern:** Inferring deployment destinations or site profiles from `$(hostname)`, `$NODE_ENV`, or hidden `.last-used` state files.
- **Why It Fails:** Shell environment variables leak into unexpected subshells, hostnames change across containers and virtual machines, and hidden state leads to accidental deployments against the wrong environment.
- **Approved Alternative:** The Zero-Magic **`site-conf-pattern` standard**: strictly CLI argument `$1` first (supporting headless CI/CD), with an interactive numbered menu fallback. No guessing.

---

### 4. Coupling Application Software to Hypervisor Machine Provisioners

- **The Anti-Pattern:** Baking application-specific packages (Borgbackup, Gitea, databases), systemd application services, and network mounts directly into the base VM provisioner templates.
- **Why It Fails:** Creates tight coupling, prevents reusing the VM provisioner for minimal or air-gapped instances (like an offline Root CA), and forces destroying the virtual machine just to update application software.
- **Approved Alternative:** The **2/3-Layer Model**:
  - Layer 1 (`vm-provisioner`): Spins up a clean, running Linux host with SSH keys and networking.
  - Layer 2 (`app/deploy.sh`): Deploys the application code, runs tests, and manages services over SSH.
  - Layer 3 (`updates-notify`): Optional production fleet patch management and alerting.

---

### 5. Matching Virtual Network Interfaces by Kernel Device Name

- **The Anti-Pattern:** Writing Netplan or network configurations that match on predictable interface names (e.g. `set-name: eth0` or matching `enp0s3`).
- **Why It Fails:** Kernel device naming is non-deterministic across virtualization platforms (VirtIO PCI slot 3 in KVM is `enp0s3`, Xen VIF is `eth0`, bare metal is `eno1`). In addition, attempting to rename interfaces during boot triggers udev race conditions that prevent DHCP from running.
- **Approved Alternative:** Match interfaces strictly by **hardware MAC address** (`match: { macaddress: "..." }`) without forcing renames.

---

### 6. Using Cloud-Optimized Kernels on On-Premise Hypervisors

- **The Anti-Pattern:** Deploying cloud-kernel builds (like Debian's `debian-12-genericcloud-amd64`) onto local KVM or TrueNAS SCALE virtual machines.
- **Why It Fails:** Cloud kernels strip out physical PC hardware drivers (specifically AHCI/SATA storage controllers) to optimize for AWS EC2 and Azure. On hypervisors that attach NoCloud ISOs via virtual SATA CD-ROMs (`sata0`), the kernel cannot see the drive, and Cloud-Init never mounts `cidata.iso`, dropping the machine into an unconfigured state.
- **Approved Alternative:** Use the standard Debian `generic` kernel (`debian-12-generic-amd64.raw`), which includes the full driver tree.

---

### 7. Routine VCS, Linting & Repo Syncs Inside Long Design Threads

* **The Anti-Pattern:** Keeping a single high-cost reasoning thread (e.g., Gemini 3.8 Flash) alive across dozens of turns to execute routine `jj` snapshots, `ruff` formatting passes, small refactors, and `bag-of-skills` / `bag-of-parts` updates after the core logic is already written.
* **Why It Fails / Root Cause:** Agent loops re-send the entire accumulated conversation history on every tool call (`read_file`, `edit_file`, `jj status`). By turn 25–30, simple janitorial commands cost 10x–15x more in input tokens, and accumulated context noise degrades CLI accuracy on straightforward `jj` operations.
* **The Approved Pattern / Alternative:** Capture mid-feature cleanups and rule improvements as one-line imperative bullets in `STANDARDS-QUEUE.md` (`queue standard: <details>`), finish the core logic in the design thread, then open a **fresh thread** on a fast, low-cost CLI model (Mistral Small 4) to drain the queue, run `ruff`, and execute `mark it` / `ship it`.

---

### 8. Bidirectional Live Sync (Syncthing) of VCS Working Copies Between Isolated Machines

- **The Anti-Pattern:** Running Syncthing (or any bidirectional live file replication) directly over `.jj` / `.git` working copies on two machines that both run agents, when the domains have no direct network connection and GitHub/Wormhole is the only bridge.
- **Why It Fails / Root Cause:** `.jj`/`.git` stores contain mutable state (indexes, locks, store files). Two agents editing concurrently + bidirectional replication produces Syncthing conflict-copies *inside* the VCS store — silent corruption, not a visible error. Also, live-syncing working copies bypasses versioning: the receiving machine tests an unversioned, mid-thought state rather than a shipped one.
- **The Approved Pattern / Alternative:** Never sync a live working copy. Bridge **jj bundle artifacts and test reports** instead (e.g. a Syncthing-synced folder of `jj git bundle` files named by version/bookmark, plus a `reports/` directory). Bundles are append-only files, so bidirectional sync is harmless; the receiving agent does `jj git fetch` from the bundle and tests a versioned state. Wormhole is acceptable for one-time bootstrap hand-offs, not as the daily iteration loop. If a direct SSH path becomes available (VPN/jump host), prefer a real jj peer remote. See `PROBLEMS-FOR-FUTURE-ME.md` (2027-01-02) for the open client-distribution architecture decision.
