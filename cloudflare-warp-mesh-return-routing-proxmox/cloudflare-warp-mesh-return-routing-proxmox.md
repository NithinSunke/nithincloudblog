## Overview

With Cloudflare WARP connected, I could reach my Proxmox host and some homelab servers, but a few VMs and LXC containers wouldn't respond. The WARP settings were fine. The problem was **asymmetric routing**: requests reached the servers through the mesh node, but the replies went to the wrong gateway.

| Item | Value |
| --- | --- |
| LAN | 192.168.1.0/24, router 192.168.1.1 |
| WARP mesh node | 192.168.1.5 (advertises the LAN to Cloudflare) |
| WARP client range | 100.64.0.0/10 (CGNAT range used by WARP devices) |
| Extra routed range | 10.0.0.0/16 (remote network behind the mesh) |
| Hypervisor | Proxmox VE (VMs and LXC containers) |

## The Symptom

- From a WARP-connected laptop: the Proxmox host at `192.168.1.10` **works**.
- A Docker VM at `192.168.1.16` and an LXC at `192.168.1.8` **time out**.
- The same machines work fine from inside the LAN.

## How the Traffic Flows

1. The laptop (WARP address in `100.64.0.0/10`) sends a request to `192.168.1.16`.
2. Cloudflare delivers it to the **mesh node, 192.168.1.5**, which forwards it onto the LAN. The source address is still the WARP address.
3. The server replies to `100.x.x.x`. It has no specific route for that range, so it sends the reply to its **default gateway, 192.168.1.1**.
4. The router doesn't know about the WARP range either. It drops the reply, or sends it out to the internet, where it's lost.

The Proxmox host worked because it **already had return routes**:

```text
# /etc/network/interfaces on the Proxmox host
auto vmbr0
iface vmbr0 inet static
        address 192.168.1.10/24
        gateway 192.168.1.1
        bridge-ports nic0
        post-up ip route add 10.0.0.0/16 via 192.168.1.5 || true
        post-up ip route add 100.64.0.0/10 via 192.168.1.5 || true
```

The VMs and containers on that host don't inherit the host's routes. Each guest has its own routing table.

## Step 1: Confirm the Diagnosis

On a guest that fails:

```bash
ip route
ip route get 100.96.0.1
```

If the output shows `via 192.168.1.1`, replies to WARP clients go to the router, which confirms the problem. It should show `via 192.168.1.5`.

To be sure, watch the guest while you connect from the WARP laptop:

```bash
tcpdump -ni any 'port 8181 or icmp'
```

If incoming packets from `100.x.x.x` appear, but the client still times out, the reply path is broken.

## Step 2: Choose Where to Fix It

### Option A: Static route on the router (recommended)

Add one route on the LAN router:

| Destination | Mask | Gateway |
| --- | --- | --- |
| 100.64.0.0 | 255.192.0.0 (/10) | 192.168.1.5 |
| 10.0.0.0 | 255.255.0.0 (/16) | 192.168.1.5 |

Every device on the LAN is then fixed at once, including devices you add later.

<div class="note warn"><strong>Router limitation</strong>Some consumer routers drop this "hairpin" traffic, where a reply enters and leaves through the same LAN interface. If it still fails after you add the route, use Option B.</div>

### Option B: Routes on each guest

Test without making a permanent change first:

```bash
ip route replace 100.64.0.0/10 via 192.168.1.5
ip route replace 10.0.0.0/16 via 192.168.1.5
ip route get 100.96.0.1     # should now say: via 192.168.1.5
```

Retry from the WARP client. When it works, make the routes permanent with the method that matches the guest:

**Ubuntu VM with netplan** (`/etc/netplan/*.yaml`, under the interface):

```yaml
      routes:
        - to: default
          via: 192.168.1.1
        - to: 100.64.0.0/10
          via: 192.168.1.5
        - to: 10.0.0.0/16
          via: 192.168.1.5
```

```bash
sudo netplan try && sudo netplan apply
```

**Debian VM with ifupdown** (`/etc/network/interfaces`):

```text
        post-up ip route replace 100.64.0.0/10 via 192.168.1.5
        post-up ip route replace 10.0.0.0/16 via 192.168.1.5
```

**LXC containers:** Proxmox regenerates the container's network configuration, so use a systemd unit. The next post covers this in detail.

## Step 3: Docker Hosts

Docker publishes ports through iptables DNAT and the `FORWARD` chain. With the return route in place, published ports normally work. If they don't, allow the WARP range explicitly:

```bash
iptables -I DOCKER-USER -s 100.64.0.0/10 -j ACCEPT
```

To make that rule persistent, use `iptables-persistent` or your firewall tool.

## Step 4: Verify

From the WARP-connected laptop:

```bash
ping -c3 192.168.1.16
nc -vz 192.168.1.16 8181
curl -I http://192.168.1.16:8181/ords/
```

On each guest:

```bash
ip route get 100.96.0.1     # via 192.168.1.5
```

## Best Practices

- **Fix routing centrally** on the router when you can. Per-host routes get forgotten on new VMs.
- **If you use per-host routes, bake them into templates** (cloud-init, LXC templates, or Ansible), so every new guest gets them.
- **Don't run the mesh node or WARP Connector on a busy Docker host.** Use a small dedicated VM or LXC.
- **Document the routed ranges** (`100.64.0.0/10`, `10.0.0.0/16`), and keep them identical everywhere.
- **Use `ip route replace`** instead of `add`. It's idempotent and doesn't fail when the route already exists.
- **Test with `ip route get`** after every change, and after a reboot.
- **Remember the firewall layers:** the Proxmox datacenter, node and VM firewalls can all drop traffic too.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Proxmox host works, guests don't | Only the host has return routes | Add the routes on guests or on the router |
| Packets arrive (tcpdump), no reply reaches the client | Reply sent to the default gateway | Route `100.64.0.0/10` via the mesh node |
| Routes disappear after a reboot | Added with `ip route` only | Make them persistent (netplan, ifupdown or systemd) |
| Docker port still fails | FORWARD/DOCKER-USER policy | `iptables -I DOCKER-USER -s 100.64.0.0/10 -j ACCEPT` |
| Router route added, still fails | Router drops hairpin traffic | Use per-guest routes |
