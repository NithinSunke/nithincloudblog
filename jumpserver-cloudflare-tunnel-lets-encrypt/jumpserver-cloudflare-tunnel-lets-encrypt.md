# Exposing JumpServer Securely with Cloudflare Tunnel and Let's Encrypt

Part 4 of the PAM series. Instead of copying certificates onto the server and opening ports on my router, I publish JumpServer through a Cloudflare Tunnel, protect it with Cloudflare Access, and use a Let's Encrypt certificate only for LAN access.
## 1. Two ways to get HTTPS

| | Cloudflare Tunnel | Let's Encrypt on the server |
| --- | --- | --- |
| Certificate | Issued and renewed by Cloudflare at its edge | Issued to pam01, renewed by certbot |
| Inbound ports | None; the tunnel connects outbound | None with DNS-01 validation |
| Reachable from | Anywhere, through Cloudflare | Your LAN (or wherever DNS points) |
| Extra protection | Cloudflare Access identity check | JumpServer login only |

I use both: the tunnel for remote access, and a Let's Encrypt certificate so LAN users also get HTTPS.

## 2. Publish JumpServer with a Cloudflare Tunnel

Prerequisite: your domain (here `snvcloud.dpdns.org`) uses Cloudflare as its DNS.

1. In the Cloudflare dashboard, open **Zero Trust → Networks → Tunnels → Create a tunnel**, choose *Cloudflared*, name it `pam01`.
2. Copy the install command for Debian/Ubuntu and run it on pam01. It installs `cloudflared` as a service with the tunnel token:

```bash
sudo cloudflared service install <your-tunnel-token>
systemctl status cloudflared
```

3. Add a **public hostname**: subdomain `pam`, domain `snvcloud.dpdns.org`, service type **HTTP**, URL `localhost:80`.
4. Tell JumpServer about the new name, otherwise you'll see the "Configuration file has problems" banner:

```bash
vi /opt/jumpserver/config/config.txt
# DOMAINS=10.0.1.8,pam.snvcloud.dpdns.org
cd /opt/jumpserver-installer-* && ./jmsctl.sh restart
```

Browse to `https://pam.snvcloud.dpdns.org`. The certificate is Cloudflare's, valid and auto-renewed, and nothing on the server changed.

## 3. Put Cloudflare Access in front

A PAM login page should never be open to the whole internet. Add an Access application:

1. **Zero Trust → Access → Applications → Add an application → Self-hosted.**
2. Application domain: `pam.snvcloud.dpdns.org`. Session duration: 8 hours.
3. Policy *Allow admins*: action **Allow**, include **Emails** = your address (or an Entra ID / Google group). Login method: one-time PIN or your identity provider.

Now a visitor must pass Cloudflare Access first, then JumpServer's password and MFA. That's two independent identity checks before anyone even sees the PAM login.

## 4. What works through the tunnel

| Feature | Through an HTTP tunnel? | How |
| --- | --- | --- |
| Web UI and admin console | Yes | Browser |
| Web terminal (SSH), RDP and DB web sessions | Yes | Browser, over WebSockets |
| SSH client to port 2222 | Not directly | Add an SSH route and use `cloudflared access ssh`, or use the web terminal |
| Desktop DB clients (SQL Developer, SSMS) | Not directly | A TCP route with `cloudflared access tcp`, or connect on the LAN |
| Integration application API from app servers | Blocked by Access | Use the LAN URL, or an Access service token |

For SSH clients, add a second public hostname (`pam-ssh`, type **SSH**, URL `localhost:2222`) with its own Access policy, then on your laptop:

```
# ~/.ssh/config
Host pam
  HostName pam-ssh.snvcloud.dpdns.org
  User nithin
  ProxyCommand cloudflared access ssh --hostname %h
```

`ssh pam` opens a browser for the Access login, then JumpServer's asset menu.

## 5. Let's Encrypt for LAN HTTPS

On the LAN, users hit `https://pam.snvlab.local` or the same public name resolved to 192.168.1.50 by local DNS. Get a free certificate with DNS validation, so no port needs to be open:

1. Create a Cloudflare API token with **Zone → DNS → Edit** for your zone only.
2. Install certbot with the Cloudflare plugin and save the token:

```bash
sudo apt -y install certbot python3-certbot-dns-cloudflare
sudo mkdir -p /root/.secrets
echo 'dns_cloudflare_api_token = <token>' | sudo tee /root/.secrets/cloudflare.ini
sudo chmod 600 /root/.secrets/cloudflare.ini
sudo certbot certonly --dns-cloudflare \
  --dns-cloudflare-credentials /root/.secrets/cloudflare.ini \
  -d pam.snvcloud.dpdns.org
```

3. Copy the certificate into JumpServer's nginx folder and point the config at it:

```bash
cp /etc/letsencrypt/live/pam.snvcloud.dpdns.org/fullchain.pem /opt/jumpserver/config/nginx/cert/pam.pem
cp /etc/letsencrypt/live/pam.snvcloud.dpdns.org/privkey.pem  /opt/jumpserver/config/nginx/cert/pam.key
```

In `config.txt` set `HTTPS_PORT=443`, `SERVER_NAME=pam.snvcloud.dpdns.org`, `SSL_CERTIFICATE=pam.pem`, `SSL_CERTIFICATE_KEY=pam.key`, then `./jmsctl.sh restart`.

4. Automate renewal with a deploy hook, so the files are copied and JumpServer restarted whenever certbot renews:

```bash
cat > /etc/letsencrypt/renewal-hooks/deploy/jumpserver.sh <<'HOOK'
#!/bin/sh
cp /etc/letsencrypt/live/pam.snvcloud.dpdns.org/fullchain.pem /opt/jumpserver/config/nginx/cert/pam.pem
cp /etc/letsencrypt/live/pam.snvcloud.dpdns.org/privkey.pem  /opt/jumpserver/config/nginx/cert/pam.key
cd /opt/jumpserver-installer-* && ./jmsctl.sh restart
HOOK
chmod +x /etc/letsencrypt/renewal-hooks/deploy/jumpserver.sh
certbot renew --dry-run
```

If you use the Let's Encrypt certificate and HTTPS on the server, you can point the tunnel at `https://localhost:443` instead; with the default HTTP service, leave it on `localhost:80`.

## 6. Troubleshooting

| Symptom | Fix |
| --- | --- |
| "Configuration file has problems" on the tunnel URL | Add the hostname to `DOMAINS=` and restart |
| Tunnel shows *Down* | `systemctl status cloudflared`; the VM needs outbound 443 and 7844 |
| Redirect loop or 502 | Tunnel service URL must match what JumpServer listens on (`http://localhost:80`) |
| Web terminal disconnects | Check WebSockets are allowed (on by default in Cloudflare) |
| `websocket: bad handshake` with `cloudflared access ssh` | Access denied you: check the policy for the SSH hostname |
| certbot DNS error | Token needs DNS Edit permission on the right zone |

## References

- [Cloudflare Tunnel documentation](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
- [Cloudflare Access self-hosted applications](https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-apps/)
- [certbot-dns-cloudflare](https://certbot-dns-cloudflare.readthedocs.io/)
