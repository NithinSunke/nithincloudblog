## Introduction

In the previous post I added a Linux server to JumpServer and accessed it over SSH. Privileged access isn't only shells, though — admin web consoles like Proxmox, vCenter, firewalls and routers are just as sensitive. A PAM should broker those too: the user never sees the admin password, access is controlled by policy, and every session is recorded.

In this post I onboard the Proxmox VE web UI to JumpServer Community Edition (v5.2.1-ce) as a **Website** asset, and access it through the JumpServer Client — both from my home network and through a Cloudflare Tunnel from outside.

This one did not work on the first try. I hit six different errors along the way, so a large part of this post is the troubleshooting: what each error meant and how I fixed it.

## Architecture

```
Mac (JumpServer Client)
   │  1. login (https://js.lab.example.com via Cloudflare Tunnel)
   │  2. open website asset → client connects to JumpServer web proxy
   ▼
JumpServer web proxy (koko, port 5001)  ── checks authorization, records session
   │  3. HTTPS to the web app (trusts internal CA)
   ▼
Proxmox VE  https://pve01.lab.example.com:8006   (cert from internal Vault CA via ACME)
```

Three things have to line up for a website asset to work:

1. The **client** must be able to reach JumpServer's web proxy (port 5001, or a tunnel hostname in front of it).
2. The **web proxy** must be allowed to reach the app and must trust its TLS certificate.
3. The **certificate** must match the name used in the asset URL and be trusted on the client.

## Lab Environment

| Component | Value |
| --- | --- |
| JumpServer | v5.2.1-ce (Docker), pam01, 10.0.1.8 |
| Public URL | https://js.lab.example.com (Cloudflare Tunnel) |
| Web proxy | koko, port 5001 (KOKO_WEB_PROXY_PORT) |
| Web app | Proxmox VE 9, 192.168.1.10:8006 |
| App hostname | pve01.lab.example.com |
| Internal CA | HashiCorp Vault PKI with ACME |
| Internal DNS | Technitium |
| Client | JumpServer Client for macOS |

## Step 1: Create the Website Asset

Go to **Console → Assets → Create → Web → Website**.

| Field | Value |
| --- | --- |
| Name | proxmox |
| URL | https://pve01.lab.example.com:8006 (use the hostname on the certificate, not the IP) |
| Platform | Website |
| Node | DEFAULT |
| Autofill | Disabled for the first test (see Step 8) |
| Protocol | http(s) 8006 |

Add the account under **Asset details → Accounts**: username root (or better, a dedicated Proxmox user) and its password.

## Step 2: Allow the App in the Web Proxy

JumpServer's web proxy only connects to hosts on an allowlist. Edit `/opt/jumpserver/config/config.txt`:

```
WEB_PROXY_ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.10,pve01.lab.example.com
```

Apply:

```bash
sudo jmsctl restart
```

Check that the web proxy container can resolve and reach the app:

```bash
sudo docker exec jms_koko getent hosts pve01.lab.example.com      # → 192.168.1.10
sudo docker exec jms_koko bash -c "timeout 5 bash -c '</dev/tcp/192.168.1.10/8006' && echo OK || echo BLOCKED"
```

## Step 3: Grant Access

**Console → Policies → Authorizations → Create**: user nsunke, asset proxmox, account root, protocol http, action Connect.

## Step 4: Install the JumpServer Client

Website assets open in the **JumpServer Client**, a desktop app. Check your Mac's chip first:

```bash
uname -m     # arm64 = Apple Silicon, x86_64 = Intel
```

Download the matching build from `/core/download/` on your JumpServer or the JumpServer clients GitHub releases, install it, **launch it once** (this registers the `jms://` link handler), and log in with your JumpServer site address.

## Step 5: Endpoints — Tell the Client Where the Web Proxy Is

The client asks JumpServer which **endpoint** to use, then connects to that host on the web proxy port. The Default endpoint's host can't be edited — it is always the address you logged in with.

For home-network access I created a second endpoint:

| Field | Value |
| --- | --- |
| Name | private |
| Host | 10.0.1.8 |
| Web proxy port | 5001 |

and an **endpoint rule** (Console → System settings → Components → Endpoint rules) with Address `*` and Endpoint private. Asset labels (name `endpoint`, value = endpoint name) are an alternative that takes precedence over rules.

## Step 6: Publish the Web Proxy Through Cloudflare Tunnel

From outside, only the main JumpServer site (443) is on the tunnel, so port 5001 is unreachable. I added a second public hostname:

| Field | Value |
| --- | --- |
| Hostname | jsweb.lab.example.com (single level, so Cloudflare's free cert covers it) |
| Service | HTTP → 10.0.1.8:5001 |
| WebSockets | On |

Then a JumpServer endpoint `public-web` with Host jsweb.lab.example.com and Web proxy port 443, applied to the asset, and the new name added to `DOMAINS` in config.txt followed by `jmsctl restart`.

## Step 7: Connect

In the JumpServer Client: Assets → proxmox → double-click. The Proxmox UI opens inside the client, and the session appears under **Console → Audits → Sessions** with a recording.

## Step 8: Optional — Autofill the Login

Set Autofill to **Basic** on the asset:

| Selector | Value |
| --- | --- |
| Username | name=username |
| Password | name=password |
| Confirm button | xpath=//span[text()='Login'] |

Proxmox's login form is built with ExtJS, so the button selector is the fragile part. If it doesn't click, clear it and press Login manually — credentials are still injected.

## Issues I Hit and How I Fixed Them

### Issue 1: "Safari cannot open the page because the address is invalid"

**When:** clicking Connect → Client → Open in client.

**Cause:** the button opens a `jms://` link, and no app on the Mac was registered for it.

**Fix:** install the JumpServer Client for the right architecture and launch it once. Verify with `open "jms://test"` — the client should open.

### Issue 2: "创建 Web 代填会话失败: AggregateError"

**Meaning:** "Failed to create web autofill session". AggregateError is the client's way of saying every connection attempt failed.

**Cause:** the client was trying js.lab.example.com:5001 — through Cloudflare, where 5001 does not exist.

**Diagnosis from the Mac:**

```bash
nc -vz 10.0.1.8 5001                 # succeeded
nc -vz js.lab.example.com 5001       # timed out
```

**Fix:** a private endpoint (10.0.1.8:5001) and an endpoint rule, plus later the tunnel hostname for outside access (Steps 5–6).

### Issue 3: "net::ERR_CERT_AUTHORITY_INVALID"

**Cause:** Proxmox was using a certificate from a CA the Mac didn't trust, and I was connecting by IP while the certificate was for a hostname.

```bash
openssl s_client -connect 192.168.1.10:8006 </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer
```

**Fix:** I built a proper internal CA with HashiCorp Vault PKI + ACME, had Proxmox order a certificate for pve01.lab.example.com, trusted the root CA on the Mac, and switched the asset URL to the hostname. Two sub-issues while ordering:

- `force: Custom certificate exists but 'force' is not set` → `pvenode acme cert order --force`
- `validating challenge … status: invalid` → the CA server could not reach `http://pve01…:80`; fixed internal DNS so the name resolved to the internal IP.

### Issue 4: Black screen with an endless spinner

**Cause:** the web proxy runs inside the jms_koko container, which has its own certificate store and didn't trust the new internal CA — so its HTTPS connection to Proxmox failed silently.

**Fix:**

```bash
sudo docker cp root_ca.crt jms_koko:/usr/local/share/ca-certificates/scslabs-root.crt
sudo docker exec jms_koko update-ca-certificates
sudo docker restart jms_koko
# verify
sudo docker exec jms_koko bash -c "openssl s_client -connect pve01.lab.example.com:8006 -servername pve01.lab.example.com </dev/null 2>/dev/null | grep 'Verify return code'"
# → Verify return code: 0 (ok)
```

Gotcha: my first attempt ran `sudo docker exec … && docker restart …` — the restart had no sudo, failed with permission denied, and koko kept the old trust store. Restart it properly.

### Issue 5: Still spinning — koko logs showed nothing

**Clue:** while reconnecting, koko logged only its own health checks. The request never reached it.

**Red herring:** `docker logs -f` also prints history, so old "core:8080 connection refused" lines from startup looked like a live error. Use `--since`:

```bash
sudo docker logs -f --since 10s jms_koko 2>&1 | grep -viE "health"
```

**Cause:** the Default endpoint's host is locked to the login address (js.lab.example.com), so the client still went to :5001 through Cloudflare. The label/rule wasn't taking effect.

**Fix:** set the endpoint rule Address to `*` pointing at the private endpoint. Logging the client in with http://10.0.1.8 didn't work — it redirects to https.

### Issue 6: Works on the IP, not on the public name

**Cause:** from outside, nothing listens publicly on 5001.

**Fix:** tunnel hostname jsweb → 10.0.1.8:5001, a `public-web` endpoint with web proxy port 443, the name added to `DOMAINS`, restart. Now it works from anywhere.

## Make the Container Fix Permanent

The CA copied into jms_koko is lost whenever the container is recreated (`jmsctl upgrade`, down/up). A small script restores it:

```bash
sudo tee /usr/local/bin/jms-ca-fix.sh >/dev/null <<'EOF'
#!/bin/bash
docker cp /home/ubuntu/root_ca.crt jms_koko:/usr/local/share/ca-certificates/scslabs-root.crt
docker exec jms_koko update-ca-certificates >/dev/null
docker restart jms_koko >/dev/null
echo "CA added to jms_koko"
EOF
sudo chmod +x /usr/local/bin/jms-ca-fix.sh
( sudo crontab -l 2>/dev/null; echo "@reboot sleep 120 && /usr/local/bin/jms-ca-fix.sh" ) | sudo crontab -
```

Run `sudo jms-ca-fix.sh` after every JumpServer restart or upgrade.

## Troubleshooting Cheat Sheet

| Symptom | Where to look | Fix |
| --- | --- | --- |
| Safari: address is invalid | jms:// handler | Install and launch the JumpServer Client |
| AggregateError | `nc -vz <endpoint-host> 5001` from the client | Endpoint host/port the client can reach |
| ERR_CERT_AUTHORITY_INVALID | `openssl s_client` against the app | Trusted CA + hostname matching the certificate |
| Endless spinner, x509 in koko logs | `docker logs jms_koko` | Trust the CA inside jms_koko |
| Endless spinner, no koko logs | Endpoint selection | Endpoint rule/label, or tunnel hostname for 5001 |
| Page refused | WEB_PROXY_ALLOWED_HOSTS | Add the app host, `jmsctl restart` |
| Name resolves to Cloudflare | `getent hosts` inside jms_koko | Internal DNS for the container |

## Security Best Practices

- Don't onboard root@pam in production — create a dedicated Proxmox user (e.g. jmsadmin@pve) with only the roles needed.
- Protect the web proxy hostname with Cloudflare Access (Entra ID group) or at least keep it behind JumpServer authentication.
- Use hostnames and certificates from a CA you control; never ship self-signed certs in a PAM path.
- Keep sessions recorded and review them under Audits → Sessions.
- On company-managed laptops, check policy before installing a private root CA.

## Conclusion

Onboarding a web console to JumpServer is a few clicks — making it actually connect is about three things: the client reaching the web proxy, the proxy reaching and trusting the app, and a certificate that matches the URL. Once those line up, Proxmox opens inside the JumpServer Client from home or from anywhere through Cloudflare, with credentials vaulted and every session recorded.
