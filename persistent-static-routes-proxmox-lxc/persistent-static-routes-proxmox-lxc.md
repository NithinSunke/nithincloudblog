## Overview

I needed every Proxmox LXC container to have two extra routes, `100.64.0.0/10` and `10.0.0.0/16` via `192.168.1.5`, for Cloudflare WARP mesh return traffic. My first attempt, a script in `/etc/network/if-up.d/`, silently did nothing. This post explains why and covers four methods that do work.

| Item | Value |
| --- | --- |
| Platform | Proxmox VE, Debian/Ubuntu LXC containers |
| Routes | `100.64.0.0/10` and `10.0.0.0/16` via `192.168.1.5` |
| Recommended method | systemd oneshot service inside the container |

## Why the if-up.d Script Didn't Run

```bash
root@ca:~# ip route
default via 192.168.1.1 dev eth0 proto static
192.168.1.0/24 dev eth0 proto kernel scope link src 192.168.1.8
```

The script existed, but the routes weren't there. The reasons:

- Scripts in `if-up.d` only run when **ifupdown** brings up an interface. Many container templates use **systemd-networkd** instead.
- Even with ifupdown, the script only runs the next time the interface is brought up, not when you create it.
- Proxmox manages the container's network configuration from the CT's network settings and rewrites it. Edits to the main file can be lost.

## Step 1: Identify the Init System and Network Manager

```bash
ps -p 1 -o comm=                                  # systemd or init/openrc
systemctl is-active networking systemd-networkd  # which network manager is running
which ip                                          # /usr/sbin/ip or /sbin/ip
```

Debian and Ubuntu LXCs run **systemd as PID 1**, just like a VM, so systemd services work normally. Even unprivileged containers can change routes in their own network namespace.

## Step 2: Test the Routes Without Making Them Permanent

```bash
ip route replace 100.64.0.0/10 via 192.168.1.5
ip route replace 10.0.0.0/16 via 192.168.1.5
ip route get 100.96.0.1
```

Confirm the application works before you make anything permanent.

## Method 1: systemd Oneshot Service (recommended)

This works whether the container uses ifupdown or systemd-networkd.

```bash
cat > /etc/systemd/system/warp-routes.service <<'EOF'
[Unit]
Description=Return routes for WARP mesh via 192.168.1.5
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/sbin/ip route replace 100.64.0.0/10 via 192.168.1.5
ExecStart=/usr/sbin/ip route replace 10.0.0.0/16 via 192.168.1.5
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now warp-routes
systemctl status warp-routes --no-pager
ip route
```

Use the path from `which ip` in the `ExecStart` lines.

## Method 2: systemd-networkd Drop-in

If `systemd-networkd` is active, add routes natively with a drop-in file, which Proxmox won't overwrite:

```bash
mkdir -p /etc/systemd/network/eth0.network.d
cat > /etc/systemd/network/eth0.network.d/warp.conf <<'EOF'
[Route]
Destination=100.64.0.0/10
Gateway=192.168.1.5

[Route]
Destination=10.0.0.0/16
Gateway=192.168.1.5
EOF
systemctl restart systemd-networkd
```

## Method 3: Alpine (OpenRC) Containers

Alpine doesn't use systemd. Use a `local.d` start script instead:

```bash
cat > /etc/local.d/warp-routes.start <<'EOF'
#!/bin/sh
ip route replace 100.64.0.0/10 via 192.168.1.5
ip route replace 10.0.0.0/16 via 192.168.1.5
EOF
chmod +x /etc/local.d/warp-routes.start
rc-update add local default
```

<div class="note warn"><strong>Don't mix methods</strong>Running Method 3 on a systemd container fails with "No such file or directory" and "rc-update: command not found". That's harmless, but it means you picked the wrong method. Check PID 1 first.</div>

## Method 4: Proxmox Hook Script (managed from the host)

To manage routes centrally without changing anything inside the containers, attach a hook script that runs after each container starts.

```bash
mkdir -p /var/lib/vz/snippets
cat > /var/lib/vz/snippets/warp-routes.sh <<'EOF'
#!/bin/bash
# $1 = CTID, $2 = phase
if [ "$2" = "post-start" ]; then
  sleep 5
  pct exec "$1" -- ip route replace 100.64.0.0/10 via 192.168.1.5
  pct exec "$1" -- ip route replace 10.0.0.0/16 via 192.168.1.5
fi
EOF
chmod +x /var/lib/vz/snippets/warp-routes.sh

pct set <CTID> --hookscript local:snippets/warp-routes.sh
```

Attach it to every container in one go:

```bash
for ct in $(pct list | awk 'NR>1 {print $1}'); do
  pct set "$ct" --hookscript local:snippets/warp-routes.sh
done
```

## Step 3: Verify After a Reboot

```bash
pct reboot <CTID>          # on the Proxmox host
pct exec <CTID> -- ip route
pct exec <CTID> -- ip route get 100.96.0.1   # via 192.168.1.5
```

## Clean Up

Remove the script that never ran:

```bash
rm -f /etc/network/if-up.d/warp-routes
```

## Which Method to Use

| Situation | Method |
| --- | --- |
| A few Debian or Ubuntu LXCs | 1: systemd service |
| Container uses systemd-networkd | 2: networkd drop-in |
| Alpine containers | 3: OpenRC `local.d` |
| Many containers, central control | 4: Proxmox hook script |
| Your router supports static routes | Skip all of these and add the route on the router |

## Best Practices

- **Check PID 1 and the network manager first.** Most "my route didn't stick" problems come from using a method for the wrong init system.
- **Use `ip route replace`** so the scripts are idempotent and safe to rerun.
- **Use full binary paths** in systemd units (`/usr/sbin/ip`).
- **Don't edit the Proxmox-managed `/etc/network/interfaces`** inside a container. Use drop-ins or services instead.
- **Bake the change into your container template** or automation (Ansible, a cloud-init-style script), so new containers get it.
- **Prefer a single router route** when the router supports it. It's one change for the whole LAN.
- **Reboot to test.** A route that only works until the next restart is a future outage.
