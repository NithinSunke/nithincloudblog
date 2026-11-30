## Introduction

I published my JumpServer web console through a Cloudflare Tunnel as `js.lab.example.com`, and the browser worked perfectly — including the web terminal. But this failed from my Mac:

```bash
ssh nsunke@js.lab.example.com -p 2222
# ssh: connect to host js.lab.example.com port 2222: Operation timed out
```

This post explains why, and sets up native SSH to JumpServer's SSH gateway through Cloudflare — with an optional Entra ID login in front.

## Why It Times Out

A Cloudflare Tunnel public hostname for a web app only carries HTTP(S). When you SSH to `js.lab.example.com:2222`, your Mac connects to Cloudflare's edge on port 2222, and nothing there accepts SSH. The connection simply times out.

To carry SSH, you need two things:

1. A tunnel hostname whose **service type is SSH**.
2. `cloudflared` on the client to wrap the SSH session for Cloudflare.

```
Mac ssh ──ProxyCommand: cloudflared access ssh──▶ Cloudflare ──tunnel──▶ cloudflared ──▶ JumpServer koko :2222
```

## Step 1: Add an SSH Hostname to the Tunnel

Cloudflare Zero Trust → Networks → Tunnels → your tunnel → Public hostnames → Add:

| Field | Value |
| --- | --- |
| Subdomain | js-ssh |
| Domain | lab.example.com |
| Service type | SSH |
| URL | 10.0.1.8:2222 |

Use **2222**, JumpServer's SSH gateway (koko), not the VM's own port 22. That way every login still goes through JumpServer's authorization and session recording.

## Step 2 (Optional): Protect It with Cloudflare Access

Create an Access application for `js-ssh.lab.example.com` with a policy allowing your Entra ID admin group. Users then authenticate with Entra ID in the browser before SSH even reaches JumpServer — two layers of authentication.

## Step 3: Install cloudflared on the Mac

```bash
brew install cloudflared
which cloudflared          # note the full path
```

## Step 4: Configure ~/.ssh/config

```
Host js
  HostName js-ssh.lab.example.com
  User nsunke
  ProxyCommand /opt/homebrew/bin/cloudflared access ssh --hostname %h
```

Use the path printed by `which cloudflared` (Intel Macs often use `/usr/local/bin/cloudflared`).

## Step 5: Connect

```bash
ssh js
```

1. If you added the Access app, a browser opens for the Entra ID login.
2. Enter the JumpServer user's password (or key).
3. Pick the asset from JumpServer's interactive menu.

Don't add `-p 2222` — the port is defined in the tunnel.

## Alternative: WARP and the Private IP

If the Mac runs the Cloudflare WARP client and the tunnel routes the private network (e.g. 10.0.1.0/24), you can skip cloudflared and connect directly:

```bash
ssh nsunke@10.0.1.8 -p 2222
```

Requirements: WARP connected, a private route for the subnet, and Split Tunnels not excluding it (the default Exclude list contains 10.0.0.0/8).

| | WARP + private IP | cloudflared + hostname |
| --- | --- | --- |
| Client software | WARP | cloudflared |
| Entra check | At device enrollment | Per session (Access app) |
| Scope | Whole routed network | Just this SSH service |

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Operation timed out on :2222 | You're connecting to the web hostname; use the SSH hostname via ProxyCommand |
| Could not resolve hostname js | Check the Host block and indentation in ~/.ssh/config |
| cloudflared: command not found | Use the full path in ProxyCommand |
| websocket: bad handshake | Access denied you — sign in with an allowed Entra account |
| Connection closed after password | Wrong JumpServer credentials, or the user has no SSH authorization |
| WARP: timeout to 10.0.1.8 | Remove 10.0.0.0/8 from Split Tunnel Exclude; check the route |

## Summary

Web traffic and SSH need separate tunnel hostnames. Point an SSH-type hostname at JumpServer's koko port 2222, use `cloudflared access ssh` as a ProxyCommand, and native SSH works from anywhere — still fully brokered and recorded by JumpServer.
