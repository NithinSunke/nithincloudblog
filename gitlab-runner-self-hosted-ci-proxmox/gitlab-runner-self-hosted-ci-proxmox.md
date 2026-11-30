## Overview

I wanted a self-hosted CI runner in my Proxmox homelab for a GitLab project. On the way, I hit three errors in a row. Each one taught me something, so this post walks through them in order and then gives the clean setup.

| Item | Value |
| --- | --- |
| Runner host | Ubuntu VM on Proxmox (`github-runner`) |
| Code hosting | GitLab.com (`gitlab.com/<group>/homelab`) |
| Runner | `gitlab-runner` 19.x, shell or Docker executor |
| Mistake to avoid | Using GitHub's `actions-runner` with a GitLab token |

<div class="note warn"><strong>The key lesson</strong>GitHub Actions runners and GitLab runners are different products. A GitHub runner (<code>config.sh</code>) only accepts a GitHub token, and <code>gitlab-runner</code> only accepts a GitLab <code>glrt-</code> token. They can't be mixed.</div>

## Error 1: "Not configured. Run config.sh to configure the runner"

The `actions-runner` systemd service started and then exited straight away:

```
run.sh: An error occurred: Not configured. Run config.(sh/cmd) to configure the runner.
Runner listener exit with terminated error, stop the service, no retry needed.
actions-runner.service: Deactivated successfully.
```

**Cause:** the GitHub runner looks for the `.runner` and `.credentials` files that `config.sh` creates. They didn't exist, because the runner was never registered.

**Check:**

```bash
ls -la /opt/actions-runner/ | grep -E '\.runner|\.credentials'
```

If you really want a GitHub runner, register it with a token from **GitHub → repo → Settings → Actions → Runners → New self-hosted runner**, and run `config.sh` as a non-root user. My code lives on GitLab, though, so the GitHub runner was the wrong tool from the start.

## Error 2: DNS timeout when registering

```
dial tcp: lookup gitlab.com on 192.168.1.12:53: read udp ... i/o timeout
PANIC: Failed to verify the runner.
```

**Cause:** the VM was configured to use 192.168.1.12 as its DNS server, and that server wasn't answering. This has nothing to do with the runner. Nothing on the VM could resolve names.

**Diagnose:**

```bash
cat /etc/resolv.conf
resolvectl status | grep -A2 'DNS Servers'
ping -c2 192.168.1.12        # is the DNS server up?
ping -c2 8.8.8.8             # is there internet at all?
nslookup gitlab.com 8.8.8.8  # does public DNS work?
```

**Fix (systemd-resolved):** point the VM at a DNS server that works, and keep a fallback.

```bash
sudo sed -i 's/^#\?DNS=.*/DNS=192.168.1.1/; s/^#\?FallbackDNS=.*/FallbackDNS=1.1.1.1 8.8.8.8/' /etc/systemd/resolved.conf
sudo systemctl restart systemd-resolved
resolvectl query gitlab.com
```

If the address came from netplan or cloud-init, fix it there too, or it will come back after a reboot.

## Error 3: "API V3 is no longer supported. Use API V4 instead"

Once DNS worked, I ran the GitHub runner's `config.sh` against my GitLab URL:

```
POST https://gitlab.com/api/v3/actions/runner-registration
{"error":"API V3 is no longer supported. Use API V4 instead."}
Response status code does not indicate success: 410 (Gone).
```

**Cause:** `config.sh` speaks GitHub's registration API. GitLab received a GitHub-style request and rejected it. No setting fixes this. Use `gitlab-runner` instead.

## The Correct Setup: GitLab Runner

### Step 1: Install gitlab-runner

```bash
curl -L "https://packages.gitlab.com/install/repositories/runner/gitlab-runner/script.deb.sh" | sudo bash
sudo apt install -y gitlab-runner
gitlab-runner --version
```

### Step 2: Create the runner in GitLab

1. Go to **Project → Settings → CI/CD → Runners → New project runner**.
2. Add tags (for example `homelab, shell`), and decide whether it can run untagged jobs.
3. Click **Create runner** and copy the `glrt-...` token. It's shown only once.

### Step 3: Register it

```bash
sudo gitlab-runner register \
  --non-interactive \
  --url https://gitlab.com \
  --token "$GLRT_TOKEN" \
  --executor shell \
  --description homelab-runner
```

For jobs in isolated containers, use the Docker executor:

```bash
sudo gitlab-runner register --non-interactive \
  --url https://gitlab.com --token "$GLRT_TOKEN" \
  --executor docker --docker-image alpine:latest \
  --description homelab-docker-runner
```

### Step 4: Verify

```bash
sudo gitlab-runner verify
sudo systemctl status gitlab-runner --no-pager
sudo gitlab-runner list
```

In GitLab, the runner should show a green dot under **Settings → CI/CD → Runners**.

### Step 5: Test with a pipeline

Add a `.gitlab-ci.yml` file to the repo:

```yaml
stages: [test]

hello:
  stage: test
  tags: [homelab]
  script:
    - hostname
    - uname -a
    - echo "Runner works"
```

Push it and watch the job run on your VM.

### Step 6: Remove the GitHub runner

```bash
sudo systemctl disable --now actions-runner
```

## Best Practices

- **Treat the `glrt-` token as a password.** Put it in a variable (`read -s GLRT_TOKEN`) instead of typing it into a command line, and don't share it in screenshots. If it leaks, reset it under Settings → CI/CD → Runners.
- **Use a dedicated VM or LXC** for the runner. CI jobs run arbitrary code from the repo.
- **Prefer the Docker executor** for untrusted or mixed workloads. The shell executor runs jobs as the `gitlab-runner` user directly on the host.
- **Use tags** so jobs only land on runners meant for them.
- **Fix DNS first.** Most "runner can't connect" errors are DNS or network errors.
- **Keep the runner updated** with `sudo apt upgrade gitlab-runner`. It must stay compatible with GitLab.com.
- **Set `concurrent`** in `/etc/gitlab-runner/config.toml` to match the VM's CPU and RAM.

## Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `Not configured. Run config.sh` | GitHub runner never registered | Register it, or use `gitlab-runner` for GitLab |
| `lookup gitlab.com ... i/o timeout` | DNS server down | Fix `/etc/systemd/resolved.conf` or netplan |
| `API V3 is no longer supported` (410) | GitHub runner pointed at GitLab | Use `gitlab-runner register` |
| `403 Forbidden` on register | Token expired or used already | Create a new runner token |
| Jobs stuck on "pending" | Tag mismatch, or runner offline | Check tags and `gitlab-runner verify` |
