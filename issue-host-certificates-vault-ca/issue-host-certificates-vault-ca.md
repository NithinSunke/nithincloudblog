## Overview

This guide covers how to get a TLS certificate for any homelab host from the internal CA (HashiCorp Vault PKI at ca.scslabs.dpdns.org). There are two methods:

| Method | Renewal | Best for |
| --- | --- | --- |
| ACME (certbot) | Automatic | Linux servers, web apps, anything that can run an ACME client |
| Manual (Vault CLI) | Manual, re-run before expiry | Appliances, IP-only certificates, systems without ACME |

In the examples replace app01.scslabs.dpdns.org and 10.0.1.30 with the target host's name and IP.

| Item | Value |
| --- | --- |
| CA server | https://ca.scslabs.dpdns.org:8200 |
| PKI mount / role | pki_int / homelab |
| ACME directory | https://ca.scslabs.dpdns.org:8200/v1/pki_int/roles/homelab/acme/directory |
| Allowed names | *.scslabs.dpdns.org and IP SANs |
| Max validity | 90 days (2160h) |

## Prerequisite: Trust the Root CA on the Host

Do this once on every host that will request or use certificates.

```bash
# Debian / Ubuntu
sudo cp root_ca.crt /usr/local/share/ca-certificates/scslabs-root.crt && sudo update-ca-certificates

# Oracle Linux / RHEL
sudo cp root_ca.crt /etc/pki/ca-trust/source/anchors/ && sudo update-ca-trust
```

Also make sure the host's name resolves internally (Technitium DNS).

## Method 1: ACME with certbot (Auto-Renewal)

Run on the target host.

```bash
sudo apt install -y certbot        # or: sudo dnf install -y certbot
sudo certbot certonly --standalone \
  --server https://ca.scslabs.dpdns.org:8200/v1/pki_int/roles/homelab/acme/directory \
  -d app01.scslabs.dpdns.org \
  --agree-tos -m admin@scslabs.dpdns.org --no-eff-email
```

- Files: `/etc/letsencrypt/live/app01.scslabs.dpdns.org/fullchain.pem` and `privkey.pem`
- certbot installs a systemd timer that renews automatically. Test with `sudo certbot renew --dry-run`
- Reload a service after each renewal: add `--deploy-hook "systemctl reload nginx"`

Requirements:

- The CA server must reach port 80 on the host (`--standalone` runs a temporary web server).
- If nginx/Apache already uses port 80, use `--webroot -w /var/www/html` instead.

## Method 2: Manual Certificate with the Vault CLI

Run on the CA server, logged in with `vault login`.

```bash
export VAULT_ADDR=https://ca.scslabs.dpdns.org:8200
HOST=app01.scslabs.dpdns.org

vault write -format=json pki_int/issue/homelab \
  common_name=$HOST \
  alt_names=$HOST,app01 \
  ip_sans=10.0.1.30 \
  ttl=2160h > /tmp/$HOST.json

jq -r .data.certificate  /tmp/$HOST.json > $HOST.crt
jq -r .data.issuing_ca   /tmp/$HOST.json > intermediate.crt
cat $HOST.crt intermediate.crt > $HOST-fullchain.crt
jq -r .data.private_key  /tmp/$HOST.json > $HOST.key
chmod 600 $HOST.key && rm /tmp/$HOST.json
```

Copy the files to the host securely with scp, then delete them from the CA server. Re-run before the 90 days expire.

## Command Explanation

`vault write -format=json` returns everything in one JSON document:

```json
{
  "data": {
    "certificate": "-----BEGIN CERTIFICATE----- ... (server cert)",
    "issuing_ca":  "-----BEGIN CERTIFICATE----- ... (intermediate CA)",
    "private_key": "-----BEGIN RSA PRIVATE KEY----- ...",
    "serial_number": "3a:1f:..."
  }
}
```

`jq` splits it into the separate files web servers expect.

| Command | What it does | Output file |
| --- | --- | --- |
| `jq -r .data.certificate /tmp/$HOST.json > $HOST.crt` | Extracts the server certificate | $HOST.crt |
| `jq -r .data.issuing_ca /tmp/$HOST.json > intermediate.crt` | Extracts the intermediate CA that signed it | intermediate.crt |
| `cat $HOST.crt intermediate.crt > $HOST-fullchain.crt` | Joins server cert + intermediate (server first) | $HOST-fullchain.crt |
| `jq -r .data.private_key /tmp/$HOST.json > $HOST.key` | Extracts the private key (keep secret) | $HOST.key |
| `chmod 600 $HOST.key` | Only the owner can read the key | — |
| `rm /tmp/$HOST.json` | Deletes the JSON, which also contains the key | — |

Notes:

- `-r` (raw) prints plain text without JSON quotes and `\n` escapes; without it the certificate file is invalid.
- `>` writes output to a file (overwrites if it exists).
- `$HOST` is the variable set earlier, so files are named after the host.

### Why the full chain matters

Clients trust only the root CA. They need the complete path:

```
server cert  →  signed by SCSLabs Intermediate CA  →  signed by SCSLabs Root CA (trusted)
```

If a server sends only `$HOST.crt`, clients can't link it to the root and show a certificate error. Always configure the fullchain file, server certificate first.

## Verify a Certificate

```bash
openssl x509 -in $HOST.crt -noout -subject -issuer -dates -ext subjectAltName
# Live check against a running service
openssl s_client -connect app01.scslabs.dpdns.org:443 -servername app01.scslabs.dpdns.org </dev/null 2>/dev/null | grep 'Verify return code'
```

Expect the issuer SCSLabs Intermediate CA and `Verify return code: 0 (ok)`.

## Install the Certificate

| Target | How |
| --- | --- |
| Nginx | `ssl_certificate …/app01-fullchain.crt;` `ssl_certificate_key …/app01.key;` then `nginx -t && systemctl reload nginx` |
| Apache | `SSLCertificateFile …fullchain.crt` and `SSLCertificateKeyFile …key`, then `systemctl reload apache2` |
| JumpServer | Copy to `/opt/jumpserver/config/nginx/cert/`, set SERVER_NAME, SSL_CERTIFICATE, SSL_CERTIFICATE_KEY in config.txt, `jmsctl restart` |
| Windows / IIS | `openssl pkcs12 -export -in $HOST-fullchain.crt -inkey $HOST.key -out $HOST.pfx`, then import the .pfx |
| Proxmox node | Use ACME: `pvenode acme account register` + `pvenode acme cert order --force` |

## CA-Side Management

```bash
vault list pki_int/certs                                         # list issued certificate serials
vault read pki_int/cert/<serial>                                 # show one certificate
vault write pki_int/revoke serial_number=<serial>                # revoke
vault write pki_int/tidy tidy_cert_store=true tidy_revoked_certs=true safety_buffer=72h   # clean up
```

## Troubleshooting

| Error | Fix |
| --- | --- |
| role not allowed / domain not allowed | Name outside the allowed domain — add it to `allowed_domains` or create another role |
| certbot: x509 unknown authority | Root CA not trusted on the host |
| certbot challenge failed | CA can't reach `http://<host>:80` — check DNS and firewall, or use `--webroot` |
| Browser shows certificate error | Server isn't sending the fullchain, or the name doesn't match a SAN |
| ttl exceeds max | Keep ttl at or below 2160h |
| permission denied / Vault is sealed | `vault login`, or unseal with 3 keys |

## Security Notes

- Never leave private keys or the JSON output on the CA server.
- Prefer ACME so certificates renew automatically and never expire unnoticed.
- Keep certificates short-lived (30–90 days) and revoke any whose key may have leaked.
