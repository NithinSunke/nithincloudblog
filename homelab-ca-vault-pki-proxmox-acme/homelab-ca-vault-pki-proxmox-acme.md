## Overview

This runbook builds a private Certificate Authority for the homelab on a single VM using HashiCorp Vault's PKI secrets engine, enables its ACME server, and configures Proxmox VE to order and automatically renew its HTTPS certificate from it.

The result:

- A two-tier PKI: **SCSLabs Root CA** (10 years) signs **SCSLabs Intermediate CA** (5 years), which issues server certificates.
- An ACME endpoint so Proxmox (and certbot, acme.sh, Caddy, Traefik) can request and renew certificates automatically.
- Proxmox serving a trusted certificate for pve01.scslabs.dpdns.org, renewed automatically before expiry.

```
SCSLabs Root CA (offline backup)
   └── SCSLabs Intermediate CA  (Vault: ca.scslabs.dpdns.org:8200)
          ├── ACME  → Proxmox pve01, other servers (auto-renew)
          └── API/CLI → manual certificates
Clients (Mac, Windows, Linux) trust: SCSLabs Root CA
```

## Environment

| Item | Value |
| --- | --- |
| Domain | scslabs.dpdns.org (public on Cloudflare, split DNS internally) |
| CA server | ca.scslabs.dpdns.org — Ubuntu 24.04 VM/LXC on Proxmox |
| CA sizing | 1–2 vCPU, 1–2 GB RAM, 20 GB disk |
| Vault port | 8200 (HTTPS) |
| Proxmox host | pve01.scslabs.dpdns.org → 192.168.1.10, web UI port 8006 |
| Internal DNS | Technitium DNS |
| ACME directory | https://ca.scslabs.dpdns.org:8200/v1/pki_int/roles/homelab/acme/directory |

> Replace `<CA-IP>` with the real address of the CA VM throughout.

## Prerequisites: Internal DNS

The domain is public, so internal clients must resolve these names to internal IPs, otherwise traffic goes through Cloudflare. In Technitium DNS add:

| Name | Type | Value |
| --- | --- | --- |
| ca.scslabs.dpdns.org | A | `<CA-IP>` |
| pve01.scslabs.dpdns.org | A | 192.168.1.10 |

The CA VM, Proxmox, JumpServer and client machines must all use Technitium as their DNS server. Verify from the CA VM:

```bash
dig +short pve01.scslabs.dpdns.org   # must return 192.168.1.10
dig +short ca.scslabs.dpdns.org      # must return <CA-IP>
```

## Part 1: Install Vault

### 1.1 Install the package

```bash
sudo apt update && sudo apt install -y gpg wget jq
wget -O- https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt update && sudo apt install -y vault
vault version
```

### 1.2 Temporary self-signed listener certificate

Vault runs on HTTPS from the start. This bootstrap certificate is replaced in Part 3.

```bash
sudo mkdir -p /opt/vault/tls /opt/vault/data
sudo openssl req -x509 -newkey rsa:4096 -sha256 -days 30 -nodes \
  -keyout /opt/vault/tls/vault.key -out /opt/vault/tls/vault.crt \
  -subj "/CN=ca.scslabs.dpdns.org" \
  -addext "subjectAltName=DNS:ca.scslabs.dpdns.org,IP:<CA-IP>,IP:127.0.0.1"
sudo chown -R vault:vault /opt/vault
```

### 1.3 Configure Vault

```bash
sudo tee /etc/vault.d/vault.hcl >/dev/null <<'EOF'
ui = true
disable_mlock = true

storage "raft" {
  path    = "/opt/vault/data"
  node_id = "vault1"
}

listener "tcp" {
  address       = "0.0.0.0:8200"
  tls_cert_file = "/opt/vault/tls/vault.crt"
  tls_key_file  = "/opt/vault/tls/vault.key"
}

api_addr     = "https://ca.scslabs.dpdns.org:8200"
cluster_addr = "https://ca.scslabs.dpdns.org:8201"
EOF
sudo systemctl enable --now vault
sudo ufw allow 8200/tcp 2>/dev/null || true
```

### 1.4 Initialize and unseal

```bash
export VAULT_ADDR=https://127.0.0.1:8200
export VAULT_SKIP_VERIFY=true        # only until Part 3
vault operator init -key-shares=5 -key-threshold=3 | tee ~/vault-init.txt
```

> **Critical:** store the 5 unseal keys and the root token in a password manager or offline, then delete the file from the VM.

```bash
vault operator unseal   # run 3 times with 3 different keys
vault login             # paste the root token
vault status            # Sealed: false
```

Vault seals itself on every restart and must be unsealed again (3 of 5 keys).

## Part 2: Build the PKI

### 2.1 Root CA (10 years)

```bash
vault secrets enable pki
vault secrets tune -max-lease-ttl=87600h pki

vault write -field=certificate pki/root/generate/internal \
  common_name="SCSLabs Root CA" issuer_name="root-2026" ttl=87600h > ~/root_ca.crt

vault write pki/config/urls \
  issuing_certificates="https://ca.scslabs.dpdns.org:8200/v1/pki/ca" \
  crl_distribution_points="https://ca.scslabs.dpdns.org:8200/v1/pki/crl"
```

### 2.2 Intermediate CA (5 years)

```bash
vault secrets enable -path=pki_int pki
vault secrets tune -max-lease-ttl=43800h pki_int

vault write -format=json pki_int/intermediate/generate/internal \
  common_name="SCSLabs Intermediate CA" issuer_name="int-2026" \
  | jq -r .data.csr > ~/pki_int.csr

vault write -format=json pki/root/sign-intermediate issuer_ref="root-2026" \
  csr=@$HOME/pki_int.csr format=pem_bundle ttl=43800h \
  | jq -r .data.certificate > ~/intermediate.crt

vault write pki_int/intermediate/set-signed certificate=@$HOME/intermediate.crt
```

### 2.3 Issuing role

```bash
vault write pki_int/roles/homelab \
  issuer_ref="$(vault read -field=default pki_int/config/issuers)" \
  allowed_domains="scslabs.dpdns.org" allow_subdomains=true allow_bare_domains=true \
  allow_ip_sans=true key_type=rsa key_bits=2048 \
  max_ttl=2160h ttl=720h
```

Any `*.scslabs.dpdns.org` name and IP SANs; 30-day default, 90-day maximum.

### 2.4 Enable ACME

```bash
vault write pki_int/config/cluster \
  path="https://ca.scslabs.dpdns.org:8200/v1/pki_int" \
  aia_path="https://ca.scslabs.dpdns.org:8200/v1/pki_int"

vault write pki_int/config/urls enable_templating=true \
  issuing_certificates="{{cluster_aia_path}}/issuer/{{issuer_id}}/der" \
  crl_distribution_points="{{cluster_aia_path}}/issuer/{{issuer_id}}/crl/der"

vault secrets tune \
  -passthrough-request-headers=If-Modified-Since \
  -allowed-response-headers=Last-Modified -allowed-response-headers=Location \
  -allowed-response-headers=Replay-Nonce -allowed-response-headers=Link \
  pki_int

vault write pki_int/config/acme enabled=true
```

ACME directory: `https://ca.scslabs.dpdns.org:8200/v1/pki_int/roles/homelab/acme/directory`

## Part 3: Trust the Root CA and Re-issue Vault's Certificate

### 3.1 Distribute root_ca.crt

| Platform | Command |
| --- | --- |
| Debian / Ubuntu / Proxmox | `sudo cp root_ca.crt /usr/local/share/ca-certificates/scslabs-root.crt && sudo update-ca-certificates` |
| Oracle Linux / RHEL | `sudo cp root_ca.crt /etc/pki/ca-trust/source/anchors/ && sudo update-ca-trust` |
| macOS | `sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain root_ca.crt` |
| Windows | Double-click → Install → Local Machine → Trusted Root Certification Authorities (or GPO) |
| Firefox | `security.enterprise_roots.enabled = true`, or import under Certificates → Authorities |

> On company-managed devices, check policy before installing a private root CA.

### 3.2 Replace Vault's bootstrap certificate

```bash
vault write -format=json pki_int/issue/homelab common_name=ca.scslabs.dpdns.org \
  alt_names=ca.scslabs.dpdns.org ip_sans=<CA-IP>,127.0.0.1 ttl=2160h > /tmp/v.json
jq -r '.data.certificate, .data.issuing_ca' /tmp/v.json | sudo tee /opt/vault/tls/vault.crt >/dev/null
jq -r .data.private_key /tmp/v.json | sudo tee /opt/vault/tls/vault.key >/dev/null
sudo chown vault:vault /opt/vault/tls/*; rm /tmp/v.json
sudo systemctl reload vault
unset VAULT_SKIP_VERIFY
export VAULT_ADDR=https://ca.scslabs.dpdns.org:8200
vault status
```

Reload re-reads the certificate without sealing Vault.

## Part 4: Proxmox ACME Certificate

### 4.1 Trust the root CA on Proxmox

```bash
cp root_ca.crt /usr/local/share/ca-certificates/scslabs-root.crt && update-ca-certificates
curl -sI https://ca.scslabs.dpdns.org:8200/v1/sys/health    # expect HTTP/2 200
```

### 4.2 Register the ACME account

```bash
pvenode acme account register vault admin@scslabs.dpdns.org \
  --directory https://ca.scslabs.dpdns.org:8200/v1/pki_int/roles/homelab/acme/directory
```

Expected: "No Terms of Service found, proceeding" … "Registration successful" … "Task OK".

### 4.3 Set the domain and order

```bash
pvenode config set --acme account=vault,domains=pve01.scslabs.dpdns.org
pvenode acme cert order --force
```

`--force` is required when Proxmox already has a custom certificate.

This uses the HTTP-01 challenge: Vault connects to `http://pve01.scslabs.dpdns.org:80/.well-known/acme-challenge/…` and Proxmox answers on port 80 only during validation. Requirements:

- The CA VM resolves pve01.scslabs.dpdns.org to 192.168.1.10 (internal DNS, not Cloudflare).
- TCP 80 from the CA VM to Proxmox is allowed.

GUI equivalent: Node → System → Certificates → ACME → account vault → Add domain → Order Certificates Now.

### 4.4 Verify

```bash
openssl s_client -connect pve01.scslabs.dpdns.org:8006 </dev/null 2>/dev/null | openssl x509 -noout -subject -issuer -dates
```

The issuer must be SCSLabs Intermediate CA.

### 4.5 Alternative: DNS-01 challenge (no port 80)

```bash
pvenode acme plugin add dns cloudflare --api cf --data "$(echo 'CF_Token=YOUR_TOKEN' | base64 -w0)"
pvenode config set --acmedomain0 domain=pve01.scslabs.dpdns.org,plugin=cloudflare
pvenode config set --acme account=vault
pvenode acme cert order --force
```

Vault must resolve the public `_acme-challenge` TXT record. If Technitium hosts a full zone for the domain, point Vault at a public resolver:

```bash
vault write pki_int/config/acme dns_resolver="1.1.1.1:53"
```

## Part 5: Renewal Process

### Proxmox (automatic)

- Proxmox's daily update job renews the ACME certificate when it is close to expiry.
- With a 30-day default TTL renewals are frequent; consider raising `ttl` in the role to 2160h.
- Check status: `pvenode cert info`
- Force a renewal: `pvenode acme cert renew --force`

### Vault's own listener certificate

Re-run step 3.2 roughly every 60 days, or automate it with Vault Agent or a cron script.

### Renewal checklist

1. Vault is unsealed (`vault status`).
2. DNS for pve01 resolves internally.
3. Port 80 reachable from the CA to Proxmox (HTTP-01), or the Cloudflare token is valid (DNS-01).
4. Root CA trusted on Proxmox.

## Operations

| Task | Command |
| --- | --- |
| Unseal after reboot | `vault operator unseal` (×3) |
| Issue a manual certificate | `vault write pki_int/issue/homelab common_name=app.scslabs.dpdns.org ttl=2160h` |
| Backup Vault | `vault operator raft snapshot save vault-$(date +%F).snap` |
| Tidy expired certs | `vault write pki_int/tidy tidy_cert_store=true tidy_revoked_certs=true safety_buffer=72h` |
| List issued certs | `vault list pki_int/certs` |

## Troubleshooting

| Symptom | Cause / Fix |
| --- | --- |
| force: Custom certificate exists but 'force' is not set | Add `--force` to `pvenode acme cert order` |
| validating challenge … failed - status: invalid | Vault could not reach `http://pve01…:80`. Check `dig` on the CA VM, the firewall for TCP 80, and `journalctl -u vault` |
| `dig` returns Cloudflare IPs | CA VM not using Technitium; fix the resolver or add an `/etc/hosts` entry |
| x509: certificate signed by unknown authority | Root CA not trusted on that machine |
| role not allowed / domain rejected | Name outside the allowed domain — check `allowed_domains` |
| Vault is sealed | Unseal with 3 keys |

## Security Notes

- Keep unseal keys and the root token offline, never on the CA VM.
- Back up the root CA material and Raft snapshots regularly.
- Restrict port 8200 to internal networks only.
- HashiCorp Vault is BSL-licensed; OpenBao is the open-source fork with identical PKI commands (replace `vault` with `bao`).
