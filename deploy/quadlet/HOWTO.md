# Deploy YASS on Fedora IoT

YASS runs in a rootless Podman container on the Pi. A systemd user timer runs
one sync at midnight local time and catches up once after downtime.

**Already have your Google token?** Start with [Copy files to the Pi](#copy-files-to-the-pi).
If the files are already on the Pi, go straight to [Build and install YASS](#build-and-install-yass).
To get a new token, [authorize on your laptop](#authorize-on-your-laptop) or
[authorize over SSH](#authorize-over-ssh).

## Prepare the app settings

1. Get the Slack **Bot User OAuth Token** (`xoxb-…`) with `users:read`,
   `users:read.email`, and `users.profile:read`. [Slack app setup](../../README.md#1-slack-app-ask-a-workspace-admin)
2. In Google Cloud, enable the Google Sheets API, create a **Desktop app** OAuth
   client, and download it as `oauth-client.json`. Use a Google account that has
   **Editor** access to the target spreadsheet when granting consent.
   [Enable the Sheets API](https://console.cloud.google.com/apis/library/sheets.googleapis.com) ·
   [Create desktop OAuth credentials](https://developers.google.com/workspace/guides/create-credentials#desktop-app)

For a Workspace-owned project and an account in that organization, use the
**Internal** audience. For a new single-account project you create for your own
use, choose **Personal**. For **External** apps, use **In production** and satisfy
any applicable verification requirements. Google expires Sheets refresh tokens
issued in **External / Testing** after seven days.
[Google OAuth audience settings](https://support.google.com/cloud/answer/15549945)

Keep `.env` and `oauth-client.json` in a private directory on your laptop.
Use plain `KEY=value` lines in `.env`. The spreadsheet ID is the part of its
URL between `/d/` and `/edit`. Use the exact name of the worksheet tab.

```dotenv
SLACK_BOT_TOKEN=xoxb-your-token
SPREADSHEET_ID=your-spreadsheet-id
WORKSHEET_NAME=Members
SECTION_FIELD_ID=Xf0000000000
GOOGLE_AUTH_MODE=oauth
GOOGLE_OAUTH_CLIENT_FILE=./oauth-client.json
GOOGLE_OAUTH_TOKEN_FILE=./oauth-token.json
```

## Authorize on your laptop

Install uv on your laptop and open a terminal in your private credentials
directory. Set `repo` to the absolute path of your YASS checkout.
[Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```bash
repo=/path/to/yass
chmod 600 .env oauth-client.json
```

If you still need `SECTION_FIELD_ID`, run the lookup and save the field ID in
`.env` before proceeding.

```bash
uv run --project "$repo" --locked --no-dev --env-file .env \
  python -m slack_sheet_sync.find_field_id
```

Start consent and sign in as the sheet's editor when the browser opens. The
command saves `oauth-token.json` next to `.env`.

```bash
(umask 077; uv run --project "$repo" --locked --no-dev --env-file .env \
  python -m slack_sheet_sync.google_oauth_setup)
```

## Copy files to the Pi

From the laptop's credentials directory, replace `yass@raspberrypi.local` with
the Pi login you will use for Podman and the timer.

```bash
pi=yass@raspberrypi.local
chmod 600 .env oauth-client.json
ssh "$pi" 'install -d -m 700 ~/.config/yass ~/.local/share/yass'
scp -p .env "$pi":.config/yass/yass.env
scp -p oauth-client.json "$pi":.local/share/yass/
```

If you generated a token on your laptop, copy it too. If you plan to authorize
over SSH, proceed to the build. The Pi will create the token during consent.

```bash
chmod 600 oauth-token.json
scp -p oauth-token.json "$pi":.local/share/yass/
```

| File on the Pi | Used for |
| --- | --- |
| `~/.config/yass/yass.env` | Slack token and sync settings |
| `~/.local/share/yass/oauth-client.json` | Google OAuth client for consent |
| `~/.local/share/yass/oauth-token.json` | Google user credentials for scheduled runs |

## Build and install YASS

On the Fedora IoT Pi, run these commands as the regular user that owns the
credential files. Lingering starts the user's systemd manager at boot and keeps
the timer available after logout. [systemd loginctl](https://freedesktop.org/software/systemd/man/latest/loginctl.html)

```bash
sudo loginctl enable-linger "$(id -un)"
loginctl show-user "$(id -un)" -p Linger
podman info --format 'arch={{.Host.Arch}} cgroups={{.Host.CgroupsVersion}} rootless={{.Host.Security.Rootless}}'
```

Expect `Linger=yes` and `arch=arm64 cgroups=v2 rootless=true`. From the YASS
checkout on the Pi, build the image and install the user units.
[Podman Quadlet documentation](https://docs.podman.io/en/stable/markdown/podman-systemd.unit.5.html)

```bash
podman build --pull=always --tag localhost/yass:local .
install -d ~/.config/containers/systemd ~/.config/systemd/user
install -m 644 deploy/quadlet/yass-sync.container ~/.config/containers/systemd/
install -m 644 deploy/quadlet/yass-sync.timer ~/.config/systemd/user/
systemctl --user daemon-reload
```

## Authorize over SSH

Use this option after copying `.env` and `oauth-client.json` and building the
image on the Pi. From the computer where you will open the browser, start an SSH
session with loopback port forwarding.

```bash
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 yass@raspberrypi.local
```

If you still need `SECTION_FIELD_ID`, look it up from that session and save it
in `~/.config/yass/yass.env`.

```bash
podman run --rm --pull=never --env-file "$HOME/.config/yass/yass.env" \
  --entrypoint /app/.venv/bin/python localhost/yass:local \
  -m slack_sheet_sync.find_field_id
```

In the forwarded SSH session, start the one-time authorization container.

```bash
podman run --rm --pull=never --network=host --userns=keep-id --umask=0077 \
  --env-file "$HOME/.config/yass/yass.env" \
  --volume "$HOME/.local/share/yass:/state:Z" \
  --entrypoint /app/.venv/bin/python localhost/yass:local \
  -m slack_sheet_sync.google_oauth_setup --no-browser --port 8765
```

Open the printed Google sign-in URL in your computer's browser and approve it as
the sheet's editor. Keep the SSH session open until the setup confirms it saved
`~/.local/share/yass/oauth-token.json`. The browser sends the authorization code
through the SSH tunnel. The callback listens on loopback and closes after consent.
[Google desktop OAuth flow](https://developers.google.com/identity/protocols/oauth2/native-app)

## Run the first sync

On the Pi, start the job and look for `sync complete` in the journal. The first
run writes to the configured tab and creates it if needed. The service returns
to `inactive (dead)` after a successful run.

```bash
systemctl --user start yass-sync.service
journalctl --user -u yass-sync.service -n 50 --no-pager
```

Once you have verified the sync, enable the timer.

```bash
systemctl --user enable --now yass-sync.timer
systemctl --user list-timers yass-sync.timer
```

## Maintain the deployment

- **Update YASS.** Pull the updated checkout and repeat the image build. The next
  run uses the rebuilt image. If the units changed, repeat their installation and
  run `systemctl --user restart yass-sync.timer`.
- **Change the schedule.** Check the Pi's local time zone with `timedatectl`.
  Edit `OnCalendar` in `~/.config/systemd/user/yass-sync.timer`, run
  `systemctl --user daemon-reload`, and restart `yass-sync.timer`.
- **Renew Google access.** YASS refreshes Google access using the token stored
  on the Pi. If Google reports `invalid_grant`, check the audience settings, stop
  the timer with `systemctl --user stop yass-sync.timer`, and let any active sync
  finish. Repeat consent using either method above. If you authorize on your
  laptop, copy the new token to the Pi. Run one sync and start the timer again.
