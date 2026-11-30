## Introduction

In a Privileged Access Management (PAM) setup, users should never connect directly to servers with shared credentials. Instead, they log in to a bastion (jump server), which brokers the connection, injects the credential, and records everything they do.

JumpServer is an open-source PAM / bastion host that does exactly this. In this post I walk through the full flow on my self-hosted JumpServer Community Edition (v5.2.1-ce):

1. Prepare a Linux VM with a dedicated login account
2. Add the VM to JumpServer as an asset
3. Fix the most common connectivity error (SSH login refused)
4. Grant a user access through an authorization policy
5. Log in as that user and connect via the web terminal and SSH
6. Review the recorded session

In this lab, the asset is the JumpServer VM itself (10.0.1.8), but the steps are identical for any Linux server.

## Lab Environment

| Component | Value |
| --- | --- |
| JumpServer version | v5.2.1-ce (Community Edition, Docker install) |
| JumpServer host | Ubuntu VM on Proxmox, IP 10.0.1.8 |
| Web URL | https://pam.example.com |
| Target asset | Ubuntu Linux VM (here, the JumpServer host itself) |
| Admin user | admin |
| End user | nsunke (Nithin Sunke) |
| Asset login account | jmsuser |

## Concepts: How JumpServer Models Access

Before clicking around, it helps to understand four objects:

- **Asset** — the target system (Linux host, Windows host, database, web app). Defined by name, address, platform and protocols.
- **Account** — the credential stored on an asset (e.g. jmsuser + password or SSH key). Users never see it; JumpServer injects it at connect time.
- **User** — a person who logs in to JumpServer (e.g. nsunke).
- **Authorization** — the policy that ties users ↔ assets ↔ accounts ↔ allowed actions (connect, upload, download, copy/paste).

The end-to-end flow:

```
User (nsunke) ──login──▶ JumpServer ──(authorization check)──▶ injects jmsuser credential ──SSH──▶ Linux asset
                              │
                              └──▶ session recording + command audit
```

## Step 1: Prepare the Linux VM

Create a dedicated account that JumpServer will use to log in. Avoid reusing the default ubuntu account.

```bash
sudo adduser jmsuser
sudo usermod -aG sudo jmsuser      # RHEL / Oracle Linux: wheel
```

Make sure the JumpServer server can reach the VM on SSH port 22:

```bash
nc -vz <vm-ip> 22
```

> **Adding the JumpServer host itself?** Use its real IP (e.g. 10.0.1.8), not 127.0.0.1 or localhost. JumpServer components run in Docker containers, and localhost inside a container is the container, not your VM. Also use port 22 (the OS sshd), not 2222 (JumpServer's own SSH gateway).

## Step 2: Create the Asset

In the JumpServer console go to **Console → Assets → Assets → Create → Linux** and fill in:

| Field | Value |
| --- | --- |
| Name | jumpserver (any friendly name) |
| Address | 10.0.1.8 |
| Platform | Linux |
| Node | DEFAULT (or a folder such as /Lab/Linux) |
| Zone | leave empty (only needed with gateways) |
| Protocols | ssh 22 (pre-filled) |

## Step 3: Add the Login Account

In the same form, under **Accounts → Add**:

- **Username:** jmsuser
- **Secret type:** Password or SSH key
- **Privileged:** on, if the account has sudo rights
- **Push now:** off (the account already exists on the VM)

Click **Submit**.

## Step 4: Test Connectivity

Open the asset and run **Test connectivity**. You want a green **OK** in the Connectivity column of the asset list.

### Troubleshooting: "refused login for execution account"

My first test failed with:

```
10.0.1.8 refused login for execution account jmsuser.
Please check the execution account credentials.
```

The network was fine — JumpServer reached port 22 — but SSH rejected the login. On Ubuntu cloud images, password authentication is disabled by a cloud-init drop-in file that overrides sshd_config.

Diagnose on the VM:

```bash
sudo tail -20 /var/log/auth.log | grep -i jmsuser
sudo sshd -T | grep -i passwordauthentication
```

**Fix option A — enable password authentication:**

```bash
grep -ri passwordauthentication /etc/ssh/sshd_config /etc/ssh/sshd_config.d/
sudo sed -i 's/^PasswordAuthentication no/PasswordAuthentication yes/' \
  /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf
sudo systemctl restart ssh
sudo sshd -T | grep -i passwordauthentication   # should print: yes
```

**Fix option B (recommended) — use an SSH key and keep passwords off:**

```bash
sudo -u jmsuser ssh-keygen -t ed25519 -N "" -f /home/jmsuser/.ssh/id_ed25519
sudo -u jmsuser bash -c 'cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys'
sudo cat /home/jmsuser/.ssh/id_ed25519
```

Paste the private key into the jmsuser account in JumpServer (Secret type: SSH key), then delete the private key file from the VM.

Other things to check if it still fails:

| Symptom in auth.log | Fix |
| --- | --- |
| Failed password for jmsuser | Reset with `sudo passwd jmsuser` and update the account in JumpServer |
| User jmsuser not allowed | Add jmsuser to `AllowUsers` in sshd_config |
| No log entries at all | Firewall: `sudo ufw allow from 192.168.250.0/24 to any port 22 proto tcp` (JumpServer's Docker subnet) |

After the fix, Test connectivity returns **OK**.

## Step 5: Grant Access with an Authorization

Creating an asset does not give anyone access. As admin, go to **Console → Policies → Authorizations → Create**:

| Field | Value |
| --- | --- |
| Name | nsunke-jumpserver |
| Users | Nithin Sunke (or a user group) |
| Assets | jumpserver (or the whole DEFAULT node) |
| Accounts | Specified accounts → jmsuser |
| Protocols | ssh |
| Actions | Connect, Upload/Download, Copy/Paste |
| Active | Yes |

Click **Submit**.

> **Tip:** In production, authorize user groups to nodes rather than individual users to individual assets. New servers dropped into a node are then automatically available to the right team.

## Step 6: Log In as the End User and Connect

### Option 1: Web terminal (browser)

1. Open https://pam.example.com in a private window and log in as **nsunke**.
2. You land in the **Workbench** (admins switch with the ⇄ icon next to Console).
3. Go to **My assets** — the jumpserver asset is listed.
4. Click **Connect**, choose account **jmsuser** and method **Web CLI**.
5. A terminal opens in the browser, logged in to the VM. The user never saw the jmsuser password or key.

### Option 2: Native SSH client via the JumpServer SSH gateway

```bash
ssh nsunke@10.0.1.8 -p 2222
```

Authenticate with the JumpServer user's password, then pick the asset from the interactive menu (type its number or search by name).

## Step 7: Audit the Session

As admin, go to **Console → Audits → Sessions**. Every session appears with:

- Who connected, from which IP, to which asset and account
- Start / end time and duration
- A full video-style replay of the terminal
- The list of commands executed

You can also monitor and terminate live sessions from the same screen — a core PAM control.

## Security Best Practices

- Use a dedicated asset account (jmsuser), never a personal or default account.
- Prefer SSH keys over passwords for asset accounts.
- Restrict the JumpServer host as an asset to admins only — a shell on the bastion is the keys to the kingdom.
- Grant access to groups and nodes, and set an expiry date on temporary authorizations.
- Enable MFA for JumpServer users (System settings → Security).
- Keep secrets out of screenshots and shared config files (SECRET_KEY, BOOTSTRAP_TOKEN, DB/Redis passwords).
- Configure SMTP (System settings → Notifications → Email) so password-reset and login alerts reach users.

## Conclusion

With a few clicks, JumpServer turns a plain Linux VM into a governed, audited asset: the credential is vaulted, access is controlled by policy, and every session is recorded. The same pattern — asset → account → authorization → connect → audit — applies to Windows (RDP), databases and web apps, which I'll cover in upcoming posts in this PAM lab series.

*Next up: integrating JumpServer logins with Microsoft Entra ID (Azure AD).*
