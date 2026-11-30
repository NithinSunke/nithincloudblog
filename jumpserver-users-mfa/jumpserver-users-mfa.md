# Users, Groups and MFA in JumpServer

Part 3 of the PAM series. A PAM portal is only as strong as its own login. I create named admin and user accounts, organise them into groups, enforce a password and lockout policy, make MFA mandatory for everyone, and retire the built-in admin.
## 1. Why the PAM login matters most

Behind JumpServer sit the passwords for every privileged account you own. If someone guesses the JumpServer admin password, they get all of it. So before onboarding a single server:

- every human gets a **named account** (no shared logins),
- every account uses **MFA**,
- access is granted to **groups**, never to individuals,
- the built-in `admin` is kept only for break-glass recovery.

## 2. Password and lockout policy

Go to **System settings → Security** and set:

| Setting | Value |
| --- | --- |
| Minimum password length | 12 (16 for admins) |
| Complexity | Upper, lower, digit and special character |
| Password expiry | 90 days, or off if you rely on MFA |
| Login failures before lockout | 5 |
| Lockout duration | 30 minutes |
| Session idle timeout | 30 minutes |

## 3. Make MFA mandatory

Still under **System settings → Security** (MFA / login authentication), set **Global enable MFA** so every user must enrol. JumpServer's built-in MFA is TOTP, which works with Google Authenticator, Microsoft Authenticator, Authy or any password manager that supports one-time codes.

At their next login each user sees a QR code:

1. Open the authenticator app and scan the QR code.
2. Enter the 6-digit code to confirm.
3. From then on, every login asks for the code after the password.

TOTP depends on time, so make sure pam01's clock is synced with chrony (`timedatectl` should report *synchronized: yes*).

## 4. Create named users

Go to **Users → User list → Create**.

1. **Your admin account**, e.g. `nithin`: real name, email, system role *System admin*. Log in as it in a private window, set the password and enrol MFA.
2. **A test user**, e.g. `dba01`: system role *User*. You'll use it to check that permissions work as expected.

Keep the number of System admins small. Day-to-day operators only need the *User* role; what they can reach is decided by asset permissions, not by their role.

## 5. Organise users into groups

Go to **Users → User groups** and create one group per job:

| Group | Who | Typical access |
| --- | --- | --- |
| `linux-admins` | Linux operators | `/Lab/Linux` nodes, `root` and sudo accounts |
| `dba-team` | Database admins | `/Prod/DB` nodes, `SYSTEM` and `sa` |
| `windows-admins` | Windows operators | `/Lab/Windows`, `Administrator` |

Add users to groups, and later grant asset permissions to the groups. When someone changes jobs you move them between groups and their access follows.

## 6. Retire the built-in admin

Once your named System admin works with MFA:

1. Log in as `admin` one last time, set a long random password and enrol MFA on a separate device.
2. Store that password and the MFA recovery details offline, for example sealed in your safe.
3. Deactivate the account or leave it unused, and review login logs to confirm nobody uses it.

## 7. When a user loses their phone

As a System admin, open **Users → User list**, select the user and use **Reset MFA**. At their next login they enrol a new device. Check **Audits → Login logs** afterwards for failed attempts from unexpected IPs.

## 8. Optional: log in with your directory

If you run Active Directory or OpenLDAP, JumpServer can authenticate against it under **System settings → Authentication → LDAP**: server URL (`ldap://dc01.snvlab.local:389`), bind DN and password, the user OU, and a filter such as `(sAMAccountName=%(user)s)`. Test the connection, then sync users into their groups. MFA still applies on top of the directory password.

## References

- [JumpServer v4 documentation](https://docs.jumpserver.org/zh/v4/en/)
- Previous: [Install JumpServer CE on a Proxmox VM](../install-jumpserver-ce-on-proxmox-vm/install-jumpserver-ce-on-proxmox-vm.html)
