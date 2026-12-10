# Hytale Management

Hytale management lets Discord members check a co-hosted Hytale service and lets trusted helpers manage and update it from Discord. The bot does not run arbitrary shell commands; it calls one local management script with one allowlisted action.

## Commands

| Command | Purpose |
| --- | --- |
| `/grate hytale help` | Explain Hytale commands, settings, permissions, operations flow, and troubleshooting. |
| `/grate hytale join` | Print public server address and the active password when password protection is enabled. |
| `/grate hytale status` | Check the Hytale service status. |
| `/grate hytale logs` | Show recent service logs. |
| `/grate hytale start` | Start the Hytale service. Manager role only. |
| `/grate hytale stop` | Stop the Hytale service. Manager role only. |
| `/grate hytale restart` | Restart the Hytale service. Manager role only. |
| `/grate hytale check-update` | Check whether a Hytale server update is available without applying it. |
| `/grate hytale update` | Update the Hytale server and restart it. Manager role only. |
| `/grate hytale set-channel` | Set the only channel where Hytale commands work. Manager role only. |
| `/grate hytale set-password` | Set and enable the Hytale server password. Manager role only. |
| `/grate hytale toggle-password` | Turn Hytale password protection on or off. Manager role only. |

Operational Hytale command responses are ephemeral. `/grate hytale help`, `join`, `status`, `logs`, and `check-update` are available without the Hytale manager role so people can discover setup, join information, and read-only server state. Commands that change server state or settings require the configured Hytale manager role. If `/grate hytale set-channel` has been used, all Hytale commands only work in that configured channel. If the configured channel is deleted, the bot clears the setting on the next Hytale command and allows Hytale commands everywhere until a new channel is set.

## Script Contract

The bot calls `hytale-manage.sh` for every Hytale action. By default, the script path is:

```text
~/hytale/hytale-manage.sh
```

The bot only passes one of these fixed action arguments:

- `status`
- `logs`
- `start`
- `stop`
- `restart`
- `check-update`
- `update`

The bot passes `SERVICE_NAME` to the script for every action. For `check-update` and `update`, it also passes `DOWNLOAD_TIMEOUT_SECONDS`.

The script is expected to write human-readable output and structured JSON progress lines. JSON progress lines should look like:

```json
{"timestamp":"2026-04-30T13:10:02Z","source":"hytale-manage","stage":"update","status":"running","message":"running updater"}
```

The bot streams JSON progress states back to Discord and includes trimmed non-JSON output in the final `status`, `logs`, and `check-update` responses. During `check-update` or `update`, if the updater prints an `http://` or `https://` authentication URL, the bot sends that link as an ephemeral Discord message. Failed commands include the latest parsed failure state and trimmed script output.

## Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `HYTALE_MANAGER_ROLE_ID` | Required | Discord role allowed to use Hytale management commands. |
| `HYTALE_MANAGE_SCRIPT` | `~/hytale/hytale-manage.sh` | Path to the management script. |
| `HYTALE_DIR` | `~/hytale` | Hytale install directory containing `Server/config.json`. |
| `HYTALE_SERVICE_NAME` | `hytale-server.service` | Service name passed to the script as `SERVICE_NAME`. |
| `HYTALE_COMMAND_TIMEOUT_SECONDS` | `15` | Timeout for status, logs, start, stop, and restart; minimum `1`. |
| `HYTALE_DOWNLOAD_TIMEOUT_SECONDS` | `1800` | Timeout for `/grate hytale check-update` and `/grate hytale update`; also passed to the script as `DOWNLOAD_TIMEOUT_SECONDS`; minimum `1`. |

`HYTALE_COMMAND_TIMEOUT_SECONDS` intentionally stays short for normal management commands. Long update and download work uses `HYTALE_DOWNLOAD_TIMEOUT_SECONDS`.

Password commands preserve unknown `Server/config.json` fields, write Hytale's top-level `Password` field for server enforcement, and keep bot-managed password state under `GrateBot`. Disabling password protection leaves the remembered password under `GrateBot` but clears Hytale's `Password` field to `""`. `/grate hytale join` resolves the host public IP with `https://api.getpublicip.com/ip`, prints only the IP address plus password when enabled, and remembers the last successful IP in `grate-bot-settings.json` so join info can still work if the lookup is temporarily unavailable.

## Operations Flow

1. Run `/grate hytale status`.
2. If players report issues, run `/grate hytale logs`.
3. Use `/grate hytale start` only when the service is stopped.
4. Use `/grate hytale restart` when status/logs suggest the service is wedged.
5. Use `/grate hytale stop` when intentionally taking the server offline.
6. Use `/grate hytale check-update` to see whether a new server build is available.
7. Use `/grate hytale update` when applying a new server build.
8. Re-check `/grate hytale status`.

## Check Update Behavior

`/grate hytale check-update` calls the configured management script:

```text
HYTALE_MANAGE_SCRIPT check-update
```

The manager script is responsible for checking update state without stopping, updating, or restarting the service. The migrated downloader updater runs the Hytale Downloader CLI with `-print-version` to find the latest server version for the configured patchline, then compares that to the installed server version inferred from `Server/HytaleServer.jar` or the latest downloaded server zip.

## Update Behavior

`/grate hytale update` calls the configured management script:

```text
HYTALE_MANAGE_SCRIPT update
```

The manager script is responsible for stopping the service if needed, running the updater, forwarding updater progress, and starting the service again after the update.

With the bundled downloader, the manager checks the configured patchline using `-print-version` before stopping the game. If credentials are missing or Hytale rejects the saved grant, the update command ends with a private device link. Open the link, approve the downloader, then run `/grate hytale update` again. The first command only authorizes the downloader. The game stays online while the downloader waits. If the link expires, run the command again for a fresh link.

The bundled update and version check share a lock in the Hytale directory. A command issued while authorization is pending reports that the downloader is busy. Custom update commands keep their own authorization and service-management behavior. The packaged recovery helper requires Python 3 and the Linux `flock` utility.

## Host Setup

When deployed with `deploy/deploy-grate-bot.sh`, the bot runs the scripts directly from the checked-out repository. Deploy writes `HYTALE_MANAGE_SCRIPT` in the bot environment file so it points at:

```text
<repo>/deploy/hytale-manage.sh
```

The repository scripts must be executable:

```sh
chmod +x deploy/hytale-manage.sh deploy/hytale-update.sh deploy/hytale-downloader-update.sh
```

If the repo is checked out under a private home directory such as `/home/ubuntu`, deploy installs `acl` when needed and grants narrow ACL access for the bot user. Alternatively, keep the checkout under a service path such as `/srv/grate-bot` or `/opt/grate-bot`.

`hytale-update.sh` delegates the Hytale-specific downloader work to configured commands. The deploy script seeds these commands automatically to call the migrated legacy downloader workflow in `deploy/hytale-downloader-update.sh`:

```sh
HYTALE_CHECK_UPDATE_COMMAND='<repo>/deploy/hytale-downloader-update.sh check-update'
HYTALE_UPDATE_COMMAND='<repo>/deploy/hytale-downloader-update.sh update'
```

Override these in `/etc/grate-bot/grate-bot.env` only if this host uses a different Hytale update tool. `HYTALE_CHECK_UPDATE_COMMAND` must not stop, update, extract server files, or restart the service.

Deploy also seeds `HYTALE_DIR` to the deploy user's `~/hytale` and `BACKUP_DIR` to the deploy user's `~/hytale-backups` when they are missing, then grants the bot user ACL access to those directories.

The scripts use `sudo -n`, so the bot's host user needs passwordless sudo for the commands the scripts run. If Discord shows `sudo: a password is required`, the sudoers entry is missing or does not match the command path/service name. It also needs permission to read service logs with `journalctl`; on Ubuntu, that usually means membership in a journal-reading group such as `systemd-journal`.

After start, restart, and update, `hytale-manage.sh` waits for the service to remain active before reporting success. This verifies systemd startup, but it does not prove external clients can complete a QUIC handshake. Hytale uses QUIC over UDP, so connection failures after a healthy start usually need server logs plus UDP bind/firewall checks for port `5520` or the custom `--bind` port.

Deployment and service setup details live in [../MAINTAINER_SETUP.md](../MAINTAINER_SETUP.md).

## Troubleshooting

- If commands say controls are not set up, set `HYTALE_MANAGER_ROLE_ID`.
- If you lack permission for a manager-only command, ask for the configured Hytale manager role.
- If a command fails to start, check `HYTALE_MANAGE_SCRIPT` and make sure the script exists and is executable by the bot user. For repo paths under `/home/ubuntu`, deploy should install `acl` and grant access automatically; if apt is misconfigured or blocked, move the checkout under `/srv/grate-bot` or `/opt/grate-bot`.
- If a script action fails with `sudo: a password is required`, configure passwordless sudo for the bot host user and verify it with `sudo -u BOT_USER sudo -n systemctl status hytale-server.service --no-pager`.
- If a script action fails for another reason, check host sudoers, systemd permissions, journal access, and the script output shown in Discord.
- If update reports success but clients get `QUIC handshake failed`, run `/grate hytale logs`, confirm the service stayed active, and verify UDP traffic is allowed for port `5520` or the custom Hytale bind port.
- When an update returns a device link, authorize in your browser and run the update command again.
- If output is trimmed, use host access for deeper investigation.
