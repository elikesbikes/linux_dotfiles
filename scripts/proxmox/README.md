# Proxmox Backup & Monitoring Scripts

This directory contains Proxmox-related automation scripts used for backup
validation, monitoring, and notifications.

The scripts are designed to be:
- cron-safe
- host-agnostic
- runnable locally or remotely
- notification-enabled via **ntfy**

---

## 📁 Directory Layout

```
/home/ecloaiza/scripts/proxmox
├── proxmox-backup-ntfy.sh
├── proxmox-backup-ntfy-remote.sh
├── hailmary-backup-report      (installed on the Proxmox host, see Remote Execution)
├── README.md
```

> Environment files are **never stored in this directory**.
> All `.env` files live in `/home/ecloaiza/` and are excluded from Git.

---

## 🔔 Notifications

All scripts send notifications via **ntfy**.

- **Server:** https://ntfy.home.elikesbikes.com
- **Topic:** backups
- Messages are **plain text only**
- No attachments are sent

Notifications include:
- Backup success or failure
- Backup start time
- Backup finish time
- Duration
- Hostname

---

## 🕒 Scheduling (n8n, not cron)

Since 2026-12-01 nothing here runs from a crontab (owner rule: no crontab lines; n8n schedules jobs).
On hailmary the n8n workflow **MCC — Proxmox Backup Report** (Sundays 4 PM) calls the MCC runner
(`POST /run/proxmox-backup-report`), which runs `proxmox-backup-ntfy-remote.sh` unchanged through
`mcc/domains/infra/tools/host_job.py`. A failed run posts to `#infra`.

The scripts do not depend on the current working directory, so they also run by hand.

---

## 🌍 Remote Execution

Some scripts support running from a **remote Ubuntu host** via SSH.

Requirements:
- SSH key-based access to the Proxmox host
- `pvesh` available on the target system

### hailmary's key is read-only (2026-12-07, adastra#195)

hailmary signs only with its own key. On `proxmox-prod-1` that key is in root's `authorized_keys`
with `restrict,command="/usr/local/sbin/hailmary-backup-report"`, so it can run only the two commands
`proxmox-backup-ntfy-remote.sh` needs (`date -d 'today 00:00' +%s` and
`pvesh get /cluster/tasks --output-format json`). No shell, no forwarding; anything else exits 126 and
is logged on the Proxmox host (`journalctl -t hailmary-backup-report`).

`hailmary-backup-report` in this directory is the copy of that wrapper. **If you change a remote
command in the report script, change the wrapper to match and copy it to the Proxmox host**
(`/usr/local/sbin/hailmary-backup-report`, root, mode 755), or the report fails with exit 126.

Test from hailmary (prints an epoch number):

```
ssh -o BatchMode=yes root@proxmox-prod-1s "date -d 'today 00:00' +%s"
```

Tested 2026-12-07 from hailmary: both commands work; `id`, a shell, a chained command and a port
forward are refused. Not yet seen: the Sunday 4 PM scheduled run.

---

## 📦 Dependencies

On Proxmox hosts:
- pvesh
- jq
- curl

On remote hosts (if used):
- ssh
- curl

---

## 🔐 Configuration

Configuration is provided via environment files located in `/home/ecloaiza/`.

Guidelines:
- Env files are **not** stored in this repository
- Env files must be readable by root
- Sensitive values (API keys, tokens) must never be hardcoded

---

## 🛠 Design Principles

- Fail loudly and notify
- No silent failures
- No assumptions about working directory
- Minimal logic in cron, logic lives in scripts
- Iterative changes only, no destructive rewrites

---

## 📜 Logging

Scripts log execution details to the system journal or to log files where
appropriate. Check logs when troubleshooting unexpected behavior.

---

## ✅ Status

These scripts are actively used in production and have been validated for:
- job success detection
- job failure detection
- job-not-run detection
- clean notification delivery
## Author

ELIKESBIKES (Tars)
