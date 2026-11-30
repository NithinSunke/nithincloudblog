## Introduction

Once you have more than a handful of assets in JumpServer, a flat list becomes hard to manage — and granting access asset by asset doesn't scale. JumpServer solves this with **nodes**: folders in the asset tree that you can nest, and that you can use directly in authorizations.

## What a Node Is

- A folder in the asset tree (left side of Console → Assets).
- Nodes can be nested to any depth.
- One asset can belong to several nodes.
- Users see the same tree under My assets and in the JumpServer Client.
- Authorizations, connectivity tests and account pushes can target a whole node.

## Step 1: Create Nodes

1. Go to **Console → Assets → Assets**.
2. In the asset tree, right-click **DEFAULT** (or hover and click ⋯).
3. Choose **Create node**, type a name, press Enter.
4. Right-click the new node → **Create node** to make a sub-node.

The same menu renames and deletes nodes, and nodes can be dragged to reorganise the tree.

## Example Layout for a Homelab

```
DEFAULT
├── Linux
│   ├── Oracle-DB        (ol8db01, ol8db02)
│   └── Infra            (jumpserver, nfssrv01)
├── Web-Apps             (proxmox, vault, portainer)
├── Windows
└── OCI
```

Group by what people need access to together — by team, environment (prod/test) or function — rather than by technology alone.

## Step 2: Put Assets in Nodes

| Goal | How |
| --- | --- |
| One asset | Edit it and change the Node field (multi-select) |
| Several assets, add | Tick them → Actions → Add to node |
| Several assets, move | Tick them → Actions → Move to node |
| New assets | Choose the node in the create form |
| Bulk import | Fill the node path column in the import CSV |

## Step 3: Authorize by Node

Console → Policies → Authorizations → Create:

| Field | Value |
| --- | --- |
| Name | dba-oracle-db |
| User groups | DBA |
| Nodes | Linux/Oracle-DB |
| Accounts | Specified accounts → oracle (or the asset's admin account) |
| Protocols | ssh |
| Actions | Connect, Upload/Download |

Any asset added to Linux/Oracle-DB later is available to the DBA group automatically — no new authorization needed.

## Good Practices

- **Groups to nodes:** authorize user groups to nodes, not users to individual assets.
- **Separate sensitive assets:** keep the JumpServer host itself and the CA/Vault in an admin-only node.
- **Environment split:** use Prod and Test nodes so you can grant test access freely and prod access tightly.
- **Temporary access:** set an expiry date on authorizations for contractors or one-off tasks.
- **Bulk operations:** run Test connectivity on a node after network changes.

## Summary

Nodes take a minute to set up and save hours later: they organise the asset tree for users, and turn access control into a few node-level policies that keep working as you add servers.
