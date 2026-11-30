# Home Lab Rebuild Runbook: Rebuilding My Proxmox + OCI Lab from Scratch

## Introduction

A homelab is never finished, and sooner or later you rebuild it: a dead SSD, a messy network you want to redo, or a fresh start with lessons learned. The worst way to rebuild is from memory.

This runbook is the order I follow to rebuild my lab: a Proxmox server at home, connected privately to Oracle Cloud Infrastructure (OCI) through Cloudflare Zero Trust, with Microsoft Entra ID for single sign-on and GitLab + Terraform + Ansible for automation.

The rule behind the order is simple: **identity first, network second, everything else on top.** Each phase depends on the one before it.

| Phase | What you build | Depends on |
|---|---|---|
| 0 | Prerequisites and backups | — |
| 1 | Accounts, identity, secrets | Phase 0 |
| 2 | Physical network and Proxmox | Phase 1 |
| 3 | Cloudflare Zero Trust networking | Phases 1–2 |
| 4 | OCI side | Phases 1, 3 |
| 5 | Automation | Phases 1–4 |
| 6 | Apps, TLS and Access | Phases 3–5 |
| 7 | Monitoring and alerts | Phase 6 |
| 8 | Backups and validation | All |

## Lab Architecture at a Glance

```
          You (laptop / phone)
                 |  WARP client + Entra ID SSO + MFA
                 v
        Cloudflare Zero Trust (team: scslabs)
   +-------------+---------------------------+
   | Access      | Tunnel (cloudflared)      | Mesh / private routes
   | (SSO gate)  | public apps               | home lab <-> OCI
   v             v                           v
 Proxmox (home lab)  <------ private ------>  OCI (hub VCN 10.0.0.0/16)
 VMs, containers, DBs                         VMs, Object Storage
        ^                                         ^
        +---- GitLab CI -> Terraform + Ansible ---+
                   ^              |
             Doppler (secrets)    v
             GitGuardian (scan)   Grafana Cloud / Better Stack -> ntfy
```

## Phase 0: Before You Start

Rebuilding is only painless if you prepared before things broke. Make sure these exist and are current:

- [ ] VM backups from Proxmox Backup Server, with a copy off-site in OCI Object Storage
- [ ] The GitLab homelab repo is up to date (Terraform, Ansible, scripts, docs)
- [ ] KeePass database copied to a second device
- [ ] An export of Doppler secrets
- [ ] Cloudflare tunnel token and zone ID stored in KeePass
- [ ] An up-to-date list of lab applications and the draw.io network diagram
- [ ] Proxmox VE ISO written to a USB stick

> **Tip:** if any item is missing today, fix it before you need it. A runbook without backups is just a wish list.

## Phase 1: Accounts, Identity and Secrets

Set up logins and secrets first, so every later step can use SSO and stored secrets instead of typed passwords.

1. **KeePass** – restore the database. Generate a unique password for every account; never reuse one.
2. **Microsoft Entra ID (Free)**
    - Create the tenant admin and a separate **break-glass** admin with a long random password.
    - Enforce MFA. On the free tier use **per-user MFA (Enforced)** for an MFA prompt on every sign-in, or Security Defaults for a lighter setup (you can't use both).
    - Register Microsoft Authenticator (and a backup method) at `https://aka.ms/mysecurityinfo`.
3. **Cloudflare** – confirm the domain zone is active and create a scoped API token: *Zone → DNS → Edit* for that zone only.
4. **Cloudflare Zero Trust** – create the team, add Entra ID as a login method, set a sensible session duration (8–24 h).
5. **Email Routing** – recreate the forwarding address used for lab alerts and sign-ups.
6. **Doppler** – recreate the project and environments; load secrets (Cloudflare token, OCI API key, DB passwords).
7. **GitGuardian** – connect your Git provider so every push is scanned for leaked secrets.

**Check:** you can sign in to Cloudflare Zero Trust with Entra ID and get an MFA prompt.

## Phase 2: Physical Network and Proxmox

Get the host up on a planned network before creating any VM. Re-addressing later is painful.

### 2.1 Plan IPs and VLANs on paper

| VLAN | Subnet | Purpose |
|---|---|---|
| 10 MGMT | 192.168.10.0/24 | Proxmox UI, switch, tunnel connectors |
| 20 LAB | 192.168.20.0/24 | Lab VMs |
| 30 STORAGE | 192.168.30.0/24 | NAS / NFS, backups |
| 40 HOME | 192.168.1.0/24 | Family devices (kept separate) |
| 50 IoT/Guest | 192.168.50.0/24 | TVs, smart devices |

### 2.2 Switch and Proxmox install

1. Create the VLANs on the smart switch and make the Proxmox port a trunk.
2. Install Proxmox VE on the SSD with a static IP in MGMT.
3. Post-install:

```bash
# Use the no-subscription repository, then update
apt update && apt full-upgrade -y
```

4. Make the bridge VLAN-aware (`vmbr0` → *VLAN aware* in the network settings).
5. Add storage: the large HDD and external drives (LVM-thin for VMs, a directory for backups).

### 2.3 Harden Proxmox

- Enable TOTP 2FA on `root@pam` and create a named admin user for daily work.
- Enable the Proxmox firewall and allow ports 8006 and 22 only from MGMT and the tunnel connector. **Add the allow rule before enabling the firewall** or you lock yourself out.
- Optional: an **OPNsense** VM to route and firewall between VLANs.

### 2.4 VM templates

Build cloud-init templates (Ubuntu, Oracle Linux) from official cloud images so every later VM is a clone in seconds.

## Phase 3: Cloudflare Zero Trust Networking

Cloudflare is my only DNS (internal and public), my VPN, and the layer that publishes apps. No ports are open on the home router.

1. **Tunnel** – install `cloudflared` in a small LXC/VM on MGMT (not on the Proxmox host itself) and create the tunnel.
2. **Private network routes** – advertise only the MGMT, LAB and STORAGE ranges. Never the HOME or IoT ranges.
3. **WARP client** – enroll your devices. In *Split Tunnels*, make sure the lab and OCI ranges go through WARP (remove `192.168.0.0/16` from the default exclude list, or switch to include mode).
4. **Mesh** – the OCI-side connector (Phase 4) completes home lab ↔ OCI routing.
5. **DNS** – internal names as DNS-only records, e.g. `pve.int.example.com → 192.168.10.x`, or Gateway resolver policies so private names resolve only for WARP users.
6. **Gateway network policies** – allow your identity to admin IPs and ports; block everyone else.
7. **Proxmox stays private** – reachable over WARP only, or (if public) behind an Access policy requiring Entra login + MFA + a WARP-connected device.
8. **Fallback** – keep LAN access to the Proxmox IP and a second path (e.g. a Tailscale node) for when the tunnel is down.

**Check:** with WARP on, the Proxmox UI opens by private IP; with WARP off from mobile data, it does not.

## Phase 4: OCI Side

Build OCI with Terraform from Phase 5 where possible. These are the pieces and their order.

1. **Compartments and IAM** – a lab compartment, an admin group, and an API key for Terraform (stored in Doppler).
2. **Hub VCN** – `10.0.0.0/16` with public and private subnets. Plan spoke VCNs (`10.1.0.0/16`, `10.2.0.0/16`) attached via a DRG now, so you never re-address.
3. **Mesh connector VM** in the hub private subnet. Enable **skip source/destination check** on its VNIC so it can forward traffic.
4. **Route tables** – home lab ranges (`192.168.10.0/24`, `.20`, `.30`) → the connector VM's private IP.
5. **Security lists / NSGs** – allow those ranges only on the ports you need.
6. **DNS** – point VMs at Cloudflare and test that home lab names resolve.
7. **Object Storage bucket** for off-site backups.

**Check:** an OCI VM can ping a home lab VM, and the reverse.

## Phase 5: Automation

Once GitLab and Terraform are wired up, every future rebuild is mostly `terraform apply` plus an Ansible run.

1. **GitLab** – clone the homelab repo and register a GitLab Runner (an LXC on the LAB VLAN).
2. **HCP Terraform** – workspaces for `oci` and `proxmox`, connected to the repo, with sensitive variables fed from Doppler.
3. **Terraform** – OCI networking and compute (Phase 4), Proxmox VMs cloned from the cloud-init templates.
4. **Ansible** – base hardening, Docker, Grafana Alloy agent, application roles.
5. **CI pipeline:**

```
lint  ->  secret / IaC scan (GitGuardian, Trivy)  ->  terraform plan  ->  manual approve  ->  apply  ->  ansible
```

## Phase 6: Apps, TLS and Access

Every app gets a real TLS certificate and sits behind Entra SSO with MFA.

1. **Proxmox certificate** – Proxmox has ACME built in. Add a Let's Encrypt account and the **Cloudflare DNS plugin** (with your scoped API token), then order a certificate for `pve.int.example.com`. The DNS-01 challenge works even though the host is private.
2. **Reverse proxy** – Nginx Proxy Manager or Traefik with a wildcard `*.int.example.com` certificate, so internal apps get HTTPS without ports in URLs.
3. **Docker apps** – start with `traefik/whoami` (shows the headers Cloudflare passes, including the authenticated email), Uptime Kuma, Homepage, CloudBeaver and iperf3.
4. **Public apps** – a tunnel public hostname plus an Access application:
    - Include: your email
    - Require: Authentication Method = **mfa**
    - Require: **Gateway** (WARP-connected) for admin UIs
5. **Edge protection** – a WAF country rule, rate limiting on login pages, Bot Fight Mode, SSL **Full (strict)**.
6. **External services** – MongoDB Atlas (tight IP allow-list), Grafana Cloud, Better Stack, ntfy.

## Phase 7: Monitoring and Alerts

Inside checks, outside checks, one alert channel.

| Layer | Tool | What it watches |
|---|---|---|
| Metrics and logs | Grafana Cloud + Grafana Alloy agent | CPU, memory, disk, logs from Proxmox and OCI VMs |
| Internal health | Uptime Kuma | Gateways, mesh connectors, Proxmox, OCI VMs, TLS expiry |
| External uptime | Better Stack | Public URLs (keyword check on the Access login page) |
| Platform events | Cloudflare Notifications | Tunnel down, Access login failures |
| Alert delivery | ntfy + email | Everything above, to the phone |

Set at least one alert for **"mesh link down"**; it is the single failure that breaks the most things.

## Phase 8: Backups and Validation

### Backups

1. **Proxmox Backup Server** as a VM, writing to the large HDD; nightly jobs for all VMs.
2. A weekly copy of backups to **OCI Object Storage** (3-2-1 rule: three copies, two media, one off-site).
3. Also back up `/etc/pve`, the tunnel configuration and the KeePass file.

### Validation checklist

The rebuild is done when every box is ticked:

- [ ] WARP on: Proxmox UI opens by private name with a valid certificate
- [ ] WARP off: Proxmox is unreachable from outside
- [ ] A public app asks for Entra password + MFA before loading
- [ ] An OCI VM pings a home lab VM and back over the mesh
- [ ] iperf3 between home and OCI gives the expected throughput
- [ ] A test alert reaches ntfy on the phone
- [ ] A VM restore from backup actually works
- [ ] The application list and network diagram are updated

## Lessons Learned

- **Identity before infrastructure.** With SSO and secrets in place first, nothing in later phases needs a typed password.
- **Plan addresses once.** VLANs and OCI CIDRs chosen on paper save a painful re-addressing later.
- **No open ports.** Cloudflare Tunnel and WARP mean the home router exposes nothing.
- **Keep a back door.** Local LAN access and a second remote path save you when the tunnel breaks.
- **Test restores, not just backups.** A backup you have never restored is a hope, not a backup.

## Conclusion

With this order, a full rebuild becomes predictable: accounts and MFA, then the network and Proxmox, then Cloudflare and OCI, then automation, apps, monitoring and backups. Once Phase 5 is in place, most of the lab comes back with `terraform apply` and an Ansible run.

*Next in the series: adding a PAM layer (JumpServer / OpenBao) and VLAN segmentation with OPNsense.*
