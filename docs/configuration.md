# Configuration

Settings come from three places. The first one that has a value wins:

1. **An environment variable**, prefixed `NOVELHOG_`. With Docker Compose, put it in a `.env` file next to
   `compose.yaml`. An empty value counts as not set.
2. **The settings page**, which saves to the database.
3. **The default.**

## The settings page

Open it with the gear button in the header. It shows where each value comes from. A value set by an environment
variable is locked and names its variable. To edit it on the page, remove the variable, for example from `.env`,
and run `docker compose up -d` (`docker compose restart` keeps the old variables).
**Use default** removes a saved value.

Nothing needs a restart. The worker uses a change from its next task on, within about 30 seconds when it is idle.

| On the page | Variable | Default | Accepted |
|---|---|---|---|
| Check for new chapters at most every | `NOVELHOG_REFRESH_MIN_INTERVAL` | `21600` (6 hours) | 900 (15 minutes) to 31536000 (a year) seconds, not above the next one |
| Check for new chapters at least every | `NOVELHOG_REFRESH_MAX_INTERVAL` | `2592000` (30 days) | The same range, not below the one above |
| Pause between requests | `NOVELHOG_REQUEST_DELAY` | `1` | 0 to 3600 seconds |
| Table of contents pages per sync | `NOVELHOG_MAX_TOC_PAGES` | `1000` | 1 to 100000 |
| Largest download | `NOVELHOG_MAX_IMAGE_BYTES` | `2097152` (2 MB) | 1024 to 52428800 (50 MB) bytes |
| Largest image | `NOVELHOG_MAX_IMAGE_PIXELS` | `40000000` (40 megapixels) | 10000 to 200000000 pixels |
| Shrink to | `NOVELHOG_IMAGE_MAX_DIMENSION` | `1600` | 100 to 20000 pixels on the longest side, or 0 to keep the size |
| Push contact | `NOVELHOG_VAPID_SUBJECT` | unset | `mailto:you@example.com` or `https://example.com` |
| Public URL | `NOVELHOG_PUBLIC_URL` | unset | An HTTPS address without a path, such as `https://novels.example.com` |

The ranges apply to values saved on the page; environment variables are not checked against them.

- novelhog checks a novel at the shortest interval while it gets new chapters, and ever less often, up to the
  longest, while it does not. A new interval applies from each novel's next check; checks already planned stay.
- A public URL saved on the page is used only for push notifications. Set as a variable, its host also passes
  [the host check](#the-host-check).
- The image limits apply to images downloaded from then on. Stored images are kept as they are.

## Set with environment variables only

The page shows these two but cannot change them:

| Variable | Default | |
|---|---|---|
| `NOVELHOG_ALLOWED_HOSTS` | unset | Extra comma-separated host names the API accepts |
| `NOVELHOG_ALLOW_PRIVATE_FETCH` | `false` | `true` lets the worker fetch from private network addresses |

!!! warning "There is no login"
    Anyone who can open novelhog can also change the settings on the page. That is why the two settings above,
    which protect novelhog and your network, can only be changed where novelhog is installed.

These are not shown on the page:

| Variable | Default | |
|---|---|---|
| `NOVELHOG_HTTP_PORT` | `8080` | Caddy's listen port and the published port |
| `NOVELHOG_DATABASE_URL` | `sqlite:////data/db/app.db` | Use `postgresql+psycopg://...` for Postgres |
| `NOVELHOG_VERSION` | `latest` | Image tag that `compose.yaml` runs (a Compose setting, not read by the app) |
| `NOVELHOG_CLAIM_TTL` | `300` | Seconds until the work of a worker that stopped responding is taken over |
| `NOVELHOG_IDLE_SLEEP` | `30` | Seconds the worker waits when there is no work |

`compose.yaml` and the image already take care of the rest. It matters only for a setup of your own, where you
pass the variable to the container yourself:

| Variable | Default | |
|---|---|---|
| `NOVELHOG_FLARESOLVERR_URL` | `http://flaresolverr:8191` | The worker's FlareSolverr |
| `NOVELHOG_WORKER_ID` | `<hostname>:<pid>` | Name of a worker; each worker needs its own |
| `NOVELHOG_DATA_DIR` | `/data` | Holds the SQLite database and the static files |
| `NOVELHOG_SCRAPER_DIR` | `/var/lib/novelhog/scraper` | The worker's scraper cache |
| `NOVELHOG_STATIC_BACKEND` | `local` | Where covers and EPUBs are stored; `local` is the only choice |
| `NOVELHOG_STATIC_BASE_URL` | `/static` | Address the browser loads covers and EPUBs from |

!!! note "Variables set on the worker only"
    If an override file sets one of these variables on `novelhog-worker` alone, move it to `.env`. Otherwise the
    settings page does not know about it and offers an edit that the worker ignores.

## The host check

The API answers only requests addressed to an IP address, `localhost`, the host of `NOVELHOG_PUBLIC_URL` or a
name in `NOVELHOG_ALLOWED_HOSTS`. Only the variables count, not a public URL saved on the settings page.

To open novelhog on your LAN by a host name, for example `http://homeserver:8080`, add that name:
`NOVELHOG_ALLOWED_HOSTS=homeserver`. Otherwise the page shows "This host name is not allowed".

## Web Push

Push notifications need an HTTPS origin (`NOVELHOG_PUBLIC_URL`) and a contact (`NOVELHOG_VAPID_SUBJECT`).
Both can also be set on the settings page, as **Public URL** and **Push contact**.
Service workers, and so installing novelhog as an app, need HTTPS too (`localhost` excepted).
See [Reverse proxy](reverse-proxy.md).

## Removed settings

`NOVELHOG_BATCH_SIZE` is removed. If it is still set, it is ignored and the worker logs `config_ignored` at
startup.

## Sites that push back

A site that throttles, blocks or stops answering is paused for a while (up to an hour, growing with each failure)
instead of failing chapters; its work waits and resumes on its own. `GET /api/v1/hosts` shows a paused host's
`reach_after`.
