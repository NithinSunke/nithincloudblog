## Overview

Use this runbook to onboard any Linux VM (Ubuntu, Debian, Oracle Linux, RHEL) to the homelab JumpServer (v5.2.1-ce on pam01, 10.0.1.8) so users connect through JumpServer with vaulted credentials and recorded sessions.

Flow: prepare the VM → create the asset → add the account → test → authorize users → connect → audit.

Replace the example values:

| Placeholder | Example |
| --- | --- |
| VM name | app01 |
| VM IP | 10.0.1.30 |
| Login account | jmsuser |
| JumpServer user | nsunke |

## Step 1: Prepare the Linux VM

### 1.1 Create a dedicated account

```bash
# Ubuntu / Debian
sudo adduser jmsuser
sudo usermod -aG sudo jmsuser

# Oracle Linux / RHEL
sudo useradd -m jmsuser && sudo passwd jmsuser
sudo usermod -aG wheel jmsuser
```

### 1.2 Choose the authentication method

**Option A — SSH key (recommended):**

```bash
sudo -u jmsuser mkdir -p /home/jmsuser/.ssh
sudo -u jmsuser ssh-keygen -t ed25519 -N "" -f /home/jmsuser/.ssh/id_ed25519
sudo -u jmsuser bash -c 'cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys'
sudo cat /home/jmsuser/.ssh/id_ed25519     # copy into JumpServer in Step 3, then delete the file
```

**Option B — password:** make sure SSH password login is enabled (Ubuntu cloud images disable it in a drop-in file):

```bash
sudo sshd -T | grep -i passwordauthentication
grep -ri passwordauthentication /etc/ssh/sshd_config /etc/ssh/sshd_config.d/
sudo sed -i 's/^PasswordAuthentication no/PasswordAuthentication yes/' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf
sudo systemctl restart ssh      # RHEL/OL: sudo systemctl restart sshd
```

### 1.3 Allow SSH from JumpServer

```bash
# Ubuntu (ufw)
sudo ufw allow from 10.0.1.8 to any port 22 proto tcp
# Oracle Linux / RHEL (firewalld)
sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=10.0.1.8 service name=ssh accept' && sudo firewall-cmd --reload
```

If the VM is the JumpServer host itself, allow the Docker subnet 192.168.250.0/24 instead, and use its real IP (never 127.0.0.1).

### 1.4 Verify from JumpServer

```bash
nc -vz 10.0.1.30 22
sudo docker exec jms_koko bash -c "timeout 5 bash -c '</dev/tcp/10.0.1.30/22' && echo OK || echo BLOCKED"
```

## Step 2: Create the Asset

Console → Assets → Create → Host → Linux:

| Field | Value |
| --- | --- |
| Name | app01 |
| Address | 10.0.1.30 (or a hostname resolvable from JumpServer) |
| Platform | Linux |
| Node | DEFAULT or a folder like /Lab/Linux |
| Zone | empty (only for gateways) |
| Protocols | ssh 22 (the OS SSH port, not 2222) |

## Step 3: Add the Account

In the asset form → Accounts → Add:

| Field | Value |
| --- | --- |
| Username | jmsuser |
| Secret type | SSH key (paste private key) or Password |
| Privileged | On if the account has sudo |
| Push now | Off (account already exists) |

Submit.

## Step 4: Test Connectivity

Open the asset → Test connectivity, then Accounts → Test. Connectivity should show a green OK.

## Step 5: Authorize Users

Console → Policies → Authorizations → Create:

| Field | Value |
| --- | --- |
| Name | linux-admins-app01 |
| Users / Groups | nsunke (prefer a user group) |
| Assets / Nodes | app01 (or the whole node) |
| Accounts | Specified accounts → jmsuser |
| Protocols | ssh |
| Actions | Connect, Upload/Download, Copy/Paste |
| Validity | Set an expiry for temporary access |

## Step 6: Connect

| Method | How |
| --- | --- |
| Web terminal | Log in to JumpServer → Workbench → My assets → app01 → Connect → Web CLI |
| JumpServer Client | Double-click app01 in the asset tree |
| SSH (LAN / WARP) | `ssh nsunke@10.0.1.8 -p 2222`, then pick the asset |
| SSH via Cloudflare | `ssh js` (ProxyCommand `cloudflared access ssh` to a tunnel hostname → 10.0.1.8:2222) |

## Step 7: Audit

Console → Audits → Sessions shows who connected, from where, duration, command list and a full replay. Live sessions can be monitored or terminated.

## Organise with Nodes

Nodes are folders in the asset tree. Right-click DEFAULT → Create node to build a structure such as Linux/Oracle-DB, Linux/Infra, Web-Apps, Windows. Authorize user groups to nodes so new assets dropped into a node are automatically available to the right team.

## Bulk Onboarding

For many VMs: Console → Assets → Import → download the CSV template, fill name, address, platform, node, then import. Add accounts afterwards from an account template (Accounts → Templates) so every VM gets the same jmsuser credential.

## Troubleshooting

| Symptom | Cause / Fix |
| --- | --- |
| refused login for execution account | SSH rejected the login: password auth disabled, wrong password or key. Check `/var/log/auth.log` (RHEL: `/var/log/secure`) and `sshd -T` |
| Timeout | Firewall or routing between JumpServer and the VM; test with nc and the koko check |
| Failed password for jmsuser | Reset with passwd and update the JumpServer account |
| User jmsuser not allowed | Add jmsuser to AllowUsers in sshd_config |
| Asset not visible to user | Authorization inactive or expired; refresh My assets |
| ssh -p 2222 to the public name times out | Cloudflare only carries HTTPS; use the cloudflared ProxyCommand or WARP |

## Security Checklist

- Dedicated account per purpose (jmsuser), never personal or default accounts.
- SSH keys over passwords; consider JumpServer account rotation later.
- Restrict SSH on the VM to JumpServer's IP so users can't bypass the bastion.
- Authorize groups to nodes, and set an expiry on temporary access.
- Enable MFA for JumpServer users and review session recordings.
