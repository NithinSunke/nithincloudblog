# Zero-Trust Access to OCI and a Homelab from One JumpServer

Part 5 of the PAM series. I move JumpServer to an OCI VM so it is always on, then use it as the only way into both my OCI private subnets and my Proxmox homelab: Cloudflare Access in front, Tailscale back to the house, and firewalls that trust nothing but JumpServer.
## 1. Why move JumpServer to OCI

A PAM server in the homelab goes down with the homelab: a power cut or a Proxmox upgrade and you can't reach anything. On OCI it is always on, it sits next to the cloud workloads, and the homelab becomes just another network behind it.

The zero-trust rules I follow:

- **No direct admin access to any target.** SSH, RDP and database ports accept connections only from JumpServer.
- **Verify identity twice.** Cloudflare Access before the portal, JumpServer password and MFA at the portal.
- **No inbound ports.** JumpServer has no public IP; the tunnel and Tailscale both connect outbound.
- **Least privilege, recorded.** Access per group and node, with time windows, rotated passwords and recorded sessions.

## 2. Architecture

| Layer | Component | Detail |
| --- | --- | --- |
| Users | Browser or SSH client | Cloudflare Access login, then JumpServer MFA |
| Entry | Cloudflare Tunnel | `pam.snvcloud.dpdns.org` → JumpServer, no public IP |
| PAM | JumpServer on OCI VM | Private subnet, e.g. 10.0.1.8 |
| OCI targets | VMs and DB systems | Private subnets; NSGs allow admin ports from 10.0.1.8 only |
| Home link | Tailscale | Subnet router in the homelab advertises 192.168.1.0/24 |
| Homelab targets | Proxmox VMs | ufw allows admin ports from JumpServer's Tailscale IP only |

## 3. Create the JumpServer VM on OCI

1. **Network:** a VCN with a private subnet (e.g. `10.0.1.0/24`), a NAT gateway for outbound internet, and a service gateway for Object Storage backups.
2. **Shape:** an x86 VM.Standard.E4/E5.Flex with 2 OCPU and 16 GB, or the Always Free Ampere A1 (up to 4 OCPU / 24 GB). A1 is ARM: before committing, check that the JumpServer installer pulls arm64 images for your version.
3. **Image:** Ubuntu 24.04, boot volume 100 GB, no public IP.
4. Reach it for setup through the OCI Bastion service or a temporary Cloudflare Tunnel.
5. Install JumpServer exactly as in [Install JumpServer CE](../install-jumpserver-ce-on-proxmox-vm/install-jumpserver-ce-on-proxmox-vm.html), with `DOMAINS=10.0.1.8,pam.snvcloud.dpdns.org`.

Then publish it with a Cloudflare Tunnel and Access as in [part 4](../jumpserver-cloudflare-tunnel-lets-encrypt/jumpserver-cloudflare-tunnel-lets-encrypt.html).

## 4. Connect OCI to the homelab with Tailscale

Tailscale works behind home NAT with no router port forwarding, which makes it the simplest link.

**On a small homelab VM (the subnet router):**

```bash
curl -fsSL https://tailscale.com/install.sh | sh
echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
sudo tailscale up --advertise-routes=192.168.1.0/24
```

Approve the route in the Tailscale admin console (Machines → the router → Edit route settings).

**On the JumpServer VM:**

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --accept-routes
ping 192.168.1.10   # a homelab host
```

**Lock it down with Tailscale ACLs** so only JumpServer can use the home route:

```json
{
  "tagOwners": { "tag:pam": ["autogroup:admin"] },
  "acls": [
    { "action": "accept", "src": ["tag:pam"], "dst": ["192.168.1.0/24:22,3389,1521,1433"] }
  ]
}
```

Tag the JumpServer node `tag:pam`. Other devices on your tailnet can no longer reach the homelab's admin ports.

Alternatives: plain WireGuard (the homelab peer dials out to the OCI VM, which needs UDP 51820 open), or OCI Site-to-Site VPN if you have a static public IP and an IPsec-capable router at home.

## 5. Make JumpServer the only way in

**OCI targets:** create an NSG `nsg-admin-from-pam` and attach it to every target VNIC:

| Direction | Source | Protocol / port |
| --- | --- | --- |
| Ingress | 10.0.1.8/32 | TCP 22 |
| Ingress | 10.0.1.8/32 | TCP 3389 |
| Ingress | 10.0.1.8/32 | TCP 1521 |
| Ingress | 10.0.1.8/32 | TCP 1433 |

Remove any older rules that allow these ports from `0.0.0.0/0` or the whole VCN.

**Homelab targets:** traffic from JumpServer arrives through the subnet router, so allow the router's LAN IP (the source after its NAT) and nothing else:

```bash
sudo ufw default deny incoming
sudo ufw allow from 192.168.1.5 to any port 22 proto tcp   # 192.168.1.5 = subnet router
sudo ufw enable
```

On Windows targets, scope the Remote Desktop firewall rule to the same IP. For Oracle, add `tcp.validnode_checking = yes` and `tcp.invited_nodes = (192.168.1.5, 10.0.1.8)` in `sqlnet.ora`.

## 6. Onboard both environments in JumpServer

1. Create nodes `/OCI/Linux`, `/OCI/DB`, `/Homelab/Linux`, `/Homelab/Windows`.
2. Add each target with its private IP (10.0.x.x or 192.168.1.x); JumpServer reaches homelab IPs through Tailscale automatically.
3. Vault the privileged accounts and enable *Change secret* rotation.
4. Grant groups access per node, for example `dba-team` → `/OCI/DB` and `/Homelab/DB`, connect only, working hours.

## 7. Prove it works

- From your laptop, `ssh opc@<oci-target>` and `ssh root@192.168.1.10` should **time out**.
- `https://pam.snvcloud.dpdns.org` should show the Cloudflare Access login first, then JumpServer.
- Through JumpServer, both an OCI and a homelab asset connect, and both sessions appear under **Audits → Session audit** with a replay.
- A blocked command such as `rm -rf /` is refused and logged.

## 8. Back up and monitor

- Daily `./jmsctl.sh backup_db` plus `/opt/jumpserver/config`, copied to an OCI Object Storage bucket with versioning (through the service gateway).
- Weekly boot volume backup policy on the JumpServer VM.
- JumpServer syslog to OCI Logging or a SIEM, with alerts on failed logins and blocked commands.

## References

- [Tailscale subnet routers](https://tailscale.com/kb/1019/subnets)
- [OCI network security groups](https://docs.oracle.com/en-us/iaas/Content/Network/Concepts/networksecuritygroups.htm)
- [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
- Previous: [Exposing JumpServer with Cloudflare Tunnel and Let's Encrypt](../jumpserver-cloudflare-tunnel-lets-encrypt/jumpserver-cloudflare-tunnel-lets-encrypt.html)
