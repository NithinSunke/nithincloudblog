# Securing My Homelab with Microsoft Entra ID and Cloudflare Zero Trust

My homelab apps, SSH servers and Proxmox all sit behind Cloudflare Tunnel and Zero Trust. Until now, logins were by one-time PIN. In this post I replace that with **Microsoft Entra ID (Azure AD)** single sign-on, with MFA and group-based access, on the free Entra tier.

**What you will build**

- Entra ID as the identity provider for Cloudflare Access
- An Entra security group (`Homelab-Admins`) that controls who gets in
- Access policies for apps and for WARP / Cloudflare One Client device enrollment

**Flow:** user opens an app → Cloudflare Access → Entra sign-in + MFA → token with email and groups → Access policy checks the group → allow or deny.

## Prerequisites

- A Cloudflare Zero Trust organization (team domain `<team>.cloudflareaccess.com`)
- A Microsoft Entra tenant (Entra ID Free is enough)
- Global Administrator rights in Entra, to grant admin consent

## Step 1: Register an app in Entra ID

1. In the Azure portal, open **App registrations → New registration**.
2. Name: `Cloudflare Access`. Account type: **Single tenant**.
3. Redirect URI: **Web**, `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback`.
4. Click **Register**. Copy the **Application (client) ID** and **Directory (tenant) ID** from Overview.

![Register an application](images/fig01.png)

![App overview with IDs](images/fig02.png)

## Step 2: Create a client secret

Go to **Certificates & secrets → New client secret**, choose 24 months, and copy the **Value** right away (not the Secret ID). It is shown only once.

![Add a client secret](images/fig03.png)

## Step 3: Add API permissions and grant admin consent

Under **API permissions → Microsoft Graph → Delegated**, add: `openid`, `email`, `profile`, `offline_access`, `User.Read`, `Directory.Read.All`, `Group.Read.All`.

Then click **Grant admin consent for <your directory>**. This step was my fix: without it, group claims never reach Cloudflare.

![Permissions granted](images/fig04.png)

## Step 4: Add Entra ID in Cloudflare and test

1. In Zero Trust, go to **Integrations → Identity providers → Add an identity provider → Microsoft Entra ID**.
2. Paste the client ID, the secret value and the tenant ID. Turn **Support groups** on. Save.
3. Click **Test**. You should see "Your connection works!" with your email, `mfa` in `amr`, and a `groups` list.

![Identity providers](images/fig05.png)

![Entra ID form](images/fig06.png)

![Successful test](images/fig07.png)

## Step 5: Create the access group

Create a **Security** group named `Homelab-Admins` with **Assigned** membership, and copy its **Object ID**. Add your users under **Members**.

Owners are not members. Cloudflare only sees members, so an owner-only user is denied.

![All groups](images/fig08.png)

![Add members](images/fig09.png)

## Step 6: Protect an Access application

In **Access controls → Applications → your app → Policies**, create an **Allow** policy with **Include → Azure Groups → <group Object ID>**. Under **Login methods**, select Microsoft Entra ID. Set the session to 8–24 hours.

The red "Failed to retrieve SCIM groups" message is harmless without SCIM. The pasted Object ID still works.

![Azure Groups policy](images/fig10.png)

## Step 7: Lock down WARP device enrollment

In **Team & Resources → Devices → Management → Device enrollment permissions**, add the same Azure Groups policy, allow Microsoft Entra ID as a login method, run **Test policies**, and save. Then re-enroll a device in the client with your team name and Entra login.

![Enrollment policies and tester](images/fig11.png)

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| No groups in the Test result | Grant admin consent; turn on Support groups |
| AADSTS50011 redirect URI mismatch | Make the Web redirect URI match the callback URL exactly |
| AADSTS7000215 invalid client secret | Paste the secret **Value**, not the ID; rotate if expired |
| User denied though the test works | Add the user as a group **member**, not only owner |
| Only "Global Administrator" in groups | The user has no group memberships yet |
| New member still denied | Log out at `/cdn-cgi/access/logout` and sign in again |
| "Failed to retrieve SCIM groups" | Harmless; paste the Object ID manually |
| Sign-in prompt every few minutes | Raise the policy session duration |
| Login breaks after months | Client secret expired; rotate it |

## Hardening tips

- Rotate the client secret before it expires.
- Enforce MFA with Security Defaults (free) or Conditional Access (P1).
- Keep one break-glass login method until Entra login is proven, then remove temporary policies.
- Review Entra sign-in logs and Cloudflare Access logs regularly.

My homelab now has a single, MFA-protected login for every app and device, controlled by one Entra group.
