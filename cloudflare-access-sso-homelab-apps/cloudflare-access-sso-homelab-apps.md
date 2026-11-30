## Overview

Authentik is a popular self-hosted SSO provider for homelabs. If you already use Cloudflare Zero Trust, you may not need it: **Cloudflare Access** can act as single sign-on for your applications too. This post compares the two and walks through both ways to use Cloudflare Access.

| Item | Value |
| --- | --- |
| Product | Cloudflare Zero Trust → Access |
| Cost | Free plan, up to 50 users |
| Protocols | Access login gate, OIDC, SAML 2.0 |
| Upstream login | Entra ID, Google, GitHub, Okta, generic OIDC/SAML, email one-time PIN |

## How Cloudflare Access SSO Works

Cloudflare Access doesn't store users or passwords. It always passes the login to an **identity provider (IdP)** you connect, such as Entra ID, Google, GitHub, or the built-in **one-time PIN** sent by email. After the user signs in, Access applies your policy (who, from which country, which device) and issues a signed token.

You can use it in two ways:

1. **Login gate (self-hosted application).** Cloudflare sits in front of the app. Users authenticate at Cloudflare before any request reaches your server. This works for any app, even one with no SSO support.
2. **Identity provider for the app (Access for SaaS: OIDC or SAML).** The app has an "OpenID Connect" or "SAML" login option, and Cloudflare is the provider. The user's identity flows into the app, so the account is created automatically and the user is signed in as themselves.

## Cloudflare Access vs Authentik

| | Cloudflare Access | Authentik |
| --- | --- | --- |
| Hosting | Cloudflare's cloud, nothing to run | Self-hosted container |
| User store | None; uses an upstream IdP or email OTP | Its own users, groups and MFA |
| Works LAN-only or offline | No; needs internet and Cloudflare | Yes |
| Protocols | Login gate, OIDC, SAML | OIDC, SAML, LDAP, RADIUS, proxy outpost |
| Device and location checks | Yes (WARP posture, country, IP) | Limited |
| Maintenance | None | Updates, backups, DB |

**When to pick which:**

- **Cloudflare Access:** apps exposed through Cloudflare Tunnel, little maintenance, logins with Entra ID or Google.
- **Authentik:** LAN-only apps, LDAP for Proxmox, Jellyfin or NAS logins, or full local control.
- **Both:** connect Authentik to Cloudflare as a generic OIDC IdP, so one user directory serves both.

## Prerequisites

- A domain on Cloudflare (for example `example.com`).
- A Cloudflare Zero Trust team (Zero Trust dashboard → Settings → team domain `yourteam.cloudflareaccess.com`).
- At least one login method under **Settings → Authentication**. One-time PIN is enabled by default.
- For the login gate: the app published through a **Cloudflare Tunnel** (`cloudflared`).

## Method 1: Protect an App with an Access Login Gate

This example uses Grafana at `grafana.example.com`, served through a tunnel.

### Step 1: Publish the app through the tunnel

Go to **Zero Trust → Networks → Tunnels → your tunnel → Public hostname → Add**:

| Field | Value |
| --- | --- |
| Subdomain | `grafana` |
| Domain | `example.com` |
| Service | `http://192.168.1.20:3000` |

### Step 2: Create the Access application

1. **Access → Applications → Add an application → Self-hosted.**
2. Name it `Grafana`, and set the domain to `grafana.example.com`.
3. Set the session duration (for example, 24 hours).
4. Select the identity providers to offer (for example, Entra ID and One-time PIN).

### Step 3: Add a policy

| Field | Value |
| --- | --- |
| Policy name | `Admins` |
| Action | Allow |
| Include | Emails: `you@example.com` (or an Entra ID group) |
| Require (optional) | Country: India; or a WARP device posture check |

### Step 4: Test

Open `https://grafana.example.com` in a private browser window. You should see the Cloudflare login page first, then Grafana.

<div class="note"><strong>Optional: trust the Access identity inside the app</strong>Cloudflare sends a <code>Cf-Access-Jwt-Assertion</code> header and a <code>Cf-Access-Authenticated-User-Email</code> header. Apps that support header (proxy) authentication can use the email header to sign the user in automatically. Only enable this if the app can't be reached any other way than through the tunnel.</div>

## Method 2: Use Cloudflare as an OIDC Provider (Access for SaaS)

This example uses Grafana's generic OAuth support. The same pattern works for GitLab self-managed, Portainer, Nextcloud, Proxmox (OpenID realm) and most apps with an "OpenID Connect" option.

### Step 1: Create a SaaS application

1. **Access → Applications → Add an application → SaaS.**
2. Name it `Grafana OIDC`, and choose **OIDC** as the authentication protocol.
3. Set the redirect URL to the app's callback, for example `https://grafana.example.com/login/generic_oauth`.
4. Select scopes: `openid`, `email`, `profile` and `groups`.
5. Add an Allow policy, as in Method 1.
6. Save, and copy the **Client ID**, **Client secret** and **Issuer / configuration endpoint**.

### Step 2: Configure the app

For Grafana, in `grafana.ini` or as environment variables:

```ini
[auth.generic_oauth]
enabled = true
name = Cloudflare
client_id = <CLIENT_ID>
client_secret = <CLIENT_SECRET>
scopes = openid email profile groups
auth_url = https://<team>.cloudflareaccess.com/cdn-cgi/access/sso/oidc/<CLIENT_ID>/authorization
token_url = https://<team>.cloudflareaccess.com/cdn-cgi/access/sso/oidc/<CLIENT_ID>/token
api_url = https://<team>.cloudflareaccess.com/cdn-cgi/access/sso/oidc/<CLIENT_ID>/userinfo
email_attribute_path = email
allow_sign_up = true
```

<div class="note"><strong>Use the configuration endpoint</strong>Copy the exact URLs from the SaaS application page in the dashboard. If the app supports OIDC discovery, paste the <code>.well-known/openid-configuration</code> URL and let it fill the rest.</div>

### Step 3: Test

Click **Sign in with Cloudflare** on the Grafana login page. You're redirected to Cloudflare, sign in with your IdP, and come back logged in as yourself.

## Best Practices

- **Combine both methods for exposed apps:** a login gate keeps unauthenticated traffic away from the app, and OIDC signs the user in.
- **Allow by group, not by single emails.** Manage group membership in Entra ID or Google.
- **Require MFA at the IdP**, and add device posture (WARP connected, OS version) for admin apps.
- **Keep session durations short** for sensitive apps (Proxmox, Portainer, Vault) and longer for low-risk dashboards.
- **Don't expose the origin directly.** Publish only through Cloudflare Tunnel, and block direct access at the firewall.
- **Store client secrets in a secret manager** (Vault, `.env` with tight permissions), never in Git.
- **Keep a break-glass local admin** in each app, in case Cloudflare or the IdP is down.
- **Use Authentik or LDAP for LAN-only needs.** Cloudflare Access only protects traffic that goes through Cloudflare.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Redirect loop after login | Clear cookies, and check that the app's public URL matches the Access domain exactly |
| `redirect_uri mismatch` | Make the redirect URL in the SaaS app match the app's callback exactly, including the trailing path |
| "You don't have access" | The policy doesn't include the user; check Access → Logs for the reason |
| User signs in but has no email | Add the `email` scope, and map `email_attribute_path` |
| Works from the internet, not on the LAN | LAN DNS resolves to the local IP and skips Cloudflare; use split DNS or always go through the tunnel |
