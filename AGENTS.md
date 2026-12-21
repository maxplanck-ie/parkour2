# Instructions

## Principles

- **KISS**: simplest solution meet requirements.
- Small, focused changes; skip speculative refactors.
- No new dependencies unless explicit ask.
- Requirements/patterns unclear? Ask up to 3 clarifying questions, don't guess.
- New write/edit UI (inline editing, save/confirm flows hitting an API): confirm
  the write path is actually in scope before building it. Read-only display first;
  add editing only once product intent is explicit — building then discarding an
  editor is wasted work.

## Architecture

- **Backend**: Django + Django REST Framework (DRF).
- **Frontend**: Vue 3 with Vite.
- Reuse existing utilities/components before new ones.
- Business logic out of views (backend) and UI components (frontend).

## Frontend UI — non-negotiable rules

Prevent recurring regressions. No deviate without explicit ask.

### Tables MUST use Tabulator

- Tabulator library (`tabulator-tables`) only approved table impl.
  Never hand-roll `<table>`/`<tr>`/`<td>` markup, never new grid
  library (ag-grid, DataTables, PrimeVue tables, etc.) for new tables.
- Render tables through existing wrapper components — don't instantiate Tabulator
  directly, don't duplicate their logic:
  - `frontend/src/components/TabulatorTableLite.vue` — optimized for large record sets.
  - `frontend/src/components/TabulatorTableFull.vue` — full-featured tables.
- Configure table via wrapper's `columnDefs`, `rowData`, `tableOptions` props.
  Column definitions belong in relevant `frontend/src/constants/*Consts.js` file,
  follow existing patterns there. No inline ad-hoc column configs in views.
- Reference: `views/librariesAndSamplesView.vue`,
  `views/poolingView.vue`, `views/requestEditorView.vue`, `views/runStatisticsView.vue`.

### Preserve existing styling (DRY)

- No new styling systems, ad-hoc inline `style="..."`, hard-coded
  colors/fonts/spacing. Reuse what exists.
- Styling sources, preference order:
  1. Shared CSS variables/rules in `frontend/src/assets/css/css_base.css` and
     `css_main.css` (e.g. `var(--app-font-family)`). Add variable there rather than
     repeat literal value.
  2. Existing component-scoped styles — extend patterns already in component.
- No Bootstrap CSS: the `bootstrap` package is not a dependency (it was never
  imported, so classes like `btn`/`row` in templates get no styling from it).
  Don't add it back or rely on its classes.
- Tabulator tables use Bootstrap 5 theme
  (`tabulator-tables/dist/css/tabulator_bootstrap5.min.css`) plus shared overrides
  already in wrapper components. Match those; never restyle table inline.
- Before new CSS, search existing class/variable that already does
  job, reuse it. New text/elements inherit surrounding look and feel.

### Icons: FontAwesome + Scarlab Duotone Line only

- Two approved icon sources, no others (no new icon packs/libraries):
  1. **FontAwesome** (`@fortawesome/*`, registered via `library.add` in `main.js`)
     for small inline/action icons — via `<font-awesome-icon icon="fa-solid fa-..." />`.
  2. **SVG files** in `frontend/src/assets/icons/`, sourced from the
     [Scarlab Duotone Line](https://www.svgrepo.com/collection/scarlab-duotone-line-vectors/)
     collection on SVGRepo, for header/action/export-style icons — imported as
     ES modules (e.g. `import iconFoo from "../assets/icons/foo.svg"`), not inlined.
- Before adding a new icon, check `frontend/src/assets/icons/` and the registered
  FontAwesome set in `main.js` for one that already fits.
- When adding a new SVG (e.g. a header icon for a new view), pick one from the
  Scarlab Duotone Line collection and adjust its colors/sizing/styles to match
  the existing icons of the same kind (e.g. other `header_*` icons) rather than
  using it as-is. Follow the existing filename convention: `header_*`, `action_*`,
  `export_*`, `alert_*`.

## Changelog

- `CHANGELOG.md` uses date-based versioning (`yy.mm.dd`) for releases, but do NOT add
  date when recording change. Every change (bug fix, feature, refactor with
  user-visible/behavioral impact) MUST add bullet under `Unreleased` heading
  at top of file. Create `Unreleased` heading if missing.
- A small follow-up to a bullet already under `Unreleased` (same feature,
  still unreleased, not yet cited by its own PR/commit reference) may be
  folded into that existing bullet instead of adding a new one — use
  judgment, don't force a new bullet per commit for work that reads as one
  change to an end user.
- Dates added manually, only at release time, by renaming `Unreleased` to
  `yy.mm.dd` release date. Never add or guess date yourself.
- Keep entries terse, specific (what changed, why matters), match
  style of existing entries — no filler.
- Entries are end-user facing: describe user-visible behavior, not
  implementation. Skip function/file names, internal refactor details — those
  belong in the PR description instead.
- End each bullet with a reference sentence naming its source: `(PR #NNN)` for
  a squash-merged PR (check `(#NNN)` suffix in `git log origin/develop
  --oneline`), or `(Direct commit \`sha\`)` for a commit pushed straight to
  `develop` with no PR suffix. Multiple sources: list all, e.g.
  `(PRs #337, #338.)` or `(Direct commits \`abc1234\`, \`def5678\`.)`.
- Only cite `(Direct commit \`sha\`)` for a sha that is currently an ancestor
  of `origin/develop` (verify with `git merge-base --is-ancestor <sha>
  origin/develop`) — never a sha from a feature branch, even one already
  pushed. A branch can still be rebased/amended/force-pushed before merge,
  which rewrites its shas and silently invalidates the changelog reference.
  If work is still on a feature branch with no open PR yet, leave the
  changelog bullet without a source reference (or hold off adding the bullet)
  until either the PR opens (cite `(PR #NNN)`) or the commit lands on
  `develop` directly (cite its `develop` sha). Fix a stale/dangling sha by
  finding what it became — `git log origin/develop --oneline --grep="<msg
  fragment>" -i` or `git log origin/develop --oneline -S"<code fragment>" --
  <file>` — then correct the bullet, don't just drop the reference.

- User manual: it lives in the wiki repo (`../parkour2.wiki/user-manual/`, a
  plain git repo with only `master`, no PRs; every push goes live at once).
  Once a PR with a user-visible bullet is merged, offer to update the matching
  manual page(s) from that bullet (the page names match the app pages, e.g.
  `Requests.md`, `Statistics.md`). Edit only, then let the user review the
  diff (`gd` from inside the wiki) before you commit there; never push the
  wiki without the user's confirmation. Admin-only and deployment bullets
  belong to the wiki's DevOps pages, not the user manual.

## Submission forms (Add Request dialog)

- Downloadable documents shown in the "Submission forms" checklist live in
  `backend/static/docs/`. The registry is `backend/static/docs/forms.json`
  (`{id: {label, file, for_libraries}}`).
- File naming is mandatory: `YYYYMMDD_Name_with_underscores.ext` (version date
  first, no spaces, no other special characters). The date is shown to users and
  drives the "New!" badge (15 days). Tests fail on a registered file that breaks
  the rule, and on a dated file in `docs/` that is not registered.
- NEVER rename, copy, delete or register such a file by hand. Use, from `backend/`:
  - `python manage.py publish_submission_form "<path>" --replace <id> [--date YYYYMMDD]`
    for a new version of an existing form. It copies the file under the right
    name, repoints the entry (id and label kept; `--label` overrides) and deletes
    the old file.
  - `python manage.py publish_submission_form "<path>" --new <id> --label "..." [--for-libraries]`
    for a form that does not exist yet. It refuses a taken id and a file whose
    name (minus the date) matches an existing form.
  - The date defaults to today; use the date the user gives.
- Replace or new? If the user does not say "replace X" or "new", ASK which one,
  listing the current ids and labels (`jq -r 'to_entries[] | "\(.key): \(.value.label)"' backend/static/docs/forms.json`).
  Never guess from file names: a 2027 guideline is a replacement of the 2026 one
  even though the names differ. Do not add a second entry for the same document.
- After publishing: add a changelog bullet and run
  `python manage.py test request.tests.TestRequestDownloadEndpoints`.

## Commands

- Run backend tests: Makefile rule `djtest`.
- Run frontend tests: Makefile rule `playwright`.
- Build frontend: Makefile rule `reload-ux`.
- Command fails w/ permission error (e.g. built output files owned by root) → app likely inside Docker. Run command inside appropriate container instead `parkour2-django` for backend or `parkour2-vite` for frontend.

## Vite dev vs prod: same port, different servers

- Prod (`start-prod`) runs `vite build` then serves the static `dist/`
  output; dev (`start-dev`) runs the live Vite dev server with HMR. Both
  now bind `:5173` — the port was unified deliberately (was `5173`
  prod / `5174` dev, and `misc/nginx-server.conf`'s tracked port drifting
  out of sync with whichever server a host actually ran caused a real
  incident: nav rendered, content 502'd). Don't reintroduce a second
  port; if you need to tell dev and prod apart, check which npm script
  ran, not the port number.
- These remain different serving mechanisms regardless of the shared
  port — never run the raw Vite dev server (HMR) as a production
  deployment. It serves unminified per-module source over dev-only
  routes (`/@fs/`, `/@id/`, `/src/*`) that assume a trusted local
  machine, has a history of path-traversal/arbitrary-file-read CVEs
  when exposed publicly, and its HMR WebSocket isn't subject to the
  app's normal auth/CSRF handling. `frontend.Dockerfile`'s default CMD
  and `Makefile`'s `check-deploy-matrix` both guard that prod always
  builds+serves rather than running the dev server.
- `misc/nginx-server.conf` is one file, shared by nginx across prod,
  `parkour-test`, and `parkour-dev` (all three domains, one `server`
  block) — since the port is now identical everywhere, it no longer
  needs any per-host `sed`/override at all.

## Vue router needs an explicit index route

- `frontend/src/router/appRoutes.js`'s top-level `/` route has children
  for every page but no `path: ""` entry — without one, visiting the
  bare path renders `AppShell` (header/nav) but leaves
  `<router-view>` (`.app-shell-content`) empty, since no child route
  matches. This looks like a "blank page" but only the content area is
  blank; the nav bar renders fine. Fixed via a
  `{ path: "", redirect: "/libraries_and_samples" }` first child. Any
  future top-level route section added under `/` should keep this in
  mind if it also needs a bare-path landing page.

## Playwright e2e CI: Docker cache, e2e server, xdist isolation

- `docker-compose.ci.yml` (merged in via `COMPOSE_FILE` env, CI jobs only —
  never auto-loaded locally) adds `type=local` + `actions/cache` layer
  caching to both services' builds. `type=gha` was tried first and silently
  no-op'd (confirmed with `--progress=plain`: zero cache lines logged either
  direction, likely GitHub's 2025 Actions Cache Service v1 deprecation) —
  don't reintroduce it without verifying it actually attempts a cache
  exporter step in the build log, not just that the workflow doesn't error.
- `backend.Dockerfile`'s `COPY --from=ro_crate_html_tool` (fed by an
  unpinned `npm install ro-crate-html-js`, so its digest changes every
  build) must stay *after* the apt-get/uv-install layers in `pk2_base`, not
  before. Before those layers, its non-determinism invalidated the cache for
  everything below it on every single build, even with nothing actually
  changed.
- `pk2_testing`/`pk2_playwright` run `gunicorn` (`backend.Dockerfile`), not
  `runserver_plus` (Werkzeug dev server, still used by `pk2_dev`) — the dev
  server isn't built to serve real concurrent load reliably even
  `--threaded`, which only became visible once e2e tests actually ran in
  parallel (see `Makefile`'s `NcpuFraction`, tuned to use ~all cores; it
  used to collapse to 1 worker on GitHub-hosted runners, silently masking
  this and the point below for a long time).
- `playwright.ini`'s `--dist=loadscope` is load-bearing, not a speed knob:
  pytest-xdist's default `--dist=load` interleaves individual test items
  from the same file across different workers. `duties_page.py`'s tests all
  mutate the same shared duty rows (same facility/person/date range), so
  under `--dist=load` concurrent duties tests genuinely raced each other's
  inserts/reads — this reproduced locally 4/6 runs, 0/10 with
  `--dist=loadscope` (keeps a module's tests sequential relative to each
  other, still parallel across files). If a new test file mutates shared
  server-side state the same way, it inherits this same risk.
- `frontend_testing_suite/tests/utilities.py`'s `pretest_login_cached`
  shares one real login across the whole run (file-locked at a fixed
  `/tmp` path, since all xdist workers are subprocesses of the same
  container) instead of each test/worker logging in fresh. Use it for any
  new test that just needs an authenticated session; only
  `login_page.py` (which tests the login form itself) should call
  `pretest_login` directly.
- `--reruns=2 --reruns-delay=1` (`pytest-rerunfailures`) stays as a cheap
  safety net even after the above fixes — don't read its presence as "this
  test is known-flaky, ignore failures here."

## Security

- Never log secrets/sensitive data.
- Validate, sanitize all user input.
- Use Django ORM; skip raw SQL unless strictly necessary.
- Follow least-privilege, safe-default patterns.

## Python / Django / DRF (`**/*.py`)

- Use DRF serializers for input validation, response shaping.
- Business logic out of views; place in service modules/helpers consistent w/ existing codebase.
- Use Django ORM; skip raw SQL unless necessary, clearly justified.
- Follow existing naming, module, package conventions in repo.
- Add/adjust tests for behaviour changes; run with `python manage.py test --parallel`.
- Type hints where they improve clarity; skip overly generic abstractions.
- Any model/field rename, add, or removal: run `python manage.py makemigrations
  --check --dry-run` before committing, and actually apply the result with
  `python manage.py migrate` against a fresh database, not just a dev DB
  that already has the old schema — a rename that "works" on your existing
  local DB can still be missing its migration entirely. django-linear-migrations
  enforces one straight-line history per app; if `makemigrations` prompts
  "was X renamed to Y?", that's Django detecting a rename — answer
  accordingly rather than letting it fall back to drop+add, which loses
  data on any DB that already has rows.

  Background: commit `2c8c9b89` (LibraryType -> AnalysisType rename)
  shipped without this migration, which silently broke `migrate` on any
  fresh database until fixed by commit `2d4b3ded`.
- Never regenerate a migration by deleting the file and rerunning
  `makemigrations` from current model state. `makemigrations` only diffs
  schema — it has no way to know about a `RunPython`/`RunSQL` step a prior
  version of that migration contained (data sanitization, backfills, seed
  rows), so regenerating silently drops it with no error anywhere, since
  `makemigrations --check` only compares schema state too. If a migration
  needs to change, edit it in place, or check `git log -p -- path/to/that_migration.py`
  first and carry forward any `RunPython`/`RunSQL` operations by hand.
  This exact mistake dropped the name-sanitization step from `c9db14dd`,
  the AttachmentFileType seed rows, and the umlaut user-name
  transliteration while fixing the AnalysisType migration gap above —
  recovered in commit `d2ea3b02`.
- `make dev-ez` checks out `backend/**/migrations/` from Git as part of its
  historic-migration replay (snapshot/restore around the legacy archive
  unpack). Commit new/changed migration files before running it — an
  uncommitted migration gets silently reverted by the checkout, and the
  replay then fails or conflicts against a stale migration tree.

## Vue.js frontend (`**/*.vue`, `**/*.ts`, `**/*.js`)

- Use Vue 3 Composition API; stay consistent w/ existing patterns in repo.
- Prefer `<script setup lang="ts">` for new components; props/emits explicitly typed.
- Keep components focused; extract shared logic into composables/utilities only when clearly reduces duplication.
- Use project's existing API client/wrappers; no new networking patterns.
- Use Pinia for cross-component state (not every local interaction); don't mutate props; follow established store patterns.
- Use `computed`/`watch` intentionally; skip broad/deep watchers unless justified.
- Handle loading, empty, success, error states explicitly in UI flows.
- Favor accessible, semantic HTML, keyboard-friendly patterns.
- Date formatting/validation: use `frontend/src/utilities/dateUtils.js`
  (`formatDateForInput`, `formatDisplayDate`, `isValidDate`) instead of hand-rolled
  `new Date()`/`toLocaleDateString` calls.
- Rebuild frontend with `npm run build`. If running under `parkour2-vite` Docker container, prefer Makefile rule `reload-ux` instead.

### Modals/popups/dialogs

- Reuse `focusFirstElement`/`trapFocus` from `frontend/src/utilities/utilityFunctions.js`
  for any new modal, popup, or dialog — don't hand-roll focus logic per component.
- Every dialog needs: `role="dialog"`, `aria-modal`, `aria-labelledby` pointing at
  its heading, focus moved in on open, Tab-trapped focus, Escape to close,
  click-outside to close, and focus restored to the opener on close.
  Reference: `CostsPanel.vue`, `invoicingView.vue` (export popup, columns dialog).
- Give overlay + panel an entrance animation instead of a hard pop-in — an
  abrupt appear/disappear reads as broken UI. Use `@vueuse/motion`
  (`v-motion`, `:initial`/`:enter` variants) for this — overlay fades in,
  panel/modal fades+scales in, ~0.15–0.22s ease-out. Don't hand-roll
  `@keyframes`/CSS `animation`/`transition` per component for this — use the
  shared directive so every dialog's motion stays consistent and tunable in
  one place.
- Not every modal needs this pass — apply it when touching/adding a dialog,
  don't go back and retrofit every existing one in one sweep.

### Async fetches triggered by user-changeable filters

- Date/month pickers, search boxes, or any input that can re-fire a request
  before the previous one resolves need a stale-response guard (incrementing
  request-id checked before applying the response, or an `AbortController`).
  Without it, a slow earlier request can overwrite a newer one's data.
  Reference: `invoicingView.vue` `getInvoicing()` (`invoicingRequestId`).

### Tabulator: derive "displayed/exported rows" from the table, not a reimplementation

- When exporting or otherwise acting on "what the user currently sees" in a
  Tabulator table, read the table's own filtered state
  (`table.getRows("active")` / `table.getData("active")`) instead of
  re-filtering `rowData` by hand — a hand-rolled filter drifts from Tabulator's
  actual active filters (search + per-column) and silently exports the wrong rows.
