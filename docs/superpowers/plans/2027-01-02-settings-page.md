# Settings Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let users see the configuration and edit eight settings from a web page, with precedence environment,
then database, then default, and without a restart.

**Architecture:** Pure rules (ranges, precedence, conflicts) live in `domain/app_settings.py`. Overrides are rows
in the existing `settings` table. A `SettingsSource` merges environment and database into an immutable `Settings`
snapshot; the worker reloads it at the start of each step and the API on each request that needs it. The web page
talks to two new routes, `GET` and `PATCH /api/v1/config`.

**Tech Stack:** unchanged. Python 3.14, FastAPI, SQLAlchemy Core, pytest; React 19, TanStack Query, Tailwind v4,
Vitest. No new dependency, no migration.

**Spec:** `docs/superpowers/specs/2027-01-02-settings-page-design.md` (**spec**). Read it first. It builds on
`2026-10-18-novelhog-design.md` (**v1**). If spec and plan disagree, the spec wins: report it, do not guess.

**How this plan is written (the user's planning rules):**

- **Styleguide:** `STYLEGUIDE.md` and `AGENTS.md`. Every task follows them; task 3 extends the layout list and
  task 8 the query keys.
- **BDD skeleton:** each task has one. Write one test per effect, in a class per scenario
  (`TestPatchConfig__WithNull`), named `test_<unit>__<behaviour>`. In Vitest, one `describe` per scenario.
- **No implementation code:** signatures, data shapes and commands only.

## Global Constraints

- Precedence: non-empty environment variable, then valid stored value, then default.
- The editable keys, ranges and defaults are exactly the table in spec section 4. Environment variables keep
  today's parsing, with no range checks.
- `allowed_hosts`, `public_url` and `allow_private_fetch` are shown and never editable. The ten hidden settings
  (spec section 4) never appear in a response.
- `repo` imports only the stdlib, `sqlalchemy`, `alembic`, `novelhog.ids`, `novelhog.domain`, and never logs.
  `domain` imports only the stdlib and `novelhog.ids`. No public `repo` method takes a `Connection`.
- Tests pass on SQLite and PostgreSQL (`./scripts/test_pg.sh` for tasks 2 to 5). Never mock `repo` in
  integration tests. Use `FakeClock`, never sleep.
- Semantic Tailwind tokens only; `dvh`, not `vh`; phone breakpoint 720px.
- Commit messages are `<type>: <summary>` plus the session's attribution trailer. Stage explicit paths.

## Review Focus

Inputs the spec implies but does not spell out. Each is pinned by a test in the named task.

1. The browser refetches the settings (window focus) while the user is typing: the typed text stays. (Task 8)
2. A numeric field is left blank or holds text: the field says so and no request is sent. (Tasks 7, 8)
3. The database is busy when the worker reloads: the step fails and backs off like any other, and the worker
   recovers on a later step. (Task 4)
4. `PATCH /config` receives `NaN`, `Infinity` or an enormous number: `422`, never `500`. (Tasks 1, 5)
5. The database holds a `config.` key this version does not know (after a downgrade): it is ignored, and the app
   starts. (Tasks 1, 4)

## Workspace

Work in a worktree on a new branch `feat/settings-page` from `main` (superpowers:using-git-worktrees). The main
checkout is on another branch and has uncommitted edits to `AGENTS.md` that must not be committed here. Move the
spec and this plan, both untracked in the main checkout, into the worktree and commit them first
(`docs: design and plan for the settings page`). Run `uv sync` and `npm --prefix web ci`
in the worktree before task 1.

## File Structure

| File | Responsibility |
|---|---|
| `src/novelhog/domain/app_settings.py` (new) | Shown and editable settings, ranges, validation, precedence |
| `src/novelhog/domain/refresh.py` | `RefreshBounds`; the interval rule gains its lower limit |
| `src/novelhog/config.py` | `Settings.env_keys` |
| `src/novelhog/repo/settings.py` | Read and write overrides |
| `src/novelhog/settings_source.py` (new) | The current effective `Settings` |
| `src/novelhog/repo/{__init__,context,novels}.py`, `repo/task_kinds/novel_refresh.py` | Read bounds when used |
| `src/novelhog/worker/{loop,runner,runtime}.py`, `image_fetcher.py`, `scraper_adapter/adapter.py`, `notifications/channels.py`, `cli.py` | Use the current snapshot |
| `src/novelhog/api/routes_config.py` (new), `api/{app,deps,schemas,routes_settings,routes_novels,routes_subscriptions}.py` | The two routes; effective values elsewhere |
| `compose.yaml`, `compose.dev.yaml` | Forward the missing variables |
| `web/src/lib/settingsForm.ts` (new) | Labels, groups, unit conversion, changed values |
| `web/src/routes/Settings.tsx`, `web/src/components/SettingField.tsx` (new) | The page |

---

### Task 1: Rules for settings and refresh intervals

**Files:** create `src/novelhog/domain/app_settings.py`, `tests/unit/domain/test_app_settings.py`; modify
`src/novelhog/domain/refresh.py`, `tests/unit/domain/test_refresh.py`, v1 section 6.2.

**Interfaces (produces):**

- `app_settings.Source`: `StrEnum` with `env`, `database`, `default`.
- `app_settings.SettingSpec`: frozen dataclass `key: str`, `editable: bool`, `minimum: float | None`,
  `maximum: float | None`.
- `app_settings.SHOWN: tuple[SettingSpec, ...]`: the 8 editable, then the 3 read-only, in spec order.
- `type Value = int | float | str | None`
- `validate(key: str, value: object) -> Value`: the normalised value. Never given `None` (that means reset).
- `Resolved`: frozen dataclass `values: Mapping[str, Value]` (editable keys only), `sources: Mapping[str, Source]`
  (all shown keys), `ignored: tuple[str, ...]`.
- `resolve(base: Mapping[str, object], env_keys: frozenset[str], stored: Mapping[str, object]) -> Resolved`.
  `base` holds, per shown key, the environment's value or the default.
- `check_bounds(base, env_keys, stored, changed: Collection[str]) -> None`, where `stored` is the state after the
  change. Raises `ValidationFailed`.
- `refresh.RefreshBounds`: `NamedTuple` `min_s: int`, `max_s: int`. `next_interval` keeps its signature.

```
app_settings
    validate
        With a value inside the range
            - returns it, for every editable key
            - accepts the lowest and highest allowed value of each numeric key
            - returns a float for a whole-number request_delay
            - accepts 0 for image_max_dimension
        With a value outside the range
            - raises ValidationFailed invalid_setting with details.key
            - rejects 1 and 99 for image_max_dimension
        With a wrong type
            - raises ValidationFailed invalid_setting with details.key
            - rejects a boolean, a numeric string, and a fraction where a whole number is expected
        With NaN, an infinity or 10**400
            - raises ValidationFailed invalid_setting
        With a vapid_subject
            - accepts mailto:me@example.com and https://example.com
            - rejects https://example.com:8443, https://example.com/contact, mailto:me@host, plain text,
              and 201 characters
            - accepts nothing that py_vapid._check_sub refuses (run both over the samples above)
        With an unknown key, and with allowed_hosts
            - raises ValidationFailed setting_not_editable with details.key
    resolve
        With a key in env_keys and in stored
            - returns the base value with source env
        With a key only in stored
            - returns the stored value with source database
        With a key in neither
            - returns the base value with source default
        With an invalid stored value
            - returns the base value with source default and lists the key in ignored
        With a stored key this version does not know
            - lists it in ignored and resolves the rest
        With a stored minimum above an environment maximum
            - returns the minimum equal to that maximum
        With a stored maximum below an environment minimum
            - returns the maximum equal to that minimum
        With two stored bounds in conflict
            - returns the minimum lowered to the maximum
        With two conflicting bounds, neither stored
            - returns both unchanged
    check_bounds
        With a changed bound that leaves the minimum above the maximum
            - raises ValidationFailed invalid_setting naming the changed key
            - names refresh_min_interval when both changed
        With a maximum reset to its 30 day default under a stored 60 day minimum
            - raises ValidationFailed invalid_setting naming refresh_max_interval
        With equal bounds
            - passes
        With bounds already in conflict and neither changed
            - passes
refresh
    next_interval
        With a doubled interval below the minimum
            - returns the minimum
```

- [ ] Write the tests above. Run `uv run pytest tests/unit/domain -q`; expect import errors and one failing
  `next_interval` test.
- [ ] Implement. Run it again; expect all to pass, including the existing interval sequence test.
- [ ] Update v1 section 6.2 with the lower limit.
- [ ] Run `uv run mypy --strict src tests tools` and `uv run lint-imports`; expect no errors.
- [ ] Commit `feat: rules for settings that can be stored in the database`.

### Task 2: Environment keys and stored overrides

**Files:** modify `src/novelhog/config.py`, `src/novelhog/repo/settings.py`, `tests/unit/test_config.py`,
`tests/integration/repo/test_settings.py`.

**Interfaces (produces):**

- `config.Settings.env_keys: frozenset[str] = frozenset()`: lower-case field names whose variable is non-empty.
- `repo.settings.Settings.overrides() -> dict[str, object]`: by key, without the `config.` prefix, unvalidated.
- `repo.settings.Settings.update_overrides(changes: Mapping[str, object | None]) -> None`: `None` deletes.

Rows are named `config.<key>` and hold `{"value": ...}`. `overrides` is one SELECT. A row whose JSON lacks
`value` comes back as `None`, which resolves as invalid.

```
config
    load
        With some variables set
            - env_keys holds exactly the non-empty ones
            - a removed variable (BATCH_SIZE) is not in env_keys
        With no variables
            - env_keys is empty
repo.settings
    overrides
        With stored settings and a vapid row
            - returns only the config values, without the prefix
        With a malformed row
            - returns None for that key
        With nothing stored
            - returns an empty dict
    update_overrides
        With new, existing and reset keys
            - stores the new value
            - replaces the existing value and its updated_at
            - deletes the reset row
            - leaves the vapid row unchanged
        With a reset of a key that is not stored
            - changes nothing
        When one value cannot be written (not JSON serialisable)
            - raises and stores none of the changes
```

- [ ] Write the tests. Run both files; expect failures on the missing field and methods.
- [ ] Implement, using the existing `db.write` and `dialect_insert` helpers.
- [ ] Run both files, then `./scripts/test_pg.sh`; expect all to pass.
- [ ] Commit `feat: store setting overrides in the database`.

### Task 3: The settings source and live refresh bounds

**Files:** create `src/novelhog/settings_source.py`, `tests/integration/test_settings_source.py`; modify
`src/novelhog/repo/__init__.py`, `repo/context.py`, `repo/novels.py`, `repo/task_kinds/novel_refresh.py`,
`tests/integration/repo/test_novels.py`, `tests/integration/worker/test_task_kinds.py`, `STYLEGUIDE.md` and
`AGENTS.md` (layout lists).

**Interfaces:**

- Consumes: task 1 `resolve`, `Resolved`, `RefreshBounds`; task 2 `env_keys`, `overrides`.
- Produces:
  - `SettingsSource(environment: Settings, store: repo.settings.Settings | None = None)`
  - `.environment -> Settings`, `.current() -> Settings`, `.resolved() -> Resolved` (of the current snapshot),
    `.reload() -> Settings`, `.refresh_bounds() -> RefreshBounds`
  - `RepoContext.refresh_bounds: Callable[[], RefreshBounds]`, replacing the two interval fields
  - `Repo.use_refresh_bounds(bounds: Callable[[], RefreshBounds]) -> None`. `Repo`'s two integer arguments stay
    and supply the bounds until this is called, so a `Repo` can exist before its source.

Without a store, `reload` returns the environment settings. `reload` reads and publishes the snapshot under one
lock, so in the threaded API an older read cannot replace a newer one. `Novels` and `NovelRefreshHandler` call
`context.refresh_bounds()` when they need a bound and keep no copy.

```
SettingsSource
    current
        Before the first reload
            - returns the environment settings without a query
    reload
        After a stored value changed
            - returns the new value, and current returns it too
            - leaves every setting that is not editable as the environment gave it
        After the stored value was reset
            - returns the default again
        With a value set by the environment
            - keeps the environment value
        When the database read fails
            - raises, and current still returns the previous snapshot
        Without a store
            - returns the environment settings
    refresh_bounds
        After a reload
            - returns the current minimum and maximum
Repo
    use_refresh_bounds
        When the bounds change after construction
            - novels.create stores the new minimum as refresh_interval
            - a refresh whose run raised backs off within the new bounds
        Never called
            - the integer arguments apply
```

- [ ] Write the tests; run them and expect failures.
- [ ] Implement. Run `uv run pytest tests/integration tests/unit -q`; expect all to pass.
- [ ] Run `uv run lint-imports`; expect every contract kept.
- [ ] Commit `feat: read refresh bounds from the current settings`.

### Task 4: The worker applies edits without a restart

**Files:** modify `src/novelhog/worker/loop.py`, `worker/runner.py`, `worker/runtime.py`, `image_fetcher.py`,
`images.py`, `scraper_adapter/adapter.py`, `notifications/channels.py`, `cli.py`; tests in
`tests/integration/worker/{test_loop,test_runner,test_runtime}.py`, `tests/unit/{test_image_fetcher,test_images}.py`,
`tests/integration/scraper/test_adapter.py`, `tests/integration/notifications/test_registry.py`,
`tests/unit/exporter/`; v1 section 8.2 where it describes Pillow's limit.

**Interfaces:**

- Consumes: `SettingsSource`, `Repo.use_refresh_bounds`.
- Produces:
  - `Worker(..., settings, *, source: SettingsSource | None = None, ...)`: without one it builds
    `SettingsSource(settings, repo.settings)`, so existing tests and `fake_backend` get live settings unchanged.
    It calls `repo.use_refresh_bounds(source.refresh_bounds)`.
  - `Runner.use_settings(settings: Settings) -> None`: replaces the settings in its `TaskContext`.
  - `image_fetcher.ImageLimits`: `NamedTuple` `max_bytes`, `max_pixels`, `max_dimension`.
    `ImageFetcher(session, *, limits: Callable[[], ImageLimits], ...)` replaces the three integer arguments and
    reads the limits once per `fetch`.
  - `ScraperAdapter(..., *, current: Callable[[], Settings] | None = None)`: used for `max_toc_pages`; without
    it, the constructor's settings.
  - `RegistryHolder(source: SettingsSource, repo, session)`: remembers the contact its registry was built with.
  - `images.PILLOW_PIXEL_LIMIT = 200_000_000`.

`Worker.run` reloads after `require_current`; `Worker.step` reloads first, then passes the snapshot to the runner.
Nothing else in the worker process reloads, which is what keeps one snapshot per task. `cli._worker` creates one
source and hands it, or its `current`, to every component. `configure_runtime` sets Pillow's limit to the larger of
`PILLOW_PIXEL_LIMIT` and the environment's `max_image_pixels`.

```
Worker
    step
        After request_delay was stored
            - the next task waits the new delay
        After refresh bounds were stored
            - a failed refresh and a successful one both use the new bounds
        When a setting is stored while a task runs
            - that task keeps its values and the next one uses the new ones
        With an invalid or unknown stored key
            - logs setting_ignored with the key once over several steps
            - still runs tasks
        When the reload fails because the database is busy
            - run logs worker_step_failed, backs off, and a later step uses the stored value
    run
        With a value stored before startup
            - the first task uses it
ImageFetcher
    fetch
        After the limits changed
            - refuses an image over the new byte limit
            - refuses an image over the new pixel limit
            - shrinks to the new dimension
ScraperAdapter
    sync_toc
        After max_toc_pages was lowered
            - stops at the new page budget
RegistryHolder
    get
        After a contact was stored, with a public URL and keys
            - returns the webpush channel
        After the contact changed
            - returns a channel that signs with the new contact
        After the contact was removed
            - returns no webpush channel
        With nothing changed
            - returns the same channel object
configure_runtime
    With max_image_pixels below 200000000
        - sets Pillow's limit to 200000000
    With an environment value above it
        - sets Pillow's limit to that value
EpubExporter
    build
        With a stored image larger than twice a lowered max_image_pixels
            - keeps the image in the book
```

- [ ] Write the tests and adapt the existing constructor calls; run them and expect the new ones to fail.
- [ ] Implement. Run `uv run pytest tests/unit tests/integration -q`, then `./scripts/test_pg.sh`; expect all to pass.
- [ ] Commit `feat: apply changed settings in the worker without a restart`.

### Task 5: The configuration API

**Files:** create `src/novelhog/api/routes_config.py`, `tests/api/test_config.py`; modify `api/app.py`,
`api/deps.py`, `api/schemas.py`, `api/routes_novels.py`, `api/routes_settings.py`, `api/routes_subscriptions.py`,
`tests/api/{conftest,test_settings,test_startup,test_novels}.py`, `web/src/api/schema.d.ts` (generated), v1 section
5.1 and 5.6.

**Interfaces:**

- Consumes: `SHOWN`, `validate`, `check_bounds`, `SettingsSource`, `update_overrides`, `vapid.ensure_keys`.
- Produces, in `schemas.py`:
  - `ConfigItem`: `key: str`, `variable: str`, `value` and `default: int | float | bool | str | list[str] | None`,
    `source: Source`, `editable: bool`, `min: float | None`, `max: float | None`
  - `ConfigOut`: `items: list[ConfigItem]`; `ConfigPatch`: `values: dict[str, Any]`, at least one entry
  - `GET /api/v1/config` (`get_config`), `PATCH /api/v1/config` (`update_config`), both returning `ConfigOut`
- `app.state.source: SettingsSource`. `deps.get_settings` reloads it and returns the snapshot, so every route
  using it sees stored values. `create_novel` depends on it too, so the bounds are current before the insert.

`create_app` builds the source from `settings` and the repo, and calls `use_refresh_bounds`. At startup it checks
the schema, reloads, then creates push keys if push is enabled. The host checks keep using the environment
settings. `PATCH` checks the whole request in this order and stops at the first problem: not editable (`422`),
locked (`409`), invalid value (`422`), bounds (`422`). Only then does it write, reload, and create push keys if
push is now enabled. `default` comes from `config.load({})`.

```
GET /config
    With one setting from each source
        - returns the 11 shown settings in spec order
        - reports each value, default and source
        - reports min and max for numeric settings and null for the others
        - names the full variable
        - contains none of the ten hidden settings
PATCH /config
    With valid values
        - stores them and returns them with source database
        - the next GET /config returns them
    With null
        - removes the stored value and returns the default with source default
    With one valid and one invalid value
        - returns 422 invalid_setting with details.key, and stores nothing
    With a raw NaN or 1e400 in the body
        - returns 422
    With a key set by the environment
        - returns 409 setting_locked with details.key and details.variable, and stores nothing
        - does so for null too
    With allowed_hosts, and with an unknown key
        - returns 422 setting_not_editable with details.key
    With a minimum above the effective maximum
        - returns 422 invalid_setting
    With a maximum reset that leaves the stored minimum above the default
        - returns 422 invalid_setting and keeps the stored value
    With bounds already in conflict and a change to another key
        - saves the change
    With no values
        - returns 422 validation_error
    With a contact that enables push
        - creates the push keys
        - GET /settings then reports webpush enabled with a public key
    From another origin
        - returns 403 cross_origin and stores nothing
GET /settings
    With stored refresh bounds
        - returns them
POST /novels
    After the stored minimum interval changed
        - creates the novel with the new refresh_interval
Startup
    With a stored contact and a public URL
        - creates the push keys
    With check_schema False and no repo
        - builds the app and the OpenAPI document without a database
```

- [ ] Write the tests; run `uv run pytest tests/api -q` and expect the new ones to fail.
- [ ] Implement. Run it again; expect all to pass.
- [ ] Run `npm --prefix web run gen:api`, then `npm --prefix web run check`; expect both to succeed.
- [ ] Update v1 sections 5.1 and 5.6.
- [ ] Run `./scripts/check.sh` and `./scripts/test_pg.sh`; expect "All gates passed." and no failures.
- [ ] Commit `feat: read and change settings through the API`.

### Task 6: Compose forwarding and configuration docs

**Files:** modify `compose.yaml`, `compose.dev.yaml`, `tests/container/test_compose_files.py`,
`docs/configuration.md`, `docs/install.md`, `docs/home-assistant.md`, v1 section 9.

Add to the shared environment block of both files, in the existing `${NAME:-}` form: `REFRESH_MIN_INTERVAL`,
`REFRESH_MAX_INTERVAL`, `REQUEST_DELAY`, `MAX_TOC_PAGES`, `MAX_IMAGE_BYTES`, `MAX_IMAGE_PIXELS`,
`IMAGE_MAX_DIMENSION`, `ALLOW_PRIVATE_FETCH`, `CLAIM_TTL`, `IDLE_SLEEP` (each prefixed `NOVELHOG_`).

The test helper must run Compose with an empty env file and without inherited `NOVELHOG_` variables. Otherwise a
developer's own `.env` changes the results.

```
compose.yaml, compose.dev.yaml
    novelhog-web and novelhog-worker
        With every forwarded variable set
            - both services receive each value
        With none set
            - both services receive empty values for the ten added variables
```

Docs must cover: the page and its precedence; every setting of spec section 4 with its range, default and where it
can be changed; that the page has no login, so the access settings stay in the environment; that variables set only
on the worker in an override file must move to `.env`; that add-on options show as locked.

- [ ] Write the tests; run `uv run pytest tests/container/test_compose_files.py -q` and expect failures.
- [ ] Change both Compose files. Run it again; expect all to pass.
- [ ] Update the docs. Run `uv run --group docs mkdocs build --strict`; expect no warnings.
- [ ] Commit `feat: forward every user setting through Compose`.

### Task 7: Form logic for the page

**Files:** create `web/src/lib/settingsForm.ts`, `web/src/lib/settingsForm.test.ts`; modify
`web/src/api/client.ts`, `web/src/test/fixtures.ts`.

**Interfaces (produces):**

- `client.ts`: types `Config`, `ConfigItem`, `ConfigValues = Record<string, number | string | null>`;
  `api.getConfig()`, `api.updateConfig(values: ConfigValues)`.
- `fixtures.ts`: `makeConfig(overrides?: Record<string, Partial<ConfigItem>>): Config`.
- `settingsForm.ts`:
  - `GROUPS`: titles `Refreshing`, `Downloading`, `Images`, `Notifications`, `Access`, each with its fields: key,
    label, unit label and factor to the base unit.
  - `toText(key: string, value: ConfigItem['value']): string`
  - `type Edit = { text: string } | { reset: true }`, `type Edits = Record<string, Edit>`
  - `readEdits(config: Config, edits: Edits): { values: ConfigValues; problems: Record<string, string> }`

Units: minimum interval in hours (3600), maximum in days (86400), image bytes in MB (1048576), pixels in
megapixels (1000000); the rest as they are. `toText` shows at most four decimals, without trailing zeros.
`readEdits` leaves out an edit whose text equals the loaded text or whose converted value equals the loaded value.
Whole-number settings are rounded to the base unit. An empty contact means reset. Range problems are left to the
server, which owns the ranges.

```
settingsForm
    toText
        - shows 21600 seconds as 6 hours and 2592000 as 30 days
        - shows 2097152 bytes as 2 and 40000000 pixels as 40
        - shows 1000 seconds as 0.2778 hours
        - shows an unset contact as an empty text
    readEdits
        With a changed number
            - returns it in base units
        With an untouched value that is not whole in its unit
            - returns nothing for it
        With text typed back to the loaded text
            - returns nothing for it
        With a setting marked for reset
            - returns null
        With an emptied contact
            - returns null when one is stored, and nothing when none is
        With a blank or non-numeric number field
            - returns the problem "Enter a number" and no value
```

- [ ] Write the tests; run `npm --prefix web exec vitest run src/lib/settingsForm.test.ts` and expect failure.
- [ ] Implement. Run it again; expect all to pass. Run `npm --prefix web run typecheck`; expect no errors.
- [ ] Commit `feat: form logic for the settings page`.

### Task 8: The settings page

**Files:** create `web/src/routes/Settings.tsx`, `web/src/routes/Settings.test.tsx`,
`web/src/components/SettingField.tsx`; modify `web/src/App.tsx`, `web/src/components/Header.tsx`,
`Header.test.tsx`, `icons.tsx`, v1 section 10, `STYLEGUIDE.md` and `AGENTS.md` (query keys), `docs/configuration.md`.

**Interfaces:**

- Consumes: everything from task 7, `useLiveReady`, `useDocumentTitle`, `useToast`, `errorMessage`,
  `ConnectionStatus`.
- Produces: route `/settings`; `SettingsIcon`; query key `['config']`.

The page state is only the user's `Edits`; fields without an edit follow the query. That is what keeps typed text
through a refetch. Layout, labels and wording follow the sketch in spec section 7. The Save bar is sticky at the
bottom. Each input has a real label, and its error is linked with `aria-describedby`.

```
Settings page
    Loading
        - waits for the live stream before it requests the settings
        - shows each group and field with its value in friendly units
        - shows "Default", "Saved here" or "Set by <variable>" for each setting
        - shows an environment setting as read-only
        - shows the access settings without inputs, with "not set" and "blocked" for empty values
        - offers "Use default" only for saved settings
        - sets the title to "Settings · novelhog"
        On a failed load
            - shows the error and a "Try again" button that loads again
    Editing
        With nothing changed
            - Save and Discard are disabled
        With a change
            - enables both
            - Discard restores the loaded value
        When the settings are fetched again while a field is edited
            - keeps the typed text and updates the other fields
        With a blank number field, on Save
            - shows "Enter a number" beside it and sends nothing
        With no public URL
            - notes that push also needs the public URL
    Saving
        On success
            - sends only the changed keys, in base units
            - sends null for "Use default"
            - shows the returned values and disables Save
            - shows "Saved. The worker uses the new settings from its next task."
            - invalidates the settings query
        While the request runs
            - disables Save
        On 422 or 409 with details.key
            - shows the message beside that field and keeps every edit
        On any other failure
            - shows a toast and keeps every edit
Header
    - has a "Settings" link to /settings
    - orders the controls: add novel, settings, theme switcher, bell
```

- [ ] Write the tests; run the two test files and expect failures.
- [ ] Implement. Run `npm --prefix web run check`; expect all to pass.
- [ ] Update v1 section 10, the query key lists and the page's description in `docs/configuration.md`.
- [ ] Run `./scripts/check.sh`; expect "All gates passed."
- [ ] Commit `feat: settings page`.
- [ ] Check it live. Rebuild the running dev stack from the worktree, reusing its project name and local settings
  (there is no migration, so returning to the other branch is safe):

  ```bash
  docker compose -p novel-shelf --env-file <main checkout>/.env -f compose.dev.yaml up -d --build
  ```

  In a browser at `http://localhost:8080/settings`, at desktop and phone width, light and dark:
  - allowed hosts shows the name set in `.env`, without an input
  - save a request delay, reload, see "Saved here", then "Use default" and save
  - a minimum above the maximum shows its error beside the field
  - the worker log has no `worker_step_failed` or `setting_ignored`

  Leave every setting as it was found.
- [ ] Run `npm --prefix web run e2e`; expect all four projects to pass.
