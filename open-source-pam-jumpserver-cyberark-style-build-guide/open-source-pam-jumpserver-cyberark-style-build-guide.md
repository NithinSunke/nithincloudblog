# CyberArk-Style PAM on Proxmox: A JumpServer Build Guide

CyberArk is the gold standard for Privileged Access Management, but it is far beyond a homelab budget. In this series I build the same core capabilities with open-source JumpServer CE on a single Proxmox VM: a credential vault, automatic password rotation, recorded sessions, approvals and a full audit trail.
## 1. What Privileged Access Management solves

Every environment has a handful of accounts that can do anything: `root`, `Administrator`, `SYS`, `SYSTEM`, `sa`. In most labs and many companies those passwords live in a spreadsheet, a shared note or someone's head. Anyone who knows them can log in from anywhere, and nobody can say afterwards who ran which command.

A PAM platform fixes this with four ideas:

- **Vault the credentials.** Privileged passwords and SSH keys are stored encrypted in one place, and humans don't need to know them.
- **Broker every session.** Admins log in to the PAM portal with MFA; the portal opens the session to the target and injects the credential.
- **Rotate automatically.** Passwords change on a schedule (or after every use), so a leaked password stops working quickly.
- **Record and audit everything.** Every SSH, RDP and database session is recorded, commands are logged, and risky commands can be blocked.

## 2. Mapping CyberArk to JumpServer

[JumpServer](https://github.com/jumpserver/jumpserver) is an open-source PAM and bastion host. Its Community Edition covers most of what CyberArk's core suite does:

| CyberArk component | JumpServer CE feature |
| --- | --- |
| Digital Vault | Account vault (encrypted credentials per asset) |
| CPM (password rotation) | Account automation: Change secret, Push account |
| PSM (session isolation and recording) | KoKo (SSH, databases) and Lion (RDP, VNC) session proxies |
| PVWA (web portal) | JumpServer web UI and web terminal |
| Account discovery | Gather accounts |
| Dual control and approvals | Tickets (multi-level flows are Enterprise only) |
| Conjur / AAM (app secrets) | Integration applications (REST API) |
| PTA / EPM | Not covered; pair with a SIEM such as Wazuh |

What you don't get without a CyberArk licence: behavioural threat analytics (PTA), Windows endpoint least privilege (EPM), certified compliance reporting, and the Enterprise-only JumpServer features such as advanced approval flows and HA clustering. For a homelab or a small team, the CE feature set is more than enough.

## 3. Architecture: everything on one VM

I keep it simple: one Ubuntu 24.04 VM on Proxmox, called **pam01**, runs JumpServer in Docker (the installer brings MariaDB, Redis and all JumpServer components with it).

| Item | Value |
| --- | --- |
| VM | pam01, Ubuntu 24.04 LTS |
| Size | 4 vCPU, 8 GB RAM, 100 GB SSD |
| IP (example) | 192.168.1.50 |
| Ports | 80/443 (web), 2222 (SSH gateway) |

The traffic path is always the same: **user → JumpServer (443 or 2222) → target** on 22 (Linux), 3389 (Windows), 1521 (Oracle) or 1433 (SQL Server). The targets accept admin logins only from pam01, so JumpServer becomes the only way in.

The trade-off of a single VM is that pam01 holds every privileged credential and is a single point of failure. Backups (section 5) are not optional.

## 4. The build, step by step

This series covers each step in its own post:

1. **Create the Proxmox VM and install JumpServer** — see [Install JumpServer CE on a Proxmox VM](../install-jumpserver-ce-on-proxmox-vm/install-jumpserver-ce-on-proxmox-vm.html).
2. **Users, groups and mandatory MFA** — see [Users and MFA in JumpServer](../jumpserver-users-mfa/jumpserver-users-mfa.html).
3. **Onboard assets and vault accounts.** Assets → Asset list → Create, one per target (Linux, Windows, Oracle, SQL Server). Organise them in nodes such as `/Prod/DB` and `/Lab/Linux`, then add each privileged account with its current password or key.
4. **Turn on rotation.** Accounts → Automation → *Change secret*: pick nodes and accounts, a 24-character password rule, a 30-day schedule, and run it once manually to confirm it succeeds. *Gather accounts* finds local accounts you haven't vaulted yet.
5. **Access policies and recording.** Permissions → Asset permissions: grant a user group a node and specific accounts, *Connect* only, within working hours. Add command filters that deny `rm -rf /`, `shutdown`, `DROP DATABASE` and `ALTER SYSTEM`, or set them to *Review* so an approver can allow them live. Recording is on by default.
6. **Expose it safely** — see [Exposing JumpServer with Cloudflare Tunnel and Let's Encrypt](../jumpserver-cloudflare-tunnel-lets-encrypt/jumpserver-cloudflare-tunnel-lets-encrypt.html).
7. **Reach OCI and the homelab from one console** — see [Zero-trust access to OCI and a homelab from one JumpServer](../zero-trust-oci-homelab-jumpserver/zero-trust-oci-homelab-jumpserver.html).

## 5. Hardening and backup checklist

Lock the PAM server down harder than anything it protects.

**Hardening**

- Put pam01 on its own VLAN; allow users and app servers to reach only 443 and 2222.
- On every target, allow SSH, RDP and database ports only from pam01's IP (ufw, Windows Firewall, or `tcp.invited_nodes` in Oracle's `sqlnet.ora`).
- OS SSH on pam01: key-only, `PermitRootLogin no`, `PasswordAuthentication no`.
- Enable `unattended-upgrades` and upgrade JumpServer monthly with `./jmsctl.sh upgrade`.
- Keep the recovery admin password offline.

**Backup**

- Nightly Proxmox vzdump of pam01 to an external disk (7 daily, 4 weekly).
- Daily `./jmsctl.sh backup_db` from cron, copied off the VM together with `/opt/jumpserver/config`. That folder holds the `SECRET_KEY`; without it the vault can't be decrypted after a rebuild.
- Copy session recordings off the VM, then test a restore to a scratch VM every quarter.

**Audit**

- Review Audits → Login logs, Session audit and Command records weekly.
- Send JumpServer syslog to a SIEM (Wazuh on Proxmox is free) for alerting.

## References

- [JumpServer on GitHub](https://github.com/jumpserver/jumpserver)
- [JumpServer v4 documentation](https://docs.jumpserver.org/zh/v4/en/)
- [JumpServer installer](https://github.com/jumpserver/installer)
