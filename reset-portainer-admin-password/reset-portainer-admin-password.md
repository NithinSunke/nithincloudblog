## Overview

Use this runbook when the Portainer admin password is forgotten. Portainer provides an official helper image, `portainer/helper-reset-password`, that sets a new random password for the first admin user (user ID 1) directly in Portainer's data volume.

| Item | Value |
| --- | --- |
| Host | Proxmox LXC 108 (portainer) |
| Container | portainer (image portainer/portainer-ce:sts) |
| Data volume | portainer_data → /data |
| UI | https://&lt;portainer-ip&gt;:9443 |

Downtime: Portainer is stopped for about a minute. Containers managed by Portainer keep running.

## Step 1: Open a Shell on the Portainer Host

From the Proxmox host:

```bash
pct enter 108
```

Or use the LXC Console in the Proxmox web UI.

## Step 2: Identify the Container and Data Volume

```bash
docker ps -a --format "table {{.Names}}\t{{.Image}}\t{{.Status}}" | grep -i portainer
docker inspect portainer --format '{{range .Mounts}}{{.Name}} {{.Source}} -> {{.Destination}}{{"\n"}}{{end}}'
```

Expected output in this lab:

```
portainer   portainer/portainer-ce:sts   Up 3 minutes
portainer_data /var/lib/docker/volumes/portainer_data/_data -> /data
```

The mount on `/data` is the one to use. If it is a host folder instead of a named volume, note its path.

## Step 3: Back Up the Data Volume (Recommended)

```bash
docker stop portainer
docker run --rm -v portainer_data:/data -v /root:/backup alpine \
  tar czf /backup/portainer_data-$(date +%F).tgz -C /data .
```

## Step 4: Run the Reset Tool

With Portainer stopped:

```bash
docker stop portainer            # if not already stopped
docker run --rm -v portainer_data:/data portainer/helper-reset-password
```

For a host-folder mount use `-v /path/from/step2:/data` instead.

The first run downloads the image ("Unable to find image … locally" is normal). Expected result:

```
Password successfully updated for user: admin
Use the following password to login: <new-password>
```

Copy the password.

## Step 5: Start Portainer and Log In

```bash
docker start portainer
```

1. Open https://&lt;portainer-ip&gt;:9443.
2. Log in as admin with the generated password.
3. Go to My account → Change password and set a new strong password immediately.
4. Store it in your password manager (or in JumpServer if Portainer is onboarded as a website asset).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Image pull hangs / no such host / TLS handshake timeout | The LXC can't reach Docker Hub — check `ping registry-1.docker.io` and `/etc/resolv.conf`; fix DNS |
| No internet in the LXC | On another machine: `docker pull portainer/helper-reset-password && docker save -o helper.tar portainer/helper-reset-password`; copy it over, then `docker load -i helper.tar` |
| Container name is not portainer | Use the name from Step 2 |
| Unable to find user | The admin has a different username; the tool resets user ID 1 — log in with that account's name |
| Portainer won't start after reset | `docker logs portainer`; restore the backup from Step 3 if needed |
| Portainer runs as a binary/service, not Docker | Stop the service, run the helper against its data folder, start the service |

## Cleanup

```bash
docker image rm portainer/helper-reset-password     # optional
ls -lh /root/portainer_data-*.tgz                   # keep or delete the backup
```

## Security Notes

- Change the generated password straight after logging in.
- Anyone with root on the Docker host can reset this password — restrict host access.
- Consider onboarding Portainer to JumpServer as a website asset so the admin credential is vaulted and sessions are recorded.
