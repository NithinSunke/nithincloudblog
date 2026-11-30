## Overview

A web app on my homelab (Oracle ORDS at `http://192.168.1.16:8181`) worked from every machine on the LAN, but not from my Mac. Safari showed **"Can't connect to the server"**. The server was healthy. The cause was **Cloudflare WARP** on the Mac. This post shows how to prove where traffic stops and how to fix WARP's split tunnels.

| Item | Value |
| --- | --- |
| Client | macOS with the Cloudflare WARP (Zero Trust) client |
| Server | Docker host on Proxmox, 192.168.1.16 |
| Symptom | Works with WARP off, fails with WARP on |
| Fix area | Zero Trust → Devices → Device profiles → Split Tunnels |

## Step 1: Prove the Server Is Healthy

Test from the inside out. The first test that fails shows you where the problem is.

```bash
# 1. Inside the container
docker exec <ords-container> curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8080/ords/

# 2. On the Docker host
curl -i http://localhost:8181/ords/
curl -i http://192.168.1.16:8181/ords/
```

All three returned `302 Found`, so the application, Docker port mapping and host networking were fine.

## Step 2: Check Whether the Request Reaches the Server

The application's access log is the best clue. Requests from the host and the Docker gateway appeared, but **none came from the Mac**. To confirm, watch the server while you retry from the client:

```bash
tcpdump -ni any port 8181
```

No packets arrived. The request was lost **before** it reached the server, so the cause was on the client side or the network.

## Step 3: Test From the Client

Run these **on the Mac** (not on the server; it's an easy mistake when you have several terminals open):

```bash
ifconfig | grep "inet "
ping -c3 192.168.1.16
nc -vz 192.168.1.16 8181
curl -i http://192.168.1.16:8181/ords/
```

Then repeat with WARP off. If it works with WARP off and fails with WARP on, WARP is routing your LAN traffic away.

## Why WARP Breaks LAN Access

In **Exclude** mode (the default), WARP sends **all** traffic to Cloudflare except the ranges on the exclude list. The default list includes private ranges such as `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`, so LAN traffic stays local.

My profiles were missing `192.168.0.0/16`. It had been removed, probably while I was setting up the mesh network. Traffic to 192.168.1.x was therefore sent into the WARP tunnel instead of to my LAN.

## Step 4: Find the Profile Your Device Uses

Device profiles are evaluated **in order**, and the first match wins. Editing the wrong profile changes nothing.

1. Go to **Zero Trust → Team & Resources → Devices → Your devices**, open your device, and note the profile.
2. Or run this on the Mac:

```bash
warp-cli settings | grep -iE 'profile|mode'
```

## Step 5: Fix the Split Tunnel

### Option A: Keep LAN traffic local (simplest)

1. **Device profiles → (your profile) → Split Tunnels → Exclude IPs and domains**.
2. **Add split tunnel entries:** Type `IP Address`, value `192.168.1.0/24`, description `Home LAN`.
3. Save, then reconnect WARP (toggle it off and on).

### Option B: Reach the LAN through Cloudflare from anywhere

If you want to reach `192.168.1.x` while away from home:

1. **Networks → Tunnels → your tunnel → Private networks (CIDR)** → add `192.168.1.0/24`. Or use a WARP Connector or mesh node.
2. Keep `192.168.1.0/24` **off** the exclude list, so WARP sends it into the tunnel.
3. Add a Gateway network policy that allows only your users to reach that range.
4. Make sure the return path works. See the next post in this series: when a mesh node handles the traffic, every LAN host needs a route back.

## Step 6: Verify

```bash
warp-cli tunnel ip list | grep 192.168   # Option A: the range should be listed as excluded
curl -i http://192.168.1.16:8181/ords/
```

## Best Practices

- **Don't delete the default private-range excludes** unless you have a replacement plan (Option B).
- **Use one clear profile per purpose** (for example "Home laptop", "Mesh nodes"), and keep the order intentional.
- **Exclude the narrowest range you need** (`192.168.1.0/24` rather than all of `192.168.0.0/16`) if other private ranges are routed through Cloudflare.
- **Test after every profile change**, and reconnect WARP so it picks up the new policy.
- **Use `tcpdump` on the server.** It answers "did my packet arrive?" in seconds.
- **Check for an asymmetric route** if some LAN hosts work over WARP and others don't. That's the next post.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Works with WARP off, fails with WARP on | LAN range not excluded | Add `192.168.1.0/24` to the exclude list |
| Edited a profile, nothing changed | Device matches a different profile | Check the device's profile and the profile order |
| Some LAN hosts work, one doesn't | Missing return route on that host | Add a route to the WARP range via the mesh node |
| `curl` works in Terminal, Safari fails | Browser or Local Network permission | System Settings → Privacy & Security → Local Network |
