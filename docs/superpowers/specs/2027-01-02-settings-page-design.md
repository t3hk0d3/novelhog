# Settings page and database settings: design

Date: 2027-01-02. Status: approved 2027-01-02. Size: a project, built in two steps (section 9).

Builds on `2026-10-18-novelhog-design.md` (**v1**) and `2026-10-24-tasks-design.md` (**tasks**), which stay
binding for everything not changed here.

## 1. Why

- `compose.yaml` is distributed and replaced on upgrade, so a user's settings must not live in it.
- The user wants to edit settings from the web page.

Today every setting is an environment variable read once at startup. Of the 21, the Compose files pass on 5 from
the user's environment and fix a sixth (`NOVELHOG_FLARESOLVERR_URL`), so most settings cannot be changed without
editing or overriding the distributed file.

## 2. Goals, non-goals, anti-goals

Goals:

- A Settings page that shows the configuration and edits the settings that are safe to edit there.
- Precedence, decided by the user: **environment variable, then database, then default**.
- Edits apply without a restart.
- Installs configured only by environment variables, and the Home Assistant add-on, behave as before.

Non-goals: a configuration file, per-site settings, a login, change history, pushing edits live to other open
tabs, editing infrastructure settings (section 4).

It fails if it is unclear which value is in force, or if the page lets someone on the network weaken the app's
protections.

## 3. Approaches

- **Database (chosen by the user).** Web and worker already share it and it already has a `settings` table, so
  there is no setup. A value can exist in two places, which the page answers by showing each value's source.
- **YAML file written by the page.** One readable file, but the container user (uid 10001) cannot write to a
  folder the user created, hand-written comments need a special library, and both services must watch the file.
- **Environment only, forwarded through Compose.** The smallest change, but not editable from the page.

## 4. Which settings

Keys are the variable name without `NOVELHOG_`, in lower case.

**Editable (9).** The database accepts only these ranges. Environment variables keep today's parsing, without
ranges, so no existing install stops starting.

| Key | Type | Accepted | Default |
|---|---|---|---|
| `refresh_min_interval` | whole seconds | 900 to 31536000, not above the maximum | 21600 |
| `refresh_max_interval` | whole seconds | 900 to 31536000, not below the minimum | 2592000 |
| `request_delay` | seconds | 0 to 3600 | 1 |
| `max_toc_pages` | whole number | 1 to 100000 | 1000 |
| `max_image_bytes` | whole bytes | 1024 to 52428800 | 2097152 |
| `max_image_pixels` | whole number | 10000 to 200000000 | 40000000 |
| `image_max_dimension` | whole pixels | 0 (off), or 100 to 20000 | 1600 |
| `vapid_subject` | text | `mailto:name@domain.tld`, or `https://host.tld` with no port or path; at most 200 characters, printable ASCII | unset |
| `public_url` | text | `https://host`, with an optional port and trailing slash; at most 200 characters | unset |

A saved `public_url` is used for notifications only: links, icons and whether push is enabled. The host check (v1
section 5.9) keeps trusting only the environment's, read at startup. Otherwise anyone who can open the page could
let another host name through, and a typo could lock everyone out. (Changed on 2027-01-02; it was read-only.)

The `vapid_subject` rule is no looser than the check in `py_vapid`, which refuses to sign anything else: a looser
rule would save a contact with which every push fails.

**Shown, not editable (2):** `allowed_hosts`, `allow_private_fetch`. There is no login, and these
decide which host names reach the API and whether the worker may contact private addresses.

**Not shown (10):** `database_url` (can hold a password), `http_port`, `flaresolverr_url`, `worker_id`,
`data_dir`, `scraper_dir`, `static_backend`, `static_base_url` (fixed by the deployment), `claim_ttl` and
`idle_sleep` (worker internals).

## 5. Resolving a value

- A non-empty environment variable wins. An empty one counts as unset, as today; Compose forwards empty values.
- Otherwise the stored value, if it is valid. An invalid stored value (possible only by editing the database) is
  skipped, and the worker logs `setting_ignored` with the key when it first sees it.
- Otherwise the default.
- A save can never create conflicting refresh bounds (section 6), but a later environment change can. Then a
  stored bound that conflicts with the other bound is treated as equal to it; if both are stored, the minimum is
  lowered to the maximum. Conflicts that involve no stored value behave as today.

The web and worker services must get the same environment. The Compose files' shared block and the add-on ensure
it, but an override file that sets a variable only on the worker breaks it: the page, which reports what the web
service sees, would offer an edit the worker ignores. The configuration docs say to move such variables to `.env`.

### Storage

The existing `settings` table, one row per key, named `config.<key>`, with the value stored as
`{"value": ...}`. No migration. Resetting a setting deletes its row. All rows of one save are written in one
transaction, and the last save wins per key. The `vapid` row (the push key pair) is untouched.

### Structure

- `domain/app_settings.py` (new, pure): the editable keys, their types and ranges, validation (raises
  `ValidationFailed`), and the merge rule above.
- `config.py`: `load` is unchanged for callers; `Settings` also records which keys the environment set.
- `repo/settings.py`: reads all stored overrides in one SELECT; applies a set of changes in one transaction.
- `settings_source.py` (new, imported by `cli`, `api` and the worker): holds the environment's `Settings`, and
  on `reload()` reads the overrides and returns an effective, immutable `Settings`. `current()` returns the last
  one without touching the database. Before the first reload, `current()` is environment plus defaults.
- `RepoContext`: the two refresh interval fields become one callable that returns the current bounds, because
  `Novels` and `NovelRefreshHandler` copy them at construction today. `Repo` keeps its two integer arguments as
  a convenience for tests; production passes the callable.

### When edits apply

- **Worker:** reloads once at startup, after the schema check, and then at the start of each loop step. A task
  uses one snapshot from start to finish. So an edit applies from the next task, or within `idle_sleep` (30 s)
  when idle. A database failure during a reload is handled like any failed step.
- The adapter, the image fetcher and the push channel holder read limits from the current snapshot instead of
  values copied at construction. The channel holder rebuilds or drops the `webpush` channel when the contact
  changes.
- **Pillow's process-wide pixel limit** no longer follows `max_image_pixels`. It is set once at startup to
  200000000, or to the environment's value if that is higher. Downloads are still checked against
  `max_image_pixels` before they are decoded. Otherwise lowering the setting would silently drop images that are
  already stored from new exports, because the exporter opens them under the same limit.
- **API:** reloads on each request that uses an editable setting: `GET /settings`, `GET` and `PATCH /config`,
  `POST /novels` and `POST /webpush/subscriptions`.
- **Push keys:** created at API startup today if push is enabled. They are also created when a save enables push.
  Startup uses the effective settings, so a stored contact counts.
- **Existing novels** take new refresh bounds at their next refresh. Already scheduled refreshes are not moved.
  The interval rule (v1 section 6.2) gains a lower limit: the doubled interval is kept between the minimum and the
  maximum. Today a raised minimum would reach a quiet novel only by repeated doubling. This also applies when the
  minimum is raised by the environment variable.

## 6. API

`GET /api/v1/config` (operation id `get_config`) returns `{"items": [...]}`, the 11 shown settings in the order
of section 4, each with:

- `key`, `variable` (the full variable name)
- `value`, `default` (`null` when unset)
- `source`: `env`, `database` or `default`
- `editable`: whether the page may ever change it; an editable key with source `env` is locked
- `min`, `max`: numbers, or `null` where they do not apply

`PATCH /api/v1/config` (operation id `update_config`) takes `{"values": {"<key>": <value or null>}}` with at
least one key. `null` removes the stored value. It changes everything or nothing, and returns the same body as
`GET`.

| Problem | Response |
|---|---|
| A key that is unknown or not editable | `422 setting_not_editable`, `details.key` |
| A wrong type, or a value out of range | `422 invalid_setting`, `details.key` |
| A change to a refresh bound that leaves the minimum above the maximum | `422 invalid_setting`, `details.key` is the changed key (the minimum if both changed) |
| The key is set by the environment | `409 setting_locked`, `details.key` and `details.variable` |

The refresh bounds are compared as they would be after the change, before the conflict rule of section 5 is
applied. That includes resets: resetting a 90 day maximum to its 30 day default is refused while the stored
minimum is 60 days. A save that touches neither bound is never refused for them.

Numbers are JSON numbers: a boolean or a numeric string is the wrong type. A whole number is accepted for
`request_delay`.

`GET /api/v1/settings` keeps its shape and returns effective values. The existing host and origin checks (v1
section 5.9) already cover `PATCH`.

## 7. Settings page

Route `/settings`, title "Settings", opened by a gear icon button in the header, left of the theme switch, on
all screen sizes. When the tasks page's phone menu lands, the link can move there on phones.

```
Settings

Refreshing
  Check for new chapters at most every   [ 6    ] hours    Default
  Check for new chapters at least every  [ 30   ] days     Saved here   Use default
Downloading
  Pause between requests                 [ 2    ] seconds  Saved here   Use default
  Table of contents pages per sync       [ 1000 ]          Set by NOVELHOG_MAX_TOC_PAGES (locked)
Images
  Largest download [ 2 ] MB   Largest image [ 40 ] megapixels   Shrink to [ 1600 ] px (0 = off)
Notifications
  Push contact     [ mailto:you@example.com ]
  Public URL       [ https://novels.example.com ]
Access (set with environment variables)
  Allowed hosts    n.example.com
  Private network  blocked

                                                  [ Discard ]  [ Save ]
```

- One Save for the page, sending only changed keys. Save and Discard are disabled while nothing has changed.
- "Use default" marks the setting for reset; it applies on Save.
- A setting from the environment is read-only and names its variable.
- Friendly units are for display only; the API uses the base unit (1 MB = 1048576 bytes, 1 megapixel =
  1000000). A value that is not whole in its unit is shown with decimals, and an untouched field is never sent.
- An error from the server appears next to its field and keeps what was typed. A network failure shows the usual
  toast. Success shows a toast: "Saved. The worker uses the new settings from its next task."
- The push contact has a note that push also needs the public URL, when that is unset.
- The public URL has a note, unless the environment sets it, that opening novelhog under that name also needs
  `NOVELHOG_ALLOWED_HOSTS`.
- Query key `['config']`, gated on `useLiveReady`. A save stores the response there and invalidates
  `['settings']`, so the notifications bell follows a changed contact.
- On phones, labels sit above fields and the Save bar stays at the bottom.

## 8. Compose, docs

- `compose.yaml` and `compose.dev.yaml` forward the missing shown settings and worker internals, using the
  existing `${NAME:-}` pattern in the shared block: the seven editable keys not forwarded yet,
  `allow_private_fetch`, `claim_ttl` and `idle_sleep`. This is what makes "the environment wins" true for
  Compose users, through `.env` or an exported variable.
- The add-on is unchanged: its options become environment variables, so they appear as locked.
- `docs/configuration.md`: the page, the precedence, and every setting in section 4. Also v1 sections 5.6, 9 and
  10, and the query key lists in `STYLEGUIDE.md` and `AGENTS.md`.

## 9. Steps

1. **Backend and Compose:** storage, resolving, live apply, API and its generated types (`schema.d.ts`, which the
   quality gate compares with the API), Compose forwarding, configuration docs.
2. **Page:** route, header button, form, UI docs.

Each step leaves `./scripts/check.sh` passing. Conventions follow `STYLEGUIDE.md` and `AGENTS.md`. Work happens
on its own branch from `main`.

## 10. Behaviour

```
domain.app_settings
    validate
        With a value inside the range
            - returns it
            - accepts the lowest and highest allowed value
            - accepts a whole number for request_delay
            - accepts 0 for image_max_dimension
        With a value outside the range
            - raises ValidationFailed invalid_setting with the key
            - rejects 1 to 99 for image_max_dimension
        With a wrong type
            - raises ValidationFailed invalid_setting with the key
            - rejects a boolean where a number is expected
        With a vapid_subject
            - accepts mailto:me@example.com and https://example.com
            - rejects an https URL with a port or a path, a mailto: domain without a dot, and any other text
            - accepts nothing that py_vapid refuses
        With an unknown or non-editable key
            - raises ValidationFailed setting_not_editable with the key
    resolve
        With a value in the environment and the database
            - returns the environment value with source env
        With a value only in the database
            - returns it with source database
        With neither
            - returns the default with source default
        With an invalid stored value
            - returns the default and reports the key as ignored
        With a stored bound that conflicts with an environment bound
            - returns the stored bound as equal to the environment bound
        With two stored bounds that conflict
            - returns the minimum lowered to the maximum
        With conflicting bounds that are both from the environment
            - returns both unchanged
domain.refresh
    next_interval
        With a doubled interval below the minimum
            - returns the minimum
config
    load
        With some variables set
            - records exactly the keys with non-empty values as set by the environment
repo.settings
    overrides
        With stored settings and a vapid row
            - returns only the config values, by key
    update_overrides
        With values and resets
            - stores the new values
            - replaces existing values
            - deletes the reset rows
            - leaves the vapid row unchanged
        On a failure part-way
            - stores nothing
SettingsSource
    current
        Before the first reload
            - returns environment values and defaults without reading the database
    reload
        After a stored value changed
            - returns the new value, and current returns it too
api
    GET /config
        With a mix of sources
            - returns the 11 shown settings in order with value, default and source
            - never returns database_url or any other hidden setting
    PATCH /config
        With valid values
            - stores them and returns the updated settings
        With null
            - removes the stored value and returns the default
        With one valid and one invalid value
            - returns 422 invalid_setting and stores nothing
        With a key set by the environment
            - returns 409 setting_locked naming the variable, and stores nothing
        With a non-editable key
            - returns 422 setting_not_editable
        With a minimum above the effective maximum
            - returns 422 invalid_setting
        With a reset that leaves the minimum above the default maximum
            - returns 422 invalid_setting and keeps the stored value
        With bounds already in conflict and a change to another key
            - saves the change
        With no keys
            - returns 422 validation_error
        With a contact that enables push
            - creates the push keys
            - GET /settings reports webpush enabled
        From another origin
            - returns 403 cross_origin
    GET /settings
        With stored refresh bounds
            - returns the stored values
    POST /novels
        After the stored minimum interval changed
            - creates the novel with the new interval
Worker
    step
        After a stored setting changed
            - the next task uses the new request delay, page limit and image limits
            - a failed refresh uses the new bounds
        When a setting changes while a task runs
            - that task keeps the values it started with
        With an invalid stored value
            - logs setting_ignored once
        After the push contact was added, changed or removed
            - the webpush channel is added, uses the new contact, or is dropped
EpubExporter
    build
        With a stored image larger than a lowered max_image_pixels
            - keeps the image in the book
compose.yaml, compose.dev.yaml
    novelhog-web and novelhog-worker
        Parsed with the variables set
            - pass all 11 shown settings, claim_ttl and idle_sleep to the container
        Parsed without them
            - pass empty values
Settings page
    Loading
        - shows each setting with its source
        - converts base units to friendly units
        - shows environment settings as read-only with the variable name
        - shows the access settings without inputs
        On a failed load
            - shows an error with a retry
    Editing
        - enables Save and Discard after a change
        - Discard restores the loaded values
    Saving
        On success
            - sends only the changed keys, in base units
            - sends null for a setting marked "Use default"
            - shows the returned values and a toast
            - refreshes the settings query
        On 422 or 409
            - shows the message beside the field and keeps the input
        On a network failure
            - shows an error toast and keeps the input
Header
    Settings button
        - links to /settings
```

## 11. Left to the builder

Helper and component names, exact wording, how the callable and the source are wired up, and the order of tasks
inside each step.
