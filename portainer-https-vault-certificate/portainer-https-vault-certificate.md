## Introduction

Portainer ships with a self-signed certificate, which triggers browser warnings and breaks tools like the JumpServer web proxy that verify TLS. In this post I give Portainer a certificate from my homelab Vault CA for `portainer.lab.example.com`, using two methods:

| Method | Effort | Renewal |
| --- | --- | --- |
| A: Issue in Vault, upload in the Portainer UI | 5 minutes | Manual, every ~80 days |
| B: certbot ACME + --sslcert / --sslkey | 15 minutes | Automatic |

## Environment

| Item | Value |
| --- | --- |
| Portainer | Proxmox LXC, 192.168.1.21, container portainer (portainer-ce:sts), UI port 9443 |
| Data volume | portainer_data → /data |
| CA | HashiCorp Vault PKI, role homelab, ACME enabled |
| Name | portainer.lab.example.com |

## Prerequisites

1. **Internal DNS:** A record `portainer.lab.example.com` → 192.168.1.21 (Technitium).
2. **Root CA trusted** inside the Portainer LXC (required for Method B):

```bash
cp root_ca.crt /usr/local/share/ca-certificates/homelab-root.crt && update-ca-certificates
```

## Method A: Manual Certificate Uploaded in the UI

### 1. Issue the certificate on the CA server

```bash
export VAULT_ADDR=https://ca.lab.example.com:8200
vault login
HOST=portainer.lab.example.com
vault write -format=json pki_int/issue/homelab \
  common_name=$HOST alt_names=$HOST ip_sans=192.168.1.21 ttl=2160h > /tmp/$HOST.json

jq -r .data.certificate /tmp/$HOST.json  > $HOST.crt
jq -r .data.issuing_ca  /tmp/$HOST.json  > intermediate.crt
cat $HOST.crt intermediate.crt           > $HOST-fullchain.crt
jq -r .data.private_key /tmp/$HOST.json  > $HOST.key
chmod 600 $HOST.key && rm /tmp/$HOST.json
```

Copy the fullchain and key to your workstation, then delete them from the CA server.

### 2. Upload in Portainer

1. Open Portainer → **Settings → General → SSL certificate**.
2. Upload the **fullchain** file as the certificate and the **.key** as the key.
3. **Apply changes.**

Repeat before the 90-day validity runs out.

## Method B: ACME with Automatic Renewal

Portainer can read its certificate from files passed with `--sslcert` and `--sslkey`. certbot keeps those files fresh and restarts Portainer after each renewal.

### 1. Get the certificate inside the LXC

```bash
apt install -y certbot
certbot certonly --standalone \
  --server https://ca.lab.example.com:8200/v1/pki_int/roles/homelab/acme/directory \
  -d portainer.lab.example.com \
  --agree-tos -m admin@lab.example.com --no-eff-email
```

The CA must reach `http://portainer.lab.example.com:80` — port 80 is free in this LXC.

### 2. Re-create the container with the certificate

Data stays in the portainer_data volume; this keeps the existing mounts.

```bash
docker stop portainer && docker rm portainer
docker run -d --name portainer --restart=always \
  -p 8000:8000 -p 9443:9443 \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v portainer_data:/data \
  -v /etc/ssl/certs/ca-certificates.crt:/etc/ssl/certs/ca-certificates.crt:ro \
  -v /etc/letsencrypt:/certs:ro \
  portainer/portainer-ce:sts \
  --sslcert /certs/live/portainer.lab.example.com/fullchain.pem \
  --sslkey  /certs/live/portainer.lab.example.com/privkey.pem
```

`/etc/letsencrypt/live/...` files are symlinks into `archive/`, so mount the whole `/etc/letsencrypt` directory, not just `live/`.

### 3. Restart Portainer after renewal

```bash
cat > /etc/letsencrypt/renewal-hooks/deploy/restart-portainer.sh <<'EOF'
#!/bin/bash
docker restart portainer
EOF
chmod +x /etc/letsencrypt/renewal-hooks/deploy/restart-portainer.sh
certbot renew --dry-run
```

certbot's systemd timer now renews the certificate before expiry and restarts Portainer automatically.

## Verify

```bash
openssl s_client -connect portainer.lab.example.com:9443 -servername portainer.lab.example.com </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates
```

The issuer should be the homelab Intermediate CA, and the browser shows a padlock with no warning.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| certbot: x509 unknown authority | Root CA not trusted in the LXC |
| certbot challenge failed | CA can't reach port 80 on the LXC — check DNS and firewall |
| Portainer won't start after re-create | `docker logs portainer`; check the cert paths and the /etc/letsencrypt mount |
| Browser still warns | Root CA not trusted on the client, or you opened the IP instead of the name |
| Settings upload has no effect | Container started with --sslcert flags, which take precedence over the UI |

## Next Step: Add Portainer to JumpServer

With a trusted certificate, Portainer can be onboarded to JumpServer as a website asset: URL `https://portainer.lab.example.com:9443`, add the name to `WEB_PROXY_ALLOWED_HOSTS`, `jmsctl restart`, then run the koko CA fix script.
