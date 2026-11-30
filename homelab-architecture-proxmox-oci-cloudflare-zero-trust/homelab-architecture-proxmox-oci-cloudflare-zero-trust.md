# My Home Lab Architecture: Proxmox, OCI and Cloudflare Zero Trust

## Introduction

My lab spans two sites: a Proxmox server at home and an Oracle Cloud Infrastructure (OCI) tenancy called `ocilabs`. Cloudflare Zero Trust ties them together. It provides DNS, a private mesh between the sites, a VPN for my laptop, and tunnels that publish web apps without opening a single port on my router.

On top of that network sits a **jump server** (JumpServer CE) in OCI. It is the one front door for SSH, RDP, database and web access to everything in both sites. Every login goes through single sign-on with Microsoft Entra ID.

This post walks through the whole design, layer by layer: what runs where, what each part is for, and how traffic actually flows. If you are building a similar hybrid lab, you can use it as a reference.

![Proxmox, OCI and Cloudflare Zero Trust architecture](images/homelab-architecture.png)

*The full architecture: homelab layer, Proxmox hypervisor layer, OCI tenancy and Cloudflare Zero Trust in the middle.*

## Design Goals

I built the lab around five rules:

1. **No inbound ports.** Neither the home router nor OCI exposes SSH, RDP or web ports to the internet. All access is outbound through Cloudflare.
2. **One identity.** Microsoft Entra ID (free tier) is the single sign-on provider, with MFA, for Cloudflare Access, Proxmox and published apps.
3. **One front door for privileged access.** Admin sessions go through the jump server, so they are authorised, recorded and auditable.
4. **Private site-to-site connectivity.** Homelab and OCI talk over private IP addresses as if they were one network.
5. **Everything as code.** Proxmox VMs and OCI resources are created from a GitLab repo with Terraform, Ansible and shell scripts.

## The Big Picture

The lab has three zones:

| Zone | Where | Address space | Role |
|---|---|---|---|
| Homelab | My home network | 192.168.1.0/24 | Proxmox VE 9 host with LXC containers and Oracle Database VMs |
| OCI tenancy `ocilabs` | Oracle Cloud | VCN 10.0.0.0/16 | Jump server (IAM / PAM), lab VMs, OCI mesh node, cloud services |
| Cloudflare Zero Trust | Cloudflare edge | — | DNS, mesh VPN, WARP client access, tunnels, Access policies |

Everything uses one domain, `scslabs.dpdns.org` (a free DigitalPlat domain delegated to Cloudflare). The Cloudflare Zero Trust team name is `scslabs`.

## Layer 1: The Homelab (Physical Network)

The home network is deliberately simple:

- **Main home router**: the ISP router and internet uplink.
- **TP-Link router configured as an extender**: gives the lab its own wired segment. A dedicated LAN cable runs from it to the Proxmox host, so lab traffic does not depend on Wi-Fi.
- **Smart switch**: managed switching for the lab LAN, ready for VLANs later.

Because all remote access goes out through Cloudflare, **no port forwarding is configured on either router**. If someone scans my home IP, there is nothing listening.

## Layer 2: The Physical Server

One physical server runs everything at home:

| Component | Spec | Used for |
|---|---|---|
| CPU | 12-core Intel Xeon | Runs many VMs and containers at once |
| Memory | 64 GB RAM | Enough for two Oracle databases plus a set of LXCs |
| SSD | 250 GB | Proxmox OS and fast disks for VMs and LXCs |
| HDD | 3 TB | Bulk storage, backups, ISO images, NFS share |
| External drives | 2 × 1 TB | Extra backup copies and archive |

The split is simple: **SSD for speed, HDD for capacity**. Database VMs with heavy I/O sit on the SSD. Backups and large files sit on the HDD.

## Layer 3: Proxmox VE 9 (Hypervisor)

Proxmox VE 9 runs two kinds of workloads: lightweight **LXC containers** for services and full **virtual machines** for Oracle Database.

### LXC containers

| Container | What it does |
|---|---|
| **Certificate Authority (CA)** | Internal CA built on HashiCorp Vault PKI at `ca.scslabs.dpdns.org`. Issues HTTPS certificates to internal apps over ACME. Proxmox (`pve01.scslabs.dpdns.org`) gets its certificate from it automatically. |
| **GitLab Runner** | Runs the pipelines in my private `homelab` GitLab repo. Terraform and Ansible jobs create Proxmox VMs and OCI resources from code. |
| **Immich** | Self-hosted photo and video library for the family. |
| **Homelab mesh node** | Runs Cloudflare's connector. It is the homelab end of the site-to-site mesh and routes 192.168.1.0/24 into Cloudflare. |

Why LXC for these? They are small Linux services that do not need their own kernel. Containers start in seconds and use a fraction of the RAM a VM would.

### Virtual machines

| VM | OS | Used for |
|---|---|---|
| **ol8db01** | Oracle Linux 8 | Primary Oracle Database lab |
| **ol8db02** | Oracle Linux 8 | Second Oracle Database for Data Guard, GoldenGate replication and migration testing |

Oracle Database gets full VMs because it needs its own kernel parameters, large shared memory and predictable storage. Having two database VMs lets me practise anything that needs a source and a target: Data Guard, refreshable clones, GoldenGate, ZDM-style migrations.

## Layer 4: The OCI Tenancy `ocilabs`

The cloud side lives in an OCI tenancy named `ocilabs`, on a VCN of 10.0.0.0/16.

| Resource | What it does |
|---|---|
| **Jump server (pam01, 10.0.1.8)** | JumpServer CE, the IAM and privileged-access gateway. It holds the asset inventory, accounts and permissions, and records every session. |
| **OCI mesh node** | Runs the Cloudflare connector on the OCI side. It routes 10.0.0.0/16 into the same mesh as the homelab. |
| **Lab VMs** | General OCI practice: compute, networking and database exercises. |
| **Cloud resources** | OCI services used from home too, such as Object Storage. |

### Why the jump server lives in OCI

I put the jump server in the cloud rather than at home for three reasons:

- **Always on.** If my home power or internet drops, I can still log in and reach the OCI side.
- **Central position.** Over the mesh it reaches both 10.0.0.0/16 and 192.168.1.0/24, so one console covers both sites.
- **Clean public entry point.** One hostname, published through a Cloudflare Tunnel, is the only way in for browser-based admin access.

## Layer 5: Cloudflare Zero Trust (The Glue)

Cloudflare does four jobs in this design.

### 1. DNS

All lab names resolve through Cloudflare DNS, public and private. I retired my Technitium DNS server, so there is one place to manage every record.

### 2. Mesh VPN (site-to-site)

The two mesh nodes, one LXC at home and one VM in OCI, each connect outbound to Cloudflare and advertise their subnet. Cloudflare stitches them into one private network:

- An OCI VM can reach `ol8db01` on its 192.168.1.x address.
- A homelab container can reach OCI Object Storage or an OCI VM on its 10.0.x.x address.

There is no IPsec tunnel and no public IP on either side. Both connectors only make outbound connections.

### 3. WARP client (remote access VPN)

My laptop runs the Cloudflare WARP client, enrolled in the `scslabs` Zero Trust team. With WARP on, the laptop joins the private network and can reach hosts in both sites directly, subject to Zero Trust policies. With WARP off, none of it is reachable.

### 4. Cloudflare Tunnel (public access)

For browser access without a VPN, web apps are published through Cloudflare Tunnel:

| Public name | Goes to | Protected by |
|---|---|---|
| `js.scslabs.dpdns.org` (diagram: `jump.scslabs.dpdns.org`) | JumpServer web UI on pam01 | Cloudflare Access + Entra ID SSO |
| `pve01.scslabs.dpdns.org` | Proxmox web UI | Cloudflare Access + Entra ID SSO |

Cloudflare Access sits in front of every published app. A visitor must sign in with Entra ID and pass MFA before Cloudflare even forwards the request to my server.

## How Traffic Flows

Here are the four paths you will see in the diagram, step by step.

### Flow 1: Admin from anywhere through the jump server

1. I open `https://js.scslabs.dpdns.org` in a browser.
2. Cloudflare Access redirects me to Entra ID. I sign in and approve MFA.
3. Cloudflare forwards the request through the tunnel to JumpServer on pam01.
4. JumpServer shows only the assets I am authorised for.
5. I open a session to, say, `ol8db01`. JumpServer connects over the mesh to 192.168.1.x and records the session.

On a Mac, the JumpServer desktop client (the `Client_5_2_1_aarch64.dmg` build for Apple Silicon) lets the web portal open sessions in native SSH and RDP apps.

### Flow 2: Direct private access with WARP

1. I turn on WARP on the laptop.
2. The laptop joins the Zero Trust network.
3. I SSH straight to a private IP in either site. Zero Trust policies decide what is allowed.

I use this for heavy work like file transfers and database tools, and keep the jump server for audited admin sessions.

### Flow 3: Site-to-site

1. A job on an OCI VM connects to `ol8db02` on 192.168.1.x.
2. The OCI mesh node sends the packet into Cloudflare.
3. Cloudflare delivers it to the homelab mesh node, which forwards it on the LAN.

This is what makes hybrid exercises possible, such as replicating from a home database to OCI or backing up home VMs to Object Storage.

### Flow 4: Internal HTTPS

1. An internal app requests a certificate from `ca.scslabs.dpdns.org` over ACME.
2. Vault PKI issues it, and the app renews automatically.
3. Devices that trust my root CA see a valid padlock on internal names.

## Identity and Access Model

| Layer | Who decides | How |
|---|---|---|
| Can I reach the app at all? | Cloudflare Access | Entra ID SSO + MFA, policy per application |
| Can I reach the private network? | Cloudflare Zero Trust | WARP device enrolment + network policies |
| Which servers can I open sessions to? | JumpServer | Users, assets, accounts and authorisation rules |
| What did I do there? | JumpServer | Session recording and command audit |

Identity is checked at the edge first and again at the jump server. A stolen password alone gets an attacker nowhere, because MFA comes before anything reaches my network.

## Automation

The `homelab` repo in GitLab holds:

- **Terraform** for OCI resources (VCN, subnets, compute) and Proxmox VMs.
- **Ansible** for configuring hosts after they boot: packages, users, Oracle prerequisites.
- **Shell scripts** for Proxmox chores, such as downloading cloud images and building cloud-init templates.

The GitLab Runner LXC executes these pipelines from inside the homelab. That means it can reach Proxmox locally and OCI over the API without storing credentials on my laptop.

## Backups

- VM and LXC backups go to the **3 TB HDD**.
- Copies go to the **external drives** for a second medium.
- An off-site copy can go to **OCI Object Storage** over the mesh, which completes the 3-2-1 rule: three copies, two media, one off-site.

## Lessons Learned

- **Outbound-only connectivity changes everything.** With Cloudflare connectors there is no VPN appliance to patch and no port to forward.
- **Put the jump server where it is always up.** Running it in OCI means home outages do not lock me out of the cloud side.
- **LXC for services, VMs for databases.** Containers keep the RAM free for Oracle.
- **Run your own CA early.** Once the internal CA issued certificates over ACME, every new app got HTTPS for free.
- **Write the architecture down.** A diagram and a reference doc save hours when something breaks or you rebuild.

## What's Next

- Segment the lab LAN into VLANs on the smart switch (management, databases, apps).
- Add the Proxmox UI and the Oracle databases to JumpServer as assets.
- Move more apps behind Cloudflare Access and retire any remaining direct logins.
- Automate the off-site backup copy to OCI Object Storage.

## Conclusion

This architecture gives me one private network across home and cloud, with no open ports and one identity everywhere. Every privileged session goes through an audited front door. Proxmox carries the heavy Oracle work at home, OCI hosts the always-on access layer, and Cloudflare Zero Trust connects them.

If you are starting your own hybrid lab, begin with identity and the Cloudflare connectors. Everything else plugs in on top.
