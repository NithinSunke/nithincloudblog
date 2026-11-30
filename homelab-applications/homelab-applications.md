# My Homelab Applications: The Tools I Use and What Each One Does

Every application in my Proxmox + OCI homelab, with its URL, login account and purpose. Passwords are never published; they live in KeePass.

## Virtualization and cloud

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Proxmox VE | https://<proxmox-host>:8006 (private, over WARP) | root@pam / Entra SSO | Home lab hypervisor: VMs and cloud-init templates |
| Oracle Cloud (OCI) | https://cloud.oracle.com | — | Cloud side of the lab (VCN 10.0.0.0/16) |

## Networking and DNS

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Cloudflare | https://dash.cloudflare.com | — | DNS for public and internal names (scslabs.dpdns.org), Tunnel, Email Routing |
| Cloudflare Zero Trust | https://one.dash.cloudflare.com | Team: scslabs | Mesh VPN home lab ↔ OCI, WARP client access, Access policies |
| Tailscale | https://login.tailscale.com/admin | — | Earlier private link home lab ↔ OCI; backup access path |
| Email (forwarded) | Cloudflare Email Routing | nsunke@scslabs.dpdns.org | Lab email address for alerts and sign-ups |

## Identity and security

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Microsoft Entra ID (Free) | https://entra.microsoft.com | — | SSO with MFA for Cloudflare-published apps and Proxmox |
| GitGuardian | https://dashboard.gitguardian.com | — | Secret scanning for Git repositories |
| Doppler | https://dashboard.doppler.com | — | Secrets management for automation and apps |
| KeePass | Local app | — | Password manager (the only place passwords live) |

## Automation

| Application | URL | Username | What I use it for |
|---|---|---|---|
| GitLab | https://gitlab.com/learnvthnithin/homelab | learnvthnithin | Homelab repo; CI provisions Proxmox VMs and OCI resources |
| HCP Terraform | https://app.terraform.io | nithinsunke | Infrastructure as code and remote state |
| Ansible / shell scripts | In the GitLab repo | — | Configuration and lab automation |

## Monitoring and alerts

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Better Stack | https://betterstack.com | scslabs0712@gmail.com | Uptime monitoring of public web apps |
| Grafana Cloud (Free) | https://grafana.com | — | Metrics and logs |
| ntfy | https://ntfy.sh | Nithinsunke | Push notifications to my phone |

## Databases

| Application | URL | Username | What I use it for |
|---|---|---|---|
| MongoDB Atlas (Free) | https://cloud.mongodb.com | scslabs0712@gmail.com | Free MongoDB cluster for labs |
| CloudBeaver Community | http://<host>:8978 | — | Web-based database client |

## Docs, diagrams and tools

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Notion | https://www.notion.so | — | Notes and runbooks |
| draw.io | https://app.diagrams.net | — | Architecture diagrams |
| IT-Tools | https://it-tools.tech | — | Everyday utilities (case converter, encoders, generators) |

## AI assistants

| Application | URL | Username | What I use it for |
|---|---|---|---|
| Claude Pro | https://claude.ai | — | Coding, docs and troubleshooting |
| Gemini Pro | https://gemini.google.com | — | AI assistant |
| ChatGPT (Free) | https://chatgpt.com | — | AI assistant |
| Perplexity (Free) | https://www.perplexity.ai | — | AI search |

## How It Fits Together

Design in draw.io/Notion → code in GitLab (GitGuardian scans) → secrets from Doppler → deploy with HCP Terraform and Ansible → publish via Cloudflare Tunnel + Access (Entra ID + MFA) → monitor with Grafana Cloud and Better Stack, alerts to ntfy.
