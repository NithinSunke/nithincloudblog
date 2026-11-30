# Install JumpServer CE on a Proxmox VM

Part 2 of the PAM series. I create an Ubuntu VM on Proxmox, install JumpServer CE with its one-line installer, open the right ports, and fix the 'Configuration file has problems' banner that blocks the first login.
## 1. What we are building

One VM, **pam01**, that runs every JumpServer component in Docker. The installer handles Docker, MariaDB, Redis and the JumpServer containers, so the OS only needs to be a clean, up-to-date Linux.

| Requirement | Value used |
| --- | --- |
| OS | Ubuntu 24.04 LTS (any Debian or RHEL family works) |
| CPU / RAM | 4 vCPU / 8 GB (JumpServer's documented minimum is 4c8g) |
| Disk | 100 GB on SSD (recordings grow over time) |
| Architecture | x86_64, kernel 4.0 or later |
| IP (example) | 192.168.1.50, static |

## 2. Create the VM in Proxmox

1. Upload the Ubuntu 24.04 server ISO to the `local` storage (Datacenter → node → local → ISO Images → Upload).
2. Click **Create VM** and use:
    - **General:** name `pam01`, tick *Start at boot*.
    - **OS:** the Ubuntu ISO, type Linux 6.x.
    - **System:** SCSI controller *VirtIO SCSI single*, tick *Qemu Agent*.
    - **Disks:** 100 GB on your SSD pool, *Discard* and *IO thread* on.
    - **CPU:** 4 cores, type `host`.
    - **Memory:** 8192 MB, ballooning off.
    - **Network:** VirtIO on your LAN bridge (`vmbr0`), or the PAM VLAN tag if you use one.
3. Install Ubuntu with a static IP and the OpenSSH server.

After the first boot, prepare the OS:

```bash
sudo apt update && sudo apt -y full-upgrade
sudo apt -y install qemu-guest-agent curl chrony ufw
sudo systemctl enable --now qemu-guest-agent chrony
sudo timedatectl set-timezone Asia/Kolkata
sudo hostnamectl set-hostname pam01
```

Correct time matters: MFA codes and session timestamps depend on it. Take a Proxmox snapshot now (`clean-os`) so you can roll back if the install goes wrong.

## 3. Install JumpServer with the one-line installer

Run the installer as root:

```bash
sudo -i
curl -sSL https://github.com/jumpserver/jumpserver/releases/latest/download/quick_start.sh | bash
```

The script downloads the installer to `/opt/jumpserver-installer-<version>`, installs Docker, pulls the images and asks a few questions. The defaults are fine for a lab: data goes to `/data/jumpserver` and the main configuration to `/opt/jumpserver/config/config.txt`. Pulling images takes a while; let it finish.

Day-to-day management uses `jmsctl.sh`:

```bash
cd /opt/jumpserver-installer-*
./jmsctl.sh start      # start all containers
./jmsctl.sh stop       # stop (keeps the database up)
./jmsctl.sh down       # stop everything
./jmsctl.sh restart
./jmsctl.sh status
./jmsctl.sh backup_db  # dump the database
./jmsctl.sh tail       # follow the logs
```

## 4. Open the firewall

```bash
ufw allow 22/tcp     # OS SSH for you
ufw allow 80/tcp     # web UI
ufw allow 443/tcp    # web UI over HTTPS
ufw allow 2222/tcp   # JumpServer SSH gateway (KoKo)
ufw enable
```

## 5. Fix "Configuration file has problems and cannot be logged in"

On my first visit to `http://10.0.1.8` the login page showed a red banner:

> Configuration file has problems and cannot be logged in ... setting the configuration item DOMAINS=10.0.1.8

JumpServer only accepts logins on addresses listed in `DOMAINS`, which protects against host-header and CSRF attacks. Add every address and hostname you'll use, comma-separated, with no spaces:

```bash
vi /opt/jumpserver/config/config.txt
```

```
DOMAINS=10.0.1.8,pam.snvcloud.dpdns.org
```

If you browse with a port, such as `10.0.1.8:8080`, include it in the entry. Then restart and wait about a minute:

```bash
cd /opt/jumpserver-installer-*
./jmsctl.sh restart
```

Refresh the page and the banner is gone. Listing the future public hostname now saves a restart when you add the Cloudflare Tunnel later.

## 6. First login

Log in with the default administrator account. The installer prints the default credentials at the end of its run (on recent versions `admin` / `ChangeMe`). JumpServer forces a password change at first login; pick a long one and store it in your password manager.

Next, follow [Users and MFA in JumpServer](../jumpserver-users-mfa/jumpserver-users-mfa.html) to create named admins, make MFA mandatory and retire the built-in `admin`.

## 7. Troubleshooting

| Symptom | Fix |
| --- | --- |
| Red "Configuration file has problems" banner | Add the address to `DOMAINS=` in `config.txt`, then `./jmsctl.sh restart` |
| Page doesn't load after install | `./jmsctl.sh status`; wait for all containers to show healthy |
| Installer fails pulling images | Check DNS and outbound internet from the VM, then re-run `./jmsctl.sh install` |
| MFA codes rejected | Fix the clock: `timedatectl` should show *System clock synchronized: yes* |
| Disk filling up | Recordings live under `/data/jumpserver`; move them to object storage or grow the disk |

## References

- [JumpServer v4 online install](https://docs.jumpserver.org/zh/v4/en/installation/setup_linux_standalone/online_install/)
- [JumpServer installer on GitHub](https://github.com/jumpserver/installer)
