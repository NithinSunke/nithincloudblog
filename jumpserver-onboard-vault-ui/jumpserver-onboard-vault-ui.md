> **Status:** the setup steps are complete, but the Vault UI currently loads as a blank white page inside the JumpServer Client (it works in a normal browser). Troubleshooting is in progress — see the last sections. I'll update this post with the confirmed fix.

## Overview

This post adds the HashiCorp Vault web UI (the homelab CA at https://ca.scslabs.dpdns.org:8200) to JumpServer as a Website asset, so admins reach it through JumpServer with injected credentials and session recording.

It builds on the Proxmox website asset setup, which already provides:

- the private endpoint (10.0.1.8:5001) and endpoint rule `*` → private
- the internal root CA trusted inside the jms_koko container (`jms-ca-fix.sh`)
- the JumpServer Client installed on the Mac

| Item | Value |
| --- | --- |
| Vault UI | https://ca.scslabs.dpdns.org:8200/ui/ |
| JumpServer | v5.2.1-ce on pam01 (10.0.1.8) |
| Web proxy | jms_koko, port 5001 |
| Vault login for JumpServer | userpass user jmsadmin |

## Step 1: Create a Vault Login for JumpServer

JumpServer stores a username and password, but Vault's default login is a token. Enable the userpass auth method on the CA server:

```bash
export VAULT_ADDR=https://ca.scslabs.dpdns.org:8200
vault login                      # root token

vault auth enable userpass

vault policy write pki-admin - <<'EOF'
path "pki*"           { capabilities = ["create","read","update","delete","list","sudo"] }
path "sys/mounts"     { capabilities = ["read","list"] }
path "sys/auth"       { capabilities = ["read","list"] }
path "sys/policies/*" { capabilities = ["read","list"] }
EOF

vault write auth/userpass/users/jmsadmin password='<strong-password>' policies=pki-admin
```

Verify:

```bash
vault login -method=userpass username=jmsadmin
```

> Never store the root token in JumpServer. Use a named user with the narrowest policy that does the job.

## Step 2: Allow Vault in the Web Proxy

On pam01:

```bash
sudo sed -i 's/^WEB_PROXY_ALLOWED_HOSTS=.*/&,ca.scslabs.dpdns.org/' /opt/jumpserver/config/config.txt
grep WEB_PROXY_ALLOWED_HOSTS /opt/jumpserver/config/config.txt
sudo jmsctl restart && sleep 90 && sudo jms-ca-fix.sh
```

Verify from inside the proxy container:

```bash
sudo docker exec jms_koko getent hosts ca.scslabs.dpdns.org        # internal IP of the CA
sudo docker exec jms_koko bash -c "openssl s_client -connect ca.scslabs.dpdns.org:8200 -servername ca.scslabs.dpdns.org </dev/null 2>/dev/null | grep 'Verify return code'"
# Verify return code: 0 (ok)
```

## Step 3: Create the Website Asset

Console → Assets → Create → Web → Website:

| Field | Value |
| --- | --- |
| Name | vault |
| URL | https://ca.scslabs.dpdns.org:8200/ui/ (first test) — or …/ui/vault/auth?with=userpass |
| Platform | Website |
| Node | DEFAULT |
| Protocol | http(s) 8200 |
| Autofill | Disabled for the first test; Basic once the page loads |

Autofill selectors (Basic):

| Selector | Value |
| --- | --- |
| Username | id=username |
| Password | id=password |
| Confirm button | id=auth-submit |

These IDs come from the Vault UI and may differ between Vault versions — inspect the login form if autofill doesn't fill.

Add the account: Asset → Accounts → Add → username jmsadmin, password from Step 1.

## Step 4: Grant Access

Console → Policies → Authorizations: user nsunke → asset vault → account jmsadmin → protocol http → action Connect. Restrict this asset to admins only.

## Step 5: Connect

Quit the JumpServer Client (⌘Q), reopen it, and double-click the Vault asset. The session should appear under Console → Audits → Sessions.

## Observed Behaviour

### macOS prompt: "JumpServer wants to use the System keychain"

On first connect the JumpServer Client asked for the Mac administrator password to use the System keychain (likely to trust a certificate for the proxy session). Allowing it is expected and harmless.

### Blank white page inside the client

After the prompt, the Vault UI showed only a white page in the JumpServer Client, while the same URL works in a normal browser.

Proxmox works through the same path, so network, endpoint and certificate trust are fine. The likely causes are specific to the Vault UI, which is a single-page app that loads scripts from `/ui/assets/` and sends a strict Content-Security-Policy header.

## Troubleshooting the Blank Page

### 1. Simplify the URL and disable autofill

Set the asset URL to `https://ca.scslabs.dpdns.org:8200/ui/` (with trailing slash) and Autofill to Disabled. Reconnect and choose Userpass manually.

### 2. Inspect the client

In the JumpServer Client press ⌥⌘I:

- Console tab — look for "Refused to load … Content Security Policy" or "Failed to load resource … 404" on `/ui/assets/`.
- Network tab — reload and note red or pending requests.

### 3. Watch the web proxy

```bash
sudo docker logs -f --since 5s jms_koko 2>&1 | grep -viE "health"
```

### Likely fixes

| Finding | Fix |
| --- | --- |
| Content-Security-Policy errors | Test by relaxing the UI header: `vault write sys/config/ui/headers/Content-Security-Policy values="default-src 'self' 'unsafe-inline' 'unsafe-eval' *; connect-src *"` (weakens UI protection — testing only) |
| 404 on /ui/assets | Use exactly `https://ca.scslabs.dpdns.org:8200/ui/` |
| /v1/sys/… API calls failing | Proxy not passing Vault API calls — check koko logs |
| Works after reload | Autofill timing — keep autofill disabled or retry |

## Other Errors

| Symptom | Check |
| --- | --- |
| Endless spinner, no koko logs | Endpoint rule `*` → private active? |
| x509 error in koko logs | Run `sudo jms-ca-fix.sh` |
| Page blocked | Host missing from WEB_PROXY_ALLOWED_HOSTS, or no restart |
| Login fails | `vault login -method=userpass` on the CA server; check selectors |
| Vault is sealed page | Unseal with 3 keys |

## Security Notes

- This asset gives admin access to the homelab CA — authorize admins only and keep sessions recorded.
- Use a dedicated userpass account with a least-privilege policy, never the root token.
- Revert any CSP relaxation once the cause is found.
- Run `sudo jms-ca-fix.sh` after every JumpServer restart or upgrade.
