## Introduction

When I created a user in my self-hosted JumpServer (v5.2.1-ce) with "send password reset link by email", nothing arrived. JumpServer's email settings were simply empty. This post sets up Gmail as the SMTP server, fixes the "Please run connect() first" error I hit, and fixes the second surprise: the emails arrived in Chinese.

## How JumpServer Sends Email

Emails are sent by the background worker (the `jms_celery` container), not by the web console. That means:

- SMTP settings must be saved before testing.
- Errors show up in the celery/core logs, not on screen.
- The language of the email comes from the system setting, not from the language you picked in the web UI.

## Step 1: Create a Gmail App Password

Gmail won't accept your normal password for SMTP.

1. Go to myaccount.google.com → Security and turn on **2-Step Verification**.
2. Open myaccount.google.com/apppasswords.
3. Name it `JumpServer` and click **Create**.
4. Copy the 16-character password and remove the spaces.

## Step 2: Configure SMTP in JumpServer

Go to **System settings → Notifications → Email**:

| Field | Value |
| --- | --- |
| Service | SMTP |
| Host | smtp.gmail.com |
| Port | 587 |
| Account | yourname@gmail.com |
| Password | the 16-character app password |
| Sender | yourname@gmail.com (same as Account) |
| Use ssl/tls | TLS |

Port and encryption must match: **587 with TLS**, or **465 with SSL**. Never mix them.

## Step 3: Save, Then Test

1. Click **Submit** first — the test uses the saved settings, as the banner on the page warns.
2. Enter your own address in **Recipients**.
3. Click **Test connection** and check the inbox and spam folder.

## Step 4: Set the Site URL

Password-reset emails contain a link, built from **System settings → General → Site URL**. Set it to the address users actually open, e.g. `https://js.lab.example.com`. If it is empty or localhost, the email arrives but the link doesn't work.

## Step 5: Create Users with the Email Option

When creating a user, set **Password strategy** to "Reset link will be sent to the user's email". With "Custom password", no email is sent at all.

For an existing user: **Users → user → More (…) → Send reset password email**.

## Issue 1: "Please run connect() first"

My first test failed with this error. It means JumpServer never managed to open a connection to Gmail — the connection dropped before login, so it is a network or TLS mismatch problem, not a password problem.

**Fixes, in order:**

1. Make sure you clicked **Submit** before **Test connection**.
2. Try **port 465 with SSL** instead of 587 with TLS.
3. Check that the server can reach Gmail:

```bash
nc -vz smtp.gmail.com 587
nc -vz smtp.gmail.com 465

# From inside the container too
docker exec -it jms_core bash -c "timeout 5 bash -c '</dev/tcp/smtp.gmail.com/465' && echo OK || echo BLOCKED"
```

If it is blocked, check the router, the Proxmox firewall, and — for cloud VMs — the provider (many block or limit outbound SMTP). If it fails only inside the container, fix Docker's DNS in `/etc/docker/daemon.json` (e.g. `"dns": ["8.8.8.8"]`) and run `jmsctl restart`.

Read the real error in the logs:

```bash
docker logs jms_core --tail 100 2>&1 | grep -iA5 smtp
docker logs jms_celery --tail 300 2>&1 | grep -iE "mail|smtp|send"
```

| Log error | Meaning |
| --- | --- |
| Connection refused / timeout | Port blocked or wrong host |
| SMTPAuthenticationError 535 | Wrong password or no app password |
| SSL: WRONG_VERSION_NUMBER | SSL used with 587 or TLS with 465 — swap them |
| Sender address rejected | Sender doesn't match the SMTP account |

## Issue 2: Emails Arrive in Chinese

Once mail worked, the "password reset successful" email arrived in Chinese even though the web UI was in English. The cause is this line in `/opt/jumpserver/config/config.txt`:

```
LANGUAGE_CODE=zh
```

The worker uses this system-wide language. Fix it (and the time zone while you're there):

```bash
sudo sed -i 's/^LANGUAGE_CODE=zh/LANGUAGE_CODE=en/' /opt/jumpserver/config/config.txt
sudo sed -i 's#^TZ=Asia/Shanghai#TZ=Asia/Kolkata#' /opt/jumpserver/config/config.txt
grep -E "LANGUAGE_CODE|^TZ" /opt/jumpserver/config/config.txt
sudo jmsctl restart
```

If some emails are still in Chinese, check the user's language under Profile → Preferences, and the templates under System settings → Notifications → Email → Template.

## Limits of Gmail

- About 500 emails a day — plenty for a lab.
- The sender is always your Gmail address. To send from your own domain, use a service like Brevo or Zoho with your domain configured.

## Checklist

1. App password created (2-Step Verification on).
2. smtp.gmail.com, 587 + TLS (or 465 + SSL), sender = account.
3. Submit, then Test connection.
4. Site URL set.
5. `LANGUAGE_CODE=en`, `jmsctl restart`.
6. Users created with the email reset-link option.
