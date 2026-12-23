> Versioning is by dates (in `yy.mm.dd` format).

Unreleased
==========
- Request files: downloads of attachments (`/media/...`) were empty on a local instance served by Caddy (`make dev-easy`, `make demo`, `make playwright`), because Caddy ignored the `X-Accel-Redirect` header the application answers with. The Caddy profiles now serve the file from `./media` only when the logged-in application request asks for it (`/protected_media/` is no longer reachable directly, where before it was served without a login). File names with non-ASCII characters (umlauts, for example `Request_Schönberger.pdf`) are sent percent-encoded in that header, because a raw value never matched the file on disk behind nginx or Caddy. `make check-deploy-matrix` fails if a Caddy profile stops handling the header or serves `/protected_media/` publicly.
- Add Request: the "Formblatt S1 (GMO)" submission form is replaced by a new version (22 Dec 2026), now called "GMO Table S1.6". It downloads as an Excel file instead of a Word document, and the GMO help text and the GMO declaration of the request PDF now name it too. (Direct commits `b298dcf5`, `b480c3c7`, `f8c4c226`.)
- Deployment: `make db-migras` (the deploy that replays the migrations of the previous release on an empty database and then restores the data) no longer fails partway when the data tables have gained columns since that release, as it did with `column r.submitted_at does not exist` on 26 November. Until it was fixed by hand, the site answered with errors. The migrations that rebuild the library and sample tables now carry their own SQL, and the replay uses those fixed versions even with an older migrations archive. A test fails if a migration again builds its SQL from the live application code. (PR #448)
- Run Statistics and Sequences Statistics: new "Facility Comment" column (also in the Excel export). The uploaded values of both pages (counts, yields, run outcome and so on) and the comment can now be edited in the table by double-clicking a cell; lane, pool, request and library columns stay read-only. Every change is kept in the flowcell's change history. (PR #446)
- Invoicing: when a request is sequenced on flowcells of different months (typically ONT projects whose remaining samples are loaded later), library preparation is now billed once, for all its samples, in the month of the first flowcell. Later months no longer bill it again. (PR #445)
- Request files: every uploaded file now keeps its SHA-256 checksum, size, uploader, time and a snapshot of the browser request (IP, browser, headers). Taking a file off a request after the PI approved it no longer loses it: the old copy is kept as an earlier version (a re-uploaded file with the same name and type is linked as its replacement) and listed, read-only, under the new "File history" button of the request editor. While the request is still a draft (nothing approved yet) a removed file is deleted for good, and the deletion is logged (time, checksum, file name, user, IP and browser details) in the admin. Files uploaded before this release have no checksum until they are changed. (PR #443)
- Invoicing: prices change per month. A price changed in the admin applies to the whole month it was changed in, not only from the day of the change: a flowcell of the 3rd is invoiced with the price changed on the 15th. Earlier months keep their price, and when a cost is changed several times in a month the last price is the price of the month. The history keeps the real date and time of each change; the Costs panel and the Prices sheet show one price per month. (PR #441)
- Invoicing: new admin command `python manage.py import_cost_history <price list .xlsx files>` imports old price lists (one per month, sheets Fixed Costs, Preparation Costs, Sequencing Costs) as history rows of the costs, dated the first of their month, so past months are invoiced with the price list of their month. Without `--apply` it runs everything inside a rolled-back transaction and checks every price in the lists against the invoicing code; `--show-rows` prints the rows that would be written. It builds on the baseline history rows of the change-history fix. (PR #442)
- Change history: every record that kept no history row (all costs, plus the default file types, sequencers and any other record created before history tracking or by a bulk operation) gets a baseline entry with its current values when this release is deployed, in every model that keeps a history. The first edit of such a record then shows its old and new value in the history, and for invoicing it no longer changes the price of past months. Records whose history starts with a change, or that were changed without being recorded, can't be restored from the history: the deploy log and `python manage.py seed_history_baseline --dry-run` list them. (PR #437)
- Libraries and Samples: the dry run of `manage.py cleanup_unattached_records` now also lists every unattached library and sample per creation year (`--summary-per-month` adds the months) and per PI of the creator, each count split by status (failed below 0, draft 0, processed above 0), and how many each option would delete. `--yes` is replaced by `--rm-unsubmitted` (drafts, status 0), `--rm-failed` (taken off a request by staff for a resequencing) and `--rm-processed`, or `--rm-all` for the three; without one the command only reports and says which to use. Only records older than the age limit that nothing refers to are ever deleted. Records created before the creator was recorded are listed as such. A deleting run prints no tables. (PR #437)
- Libraries and Samples: new admin command `manage.py cleanup_unattached_records` removes libraries and samples that were created but never added to a request (abandoned drafts). It only touches records with status 0 that nothing refers to and that are older than 90 days (`--older-than-days`), and only reports unless one of the `--rm-*` options is given. (PR #440)
- Saving on a page that was already open no longer sends you to the login page after you logged in again in another tab. A changed session is now reported with a message asking you to reload the page, and nothing is lost silently. (PR #439)
- Libraries and Samples: a library or sample you created but have not put into a request yet can only be added to a request by you (or by staff), so nobody else can claim it by guessing its number. Records created before this change can only be added by staff. (PR #436)
- Deployments: the nightly refresh of a blue/green staging host (`misc/bg-nightly.sh`) no longer fails when the database is already ahead of the production dump, for example after a release that added foreign keys. It now rebuilds the schema from the dump in one transaction (a failure still leaves the old data untouched) instead of `pg_restore --clean`, and keeps the staging host's own logins. (PR #435)
- Deployments: `make bg-deploy`, `make dev`, `make dev-easy` and `make prod` now stop at the start when the disk holding Docker has less than 15 GB free (change the limit with `PK2_MIN_FREE_GB`), instead of failing half-way through a build, after `make dev`/`make prod` had already removed the database volume. After a successful `make bg-deploy`, release images that are not the live or previous backend, dangling images and build cache older than a week are removed, so releases no longer fill the disk over time (the previous release stays for `make bg-rollback`). (PR #434)
- Invoicing: the Costs panel and the "Prices" sheet of the Excel export now list the prices in force during the selected month, one row per price period with Valid From / Valid To, including costs that were archived afterwards (for example a retired platform or prep kit). Past months' price lists are complete again, without un-archiving anything. (PR #420)
- Security and robustness fixes from the API audit. (PR #433)
  - Opening a library or sample that is not yet attached to a request no longer fails with a server error.
  - The list of attachments shown after uploading files only includes your own and not yet attached files, not other people's.
  - The cost unit list only shows your own cost units (PIs: their group's); staff see all.
  - Saved user paths are limited to 50 short text entries.
  - The "request approval" email has a length limit for subject and message, and each user can send at most 20 per hour.
  - The API documentation pages need a login.
  - Opening a file that does not exist as a PI account shows "not found" instead of an error.
  - Sample sheet, benchtop protocol and pooling template downloads now require the CSRF token the application already sends.
  - The unused Galaxy upload actions of the metadata exporter were removed.
- Security: uploading request attachments now requires the CSRF token the application already sends, so another website cannot upload files in a logged-in user's name. (PR #432)
- Libraries and Samples: the page now asks the server who is logged in once instead of twice, so a staff user can no longer be shown the non-staff view when the second request fails. If the request fails, the error message now includes the technical cause (error code, HTTP status, message) for all users, so screenshots help us diagnose it. (PR #429)
- Performance: data sent by the server (for example the Libraries and Samples table, about 7 MB) is now compressed in transit, about 19 times smaller, so pages load faster and fail less often on slow or unstable connections (VPN, Wi-Fi), where "Network Error" / "User details fetch failed" could appear. (PR #428)
- Security: once a request's libraries or samples have been submitted, only staff can change or delete it; owners and PIs can then only edit its related projects. Uploading a signed request form no longer approves a request (approval is done through the emailed link). Requests can no longer be changed through the generic update call of the API (the Save button is unaffected). (PR #427)
- Security: when creating or editing a request, libraries, samples and files that already belong to another request are refused, so nobody can attach (and then see or change) other people's records by guessing their numbers. (PR #425)
- Security: the approval link sent to PIs only approves a request when opened; the other actions on that address (creating requests, for example) are no longer reachable without logging in. (PR #424)
- Dev tooling: pre-commit runs unref (dead-code finder) next to ruff. Configuration marks Django and Django REST Framework names (admin classes and their attributes, serializer methods, viewset hooks, settings, test classes) as used so it does not flag framework-called code. Removes 7 genuinely dead utility functions (verified by ugrep). Caveat: global `get_*` pattern is broad — hides real dead `get_*` functions if any are added; `frontend_testing_suite` override uses `used-names = ["*"]` wholesale — new dead code there goes unnoticed.
- Security: the sample/library list and the requester's contact details of a request are only returned to its owner, the owner's PI group and staff; other users get "not found". (PR #422)
- Security: researchers and PIs can no longer read, change or delete libraries and samples of other people's requests through the API. They see only their own requests (PIs: their group's); staff are unchanged. (PR #421)
- Admin: the "Mark as archived" / "Mark as non-archived" actions and the Archived filter are back for Fixed, Library Preparation and Sequencing costs. An archived price counts as 0 only for flowcells dated after it was archived; earlier flowcells keep the price in force at their date. (PR #416)
- Deployments: production releases of the backend can now be swapped without downtime and without logging anyone out: the new version starts next to the old one, is migrated and checked, and only then receives traffic; the old one finishes its running requests and is stopped. Releases with schema-breaking migrations are refused unless a maintenance window is requested, and the previous version can be restored with one command. Admins find the steps in the wiki ("Blue/green deployment"). (PR #406)
- Libraries and Samples: new optional "Secondary Organism" field. It is editable in the admin panel, returned by the API, searchable and filterable in the Libraries and Samples table data, and included in Excel exports and RO-Crate exports. Each organism lists which organisms may be used as its Secondary Organism (set in the Organism admin panel, returned by the organisms API); a Library or Sample cannot be saved in the admin panel with a Secondary Organism that is not on its Organism's list, and an organism with an empty list accepts none. The Add Request form does not offer the field yet. (PRs #415, #438.)
- Table filters: the tooltip of a column filter box now starts with the column name in bold, followed by the filter help. (PRs #408, #410.)
- Sequences Statistics: the fragment length columns now appear in the order P10, Q1, median, Q3, P90, Fragments Counted, in the table and in the Excel export. (PR #409)
- Tables: pasting copied cells (for example a column of concentrations from Excel) into Library Preparation, Incoming Libraries/Samples and the other editable tables works again; it silently did nothing before. The paste error list now shows the value that was pasted into each rejected cell. It regressed in the Tabulator 6.6.1 → 6.7.1 update (2026-11-09). (PR #413)
- Tables: new "Apply to Selected" in the right-click menu. Select several cells in one column (drag or Shift+click) and right-click one of them to copy its value to the selected cells only, so rows hidden by a filter (for example another request in Library Preparation) are not overwritten the way "Apply to All" does. (PR #413)
- Run Statistics, Sequences Statistics, Libraries & Samples, Incoming Libraries & Samples, Library Preparation, Pooling, Load Flowcells: one "Expand all" / "Collapse all" button opens or closes every group (flowcell, request or pool) at once. Its label follows manual opening and closing of groups. It replaces the former "Toggle Views" button. (PR #405)
- Demo data: the demo now has Run Statistics, Sequences Statistics and a running flowcell on Load Flowcells, and its "today" is pinned to 15 Nov 2021 with fixture dates compressed around it, so every page's default date range shows data however long the demo stays deployed. (PR #412)


26.11.26
========
- Request editor: the "Sample Forms" buttons in the Add Request dialog are now a "Submission forms" checklist with a Download button; tick one form to download it, or several to get them in one zip. Every form shows its version date (also part of the file name) so outdated templates are easy to spot, and forms from the last 15 days are marked "New!". In Libraries mode the dialog offers the submission guidelines. New in the list: the 2026 submission guidelines (PDF), and the Cut&Tag and GEM-X Universal 3' v4 4-plex OCM submission forms. (PR #404)
- Top navigation bar: it now switches between full-text buttons and icon-only buttons as the window is resized, instead of only when the page loads. Icon-only buttons show a tooltip and have an accessible name. New browser tests cover wide, narrow, resize and reload cases. (PR #402)
- Request approval: the approval link no longer approves a request that was never sent to the PI for approval, or when the token is missing from the link. (PR #396)
- Sequences Statistics: the Excel export now leaves out RELACS libraries, which hold one value per demultiplexed sample for some metrics, and shows a warning with the number of skipped rows instead of exporting them with empty cells. (PR #392)
- Request approval: admins can pick "Approval delegates" on a Principal Investigator in the admin panel (master accounts of that PI only). Approval emails are then sent to the PI and to these delegates; the PI always stays a recipient. (PR #400, direct commit `5466645f`.)
- Invoicing: costs on an invoice are now calculated with the prices that were in force on each flowcell's date, tracked via the change history of the cost tables, instead of always the current prices; staff can edit prices directly and past months keep their old totals, so archiving prices in the admin is no longer offered. (PR #390)
- Run Statistics and Sequences Statistics: the tables and their Excel exports now show the values the pipelines newly send. Run Statistics adds PhiX Alignment Rate, Yield, PF, Occupied, PMG Shift, Polony Density, Custom Recipe, Sequencer Side, Lane Loading Format and Run Outcome. Sequences Statistics adds the Fragment size quartiles and 10th/90th percentiles, Fragments Counted, Peaks, FRiP, Peak Genome Coverage and the Hi-C Unique Pairs (%). (PR #398)
- Request editor: the Analysis Type of a library or sample is shown by name, and stays in its dropdown, even when that type is not linked to the item's Protocol or is archived; archived Protocols are also shown by name, instead of the raw id. (PR #387)
- Request form: the "Formblatt S1" download offers the updated template. (Direct commit `89f21068`)
- Usage: two new density plots on top of the page compare Library Concentration (ng/µl) and Optical Duplicate Rate (%) for a chosen Library Protocol (green), or two protocols side by side (purple and orange), with one tick per library. They follow the page's date range and Show filter. The "Protocol statistics" selector sits in the header; the 2nd Protocol, From/To, Show and a new "Min. data points" setting are in the new Filters popup. "Min. data points" (default 3) now applies to every chart on the page: Principal Investigators, Analysis Types and Turnaround Time categories with fewer data points are hidden, so a protocol or sequencer with one or two requests no longer shows up as a misleading box. (PR #384)
- Load Flowcells: "Apply to All" on Loaded concentration or PhiX changes only the lanes of the flowcell it was used on again, instead of every flowcell in the list.
- Site Administration (gear icon in the top bar) opens in a new tab again, instead of replacing the current page. (Direct commit `bf978c56`)
- Libraries & Samples: the Excel export now has the "Input" value split into two columns, "Input" (number only) and "Input Unit", so the amount can be used in calculations. Follows the User/Facility mode selected in the table header. (Direct commit `6e3d96af`)
- Load Flowcells: the calendar popup of the From/To date filters is no longer clipped inside the date box, so dates can be picked from it again. (Direct commit `dd00a547`)
- Request approval: the Deep Sequencing Facility is no longer copied on the end-user approval email (it still gets the PI's copy), and the PI's email now reads "The request NNNN was approved" instead of "<PI> approved your sequencing experiment". (Direct commit `d24b1a70`)
- Invoicing: the Excel export now also contains a "Prices" sheet listing the current Fixed, Sequencing and Preparation prices in one table, fetched at export time. With a macro-enabled (.xlsm) template, the prices go into an empty "Prices" sheet already present in the template; if there is none, the export still works and shows a warning. (PR #379)
- Admin panel: the Index Type edit page shows its I7/I5 indices in the two-pane "Available / Chosen" selector again, instead of the search-as-you-type box. (Direct commit `622e67f6`)
- Admin panel: importing standalone I7/I5 indices from a spreadsheet now links them to their Index Type by name, so they show up under the correct Index Type instead of remaining unlinked. (Direct commit `5036cfe4`)
- Admin panel: change history now also covers Libraries, Samples, Users (PI, Organization and Cost Unit reassignments), Sequencers, Pool Sizes, Read Lengths, Nucleic Acid Types, Index Types, I5/I7 Indices and the three cost tables. Archiving and un-archiving are recorded too, and bulk status changes on pooling and flowcell loading are logged. Cost Units that are still in use are now archived instead of deleted. (PR #375)
- Restoring a database snapshot (`make load-postgres`, also used by `make db`) now stops with an error when a table fails to load, instead of silently leaving it empty. Duplicate-key messages from tables the migrations already filled are still ignored, and a missing `misc/latest.sqldump` is reported. (PR #376.)
- Admin panel: deleting records no longer breaks pages that still point at them. Index Types, Index Pairs and indices (I5/I7) are now archived by default, and an Index Type archived in the admin also archives its pairs and indices; permanent deletion (meant for failed imports) is opt-in through a confirmation checkbox, and records used by a library or sample that reached Sequencing (or later) are always archived, never deleted. The plain "Delete selected" action is replaced by this guarded one. Lists and detail views (Index Pairs, Libraries, Library Preparation, Pooling) show an empty value instead of an error when the Index Type or sample they referred to is gone. Importing Index Pairs from a spreadsheet is now all-or-nothing: a failure part-way no longer leaves a partial import behind. (PRs #370, #373.)
- Admin panel: Organisms, Library Protocols, Analysis Types, Read Lengths, Nucleic Acid Types, Pool Sizes, Sequencers, PIs and Organizations are now archived instead of deleted when anything still uses them, and permanent deletion is opt-in through a confirmation checkbox. Pages that listed records pointing at a deleted catalog entry show an empty value instead of an error. Archiving and un-archiving (including the "Mark as archived" admin actions and the Index Type/Pair cascade) is now recorded in the change history of every history-tracked model. (PR #375)
- Libraries & Samples "Date" column now shows the latest available request date instead of always the creation date: submission, else PI approval, else creation. A header tooltip explains the order. The Request PDF "Date" follows the same order. (PR #374.)


26.10.05
========

Breaking Changes:

- Backend settings package renamed from `wui` to `config` (`DJANGO_SETTINGS_MODULE` is now `config.settings.*`); deployments/scripts setting that env var directly need updating. Also added an import-linter check enforcing that the shared `common` app never imports domain apps, catching one existing violation. (Direct commit `5cbc20a`.)
- "Library Type" renamed to "Analysis Type" end-to-end (model, API fields and endpoints, admin, exports), not just the frontend column label — avoids confusion with Library Protocol. `/api/library_types/` and `/api/usage/library_types/` are now `/api/analysis_types/` and `/api/usage/analysis_types/`; the `library_type`/`library_type_name` JSON keys on libraries/samples/run-statistics/sequences-statistics responses are now `analysis_type`/`analysis_type_name`. (Direct commit `2c8c9b8`.)

Non-breaking changes:

- Added optional self-hosted GoatCounter web analytics, configured per deployment (dev/test/prod/demo each point at their own site) via VITE_GOATCOUNTER_URL; unset by default, so this is a no-op unless a deployment's env file opts in. Tracking now also covers "Return Pool to Index Generator". (Direct commit `4fbbbe7`.)
- Removed unused legacy static assets (DataTables, jQuery, noty, daterangepicker, underscore, Bootstrap 3, glyphicon fonts) that had no remaining references anywhere in the app; server-rendered pages (login, password reset, error pages) now use Bootstrap 5 instead of Bootstrap 3. No user-visible change other than faster page loads. (PR #358.)
- Libraries & Samples table now shows a "Flowcell Created" column with the creation date of each flowcell a library/sample was sequenced on, aligned to the existing Flowcell IDs column. (PR #354.)
- Added two box plots to the Usage page, "Turnaround Time by Sequencer" and "Turnaround Time by Analysis Type", showing the spread (min/median/max, plus individual points for any outliers beyond the whiskers) of days from request submission to flowcell loading (first flowcell creation; the sequencer is that of the first flowcell), backed by a new `Request.submitted_at` timestamp — set automatically when a request's first library/sample is submitted (status 1), and backfilled for pre-existing requests from their legacy approval timestamp via migration. The Usage page now shows 4 charts in a 2x2 layout — Principal Investigators and Analysis Types on top, their matching Turnaround Time box plots below — and long x-axis labels (over 18 characters) are truncated with an ellipsis. The page defaults to the last 6 months, and a new "Show" selector next to the date range (All records / Libraries / Samples) filters all four charts by record type. Charts share one palette: purple/orange for Libraries/Samples (box plots take the colour of the selected record type), dark teal for box plots over all records, black box plot lines and outliers. (PRs #354, #369.)
- Added a `make dev-fix` target: deploys like `make dev`, but also loads demo fixture data. `make dev-ez` now loads demo fixture data instead of an empty DB. (PR #354.)
- Adopted VueUse composables and Motion across the frontend (browser listeners, storage, debounce, clipboard, resize, and dialog animations), including animated save-confirmation dialogs in the Request Editor. (PRs #350, #352.)
- Added Playwright e2e coverage for Request Editor (edit/delete a request), Invoicing (billing-month view, Excel export), Load Flowcells (sample sheet download, destroy flowcell), and Runs/Sequences Statistics. (Direct commit `9380fb48`.)
- Fixed a fresh database migrate failing outright: the Analysis Type rename shipped without a migration for the model rename itself, and some apps had accumulated conflicting/duplicate migrations from unrelated work. (Direct commit `2d4b3de`.)
- Fixed the above migration repair having dropped three data-safety steps in the process: sanitizing invalid library/sample names before enforcing the new naming rule, seeding the default Attachment File Types, and transliterating umlauts in existing user names. (Direct commit `d2ea3b02`.)
- Removed hardcoded institute domain from nginx config, the request-approval page's contact email, and fixture/test data. (Direct commit `6d3cda25`.)
- "Library Type" renamed to "Analysis Type" end-to-end (model, API fields and endpoints, admin, exports), not just the frontend column label — avoids confusion with Library Protocol. `/api/library_types/` and `/api/usage/library_types/` are now `/api/analysis_types/` and `/api/usage/analysis_types/`; the `library_type`/`library_type_name` JSON keys on libraries/samples/run-statistics/sequences-statistics responses are now `analysis_type`/`analysis_type_name`. (Direct commit `2c8c9b89`.)
- Dates now display as `YYYY.MM.DD` everywhere (tables, exports, PDFs, filters) instead of the old `DD.MM.YYYY`. Date-range filters (Duties, Libraries & Samples, Load Flowcells, Runs/Sequences Statistics, Usage) use a new masked text input with a calendar picker instead of the browser's native date field. (PR #343.)
- Table header filters: removed gray placeholder text, hint now only in the hover tooltip; filters now trigger 800ms after typing stops (was Tabulator's default 300ms), except Libraries & Samples, which triggers at 2500ms or on Enter. (Direct commit `71e46c72`.)
- Fixed a migration that could crash applying the new library/sample naming rule to a database with pre-existing invalid names (real production data has some) — invalid names are now cleaned up automatically instead of the migration failing outright. (Direct commit `c9db14dd`.)
- Duties: migrated to the shared Tabulator-based table used elsewhere in the app, with a redesigned header (search, period filter, and an "Add Duty" button that opens a dialog instead of an always-visible form), sortable date columns, and a new default filter of "Past 1 Year" sorted by most recent end date. (PR #341.)
- Library/Sample names: restricted to letters, numbers and underscores in the request editor's Name column, capped at 99 characters, with a tooltip explaining the rule. (Direct commit `055386ee`.)
- Index I7/I5, Mean Fragment Size, and Size Distribution validation rules are now also enforced on the backend, closing gaps where the API accepted values the frontend would have rejected. (Direct commit `a6165393`.)
- Added header tooltips to the request editor's Index I7/I5 columns explaining the allowed characters and max length. (Direct commit `81347594`.)
- Libraries & Samples: column search now filters across the full result set server-side (not just the loaded page), Advanced Filters gained Index range filters and its dropdown shortcuts back, "Plate Coord" is now computed correctly and consistently, and global search now finds records by Index Type. Incoming, Preparation, Load FCs, Pooling, Run Statistics, and Sequences Statistics got the same filter hint-text and per-column filtering treatment. (PRs #337, #338, #339, #340.)
- Removed the legacy ExtJS shell in favor of a native Vue app shell and navigation, with a restyled top nav bar. (PRs #329, #330, #331, #332, #333, #334, #335. Direct commit `8075e97`.)
- Emails: fixed an outdated logo in notification headers, and gave transactional emails (approval, password-change, expired-link) a consistent styled layout. (PR #323, direct commit `fce24478`.)
- Fixed Load Flowcells "Apply to All" not persisting loading concentration/PhiX values. (PR #328.)
- CI: fixed the weekly dependency-update workflow failing due to a stricter zizmor action-pinning requirement. (Direct commits `e681af9c`, `a00ba038`.)
- Added a staff API endpoint for looking up PIs, so dissectBCL no longer needs a static configuration list. (PR #317, direct commit `5ddb4fe0`.)
- Fixed bulk create/update endpoints breaking after a dependency upgrade. (Direct commit `3190d000`.)
- New Vue-based Invoicing page, replacing the old ExtJS grid. (PR #308.)
- Infrastructure: moved the backend base image to Debian 12 for Playwright/Firefox support. (PR #319.)
- RO-Crate export: improved reliability on per-record errors, richer metadata, and an offline-browsable HTML preview in the export. (PRs #314, #315, #316, #327.)
- Removed unused staff-only pages. (PR #323.)
- Add/Edit Request: clarified "Minimum Read Length" labeling, fixed index dropdowns picking the wrong I7/I5 pair for kits with duplicate sequences, fixed admin errors on large index assignments, and save confirmations now include the request ID. (Direct commits `168ea9a6`, `dec032c1`, `a9fe1c99`, `b2bb16be`.)
- `make djtest` now stops at the first failure instead of running the full suite. (Direct commit `f6ccb691`.)
- Fixed CI's Playwright job intermittently failing on a fresh runner because tests started before the frontend build had finished starting up. (PR #341.)


26.07.28
========

- Requests: `put_filepaths` (called by `wd40 rel .` per flowcell) now appends each ingested path entry instead of overwriting `filepaths`, deduplicating identical entries — a request split across flowcells or resequenced now retains all of its known data/metadata locations.
- Deploy: fixed `misc/nginx-server.conf` to commit the prod Vite port (5173) instead of the dev one (5174), matching `Caddyfile`/`frontend.Dockerfile` — `make clean` always resets the frontend proxy port to prod regardless of a dev or prod deploy, so a dev port checked into git showed up as a spurious modification after every deploy.
- Load Flowcells: pools containing only QC-failed (negative status) libraries/samples alongside fully-pooled (status 4) ones can now be loaded onto a flowcell; a warning is returned instead of a hard block. Pools with any other non-ready status (e.g. still mid-workflow) are still rejected.
- Requests: file reference popup now labels the file hash "Checksum" instead of "MD5", since `wd40` computes it with BLAKE3 (`b3sum`), not MD5.


26.07.16
========

- Load Flowcells: restored the "Download Sample Sheet" action (per-flowcell button in the group header), including the `download_sample_sheet` and `retrieve_samplesheet` backend endpoints and the AVITI RunManifest format.
- Load Flowcells: "Apply to All" now stays within the flowcell (its lanes) instead of spilling across flowcells sharing a request or protocol.
- Load Flowcells: selecting a lane from a different flowcell no longer leaves its checkbox visually checked after the warning; the invalid selection is undone.
- Load Flowcells: redesigned the Load dialog — larger window, Sequencer and Flowcell ID moved beside the lane assignment with inline labels, and the Available Pools list reflowed to use the full vertical height.
- Requests: normal users can now edit Related Projects on locked requests.


26.07.14
========

- New VueJS/Tabulator user interface available for Index Generator and Load Flowcells. These were the last submodules that were pending, so all submodules are now on the new frontend except Invoice, Statistics and Usage (still WIP).
- Support to unload pools from flowcells, plus a "destroy flowcells" fix and clearer labels.
- Index Generator: added a "Fill %" column and increased visibility of the Index Type column; header changes and styling fixes. Pool "Fill %" now respects the multiplier. Library coordinates are preserved when generating indices.
- "Apply to all" / "Apply to selected records" is now more lenient: with no selection it applies to all records.
- Change Ownership: now a search box, resequencing is available through it, and related projects are open to all users (with restrictions for normal and PI users). Related-projects scope is now enforced on the write path (security).
- New Statistics pages.
- RO-Crate: new Viewer with refined structure and MD5 generation; export button is restricted to staff; fixed preview and PDF export dropping name-only linked entities (#300); clarified the Size tooltip.
- Emails: new `INSTANCE_VERSION` and `INSTANCE_NAME` env vars; instance version moved from the email subject into the signature.
- Excel export cell typing is now explicit.
- Added a sample/library name-ending validator to avoid downstream pipeline errors.
- The Request edit window now forces a fresh GET of the request when opened.
- Version number is now shown properly.
- Updated backend and frontend dependencies (Django 5.2, simple-history 3.12, and others), with the required migrations added.
- Fixed nginx config for `make prod`: proxy `/vue/vue-assets/` to the frontend with the `/vue` prefix stripped, so the new UI assets load with the correct MIME type instead of a blank page.


26.04.23
========

- Many small fixes and changes, e.g. added Organism column in L/S view.
- Added django-error-mail-dedup extension to avoid frontend retry storms.
- Fixed both db_data/ and report/ URLs that were broken since we renamed to removed_ some fields.


26.04.01
========

- If anything goes wrong with this version we'll just pretend it was an April's Fool joke.
- Improvements, bugfixes and refined UX for the new frontend.
- L/S page now shows date of Request creation, among other cosmetic changes in the header (e.g. showing Creation Date and Protocols.)
- Requests now track when their first S/L was approved on QC, or loaded on a Flowcell.


26.03.23
========

- New UX, now Tabulator (and many of the features we added) will be facing all users. Including "Add Request" page.
- Updated backend and frontend dependencies. Also, frontend container now uses node version 25 instead of 20, and is based on debian bullseye instead of bookworm.
- Small bugfixes for old concentration field rename (at invoicing, report, and requestviewset!)
- Meaningful read lengths for the new "Incoming" frontend.
- The "full db dump" at `/report` has now a download XLSX functionality that helps calculating turnaround.
- Updated fixtures.
- Support for any number of cells (e.g. Morula)
- All emails sent by Django have a copy to `settings.SENDER_EMAIL` so that their webmail app has a copy. It is highly recommended that such account has a filter to messages with the subject "[ Parkour2 | x ]" where `x` can be: "pending approval", "request approved", or "new message".


25.12.02
========

- Finalized the upgrade with Tabulator frontend to many of the staff users' submodules in the app, and the Samples and Libraries models were updated accordingly too.


25.08.14
========

- Sequencing Depth for Samples and Libraries accepts 1 decimal position, and any positive values (before it would only take 10 as minimum.)
- Indices, when loading a sequencing request can have any length above 5 now.
- IndexType has no read length anymore.
- Index Generator now allows having indices of different lengths, simply focusing on the overlapping cycles.
- Archival of IndexPairs will also propagate the action to its constituent indices, and (if the pair is the last in such grouping) to IndexType too. Unarchival behaves similarly.
- Downloading SampleSheet is now customized for the case of sequencer names that start with `AVITI`, given that new emerging technologies are giving better results. In such case, the i5 is reverse complemented, so that we keep our 'standardization' effort as we have always done (centered on NovaSeq.)
- Potential fix to BarcodeCounter bug (generate fn. was using its default argument, which would take the year from when module is loaded, not when the fn. is called) that caused to be reset every year when a new deployment was made.

We've a new frontend using Tabulator, and transitioned the first few submodules for staff users. There are several changes to models, most notable Samples and Libraries. Also, several fields were renamed with a `removed_` prefix and marked as no longer in use. In the future, we'd remove these fields and copy old data to the new versions (if applicable), for example: `concentration => measuring_value`.

- We've a new frontend using [Tabulator](https://www.tabulator.info) and VueJS for the submodules of staff users. There are several changes to models, most notable Samples and Libraries.

- Several fields were renamed with a `removed_` prefix and marked as no longer in use. In the future, we'd remove these fields and copy old data to the new versions (if applicable), for example: `concentration => measuring_value + measuring_unit`.

- Various fields added for measurements, biosafety, and tracking. <details><summary>Click here to see detailed information on models' changes.</summary>

    #### library_sample_shared.models.GenericLibrarySample
    New Fields:
    - measuring_value: FloatField for measured value.
    - volume: FloatField for sample volume.
    - percent_total: FloatField for smear analysis (% total).
    - measuring_value_facility: FloatField for measured value at the facility level.
    Removed Fields:
    - concentration: Renamed to measuring_value.
    - concentration_method: Renamed to removed_concentration_method (marked as not in use).
    - equal_representation_nucleotides: Renamed to removed_equal_representation_nucleotides (marked as not in use).
    - amplification_cycles: Renamed to removed_amplification_cycles (marked as not in use).
    - dilution_factor: Renamed to removed_dilution_factor (marked as not in use).
    - concentration_method_facility: Renamed to removed_concentration_method_facility (marked as not in use).

    #### sample.models.Sample
    New Fields:
    - measuring_unit: CharField for measuring unit with choices.
    - biosafety_level: CharField for biosafety level with choices.
    - gmo: BooleanField for genetically modified organism.
    - measuring_unit_facility: CharField for measuring unit at the facility level.
    - gmo_facility: BooleanField for genetically modified organism at the facility level.
    Modified Fields:
    - nucleic_acid_type: Verbose name changed to "Input Type".
    - rna_quality: No structural change.
    No Removed Fields.

    #### library.models.Library
    New Fields:
    - measuring_unit: CharField for measuring unit with choices.
    - measuring_unit_facility: CharField for measuring unit at the facility level.
    Removed Fields:
    - qpcr_result: Renamed to removed_qpcr_result (marked as not in use).
    - qpcr_result_facility: Renamed to removed_qpcr_result_facility (marked as not in use).

    #### library_preparation.models.LibraryPreparation
    Removed Fields:
    - spike_in_description: Renamed to removed_spike_in_description (marked as not in use).
    - spike_in_volume: Renamed to removed_spike_in_volume (marked as not in use).
    - nM: Renamed to removed_nM (marked as not in use).
    - qpcr_result: Renamed to removed_qpcr_result (marked as not in use).
    </details>


And, we introduced as a new model (`LibraryPreparationTemplate`) for managing XLSX spreadsheet files that work as templates during Export (functionality will be described in documentation because it deserves a page of its own.)

24.12.09
========

Breaking changes:

- API endpoint `api/analysis_list/analysis_list/?flowcell_id={FCID}` was updated to return a list of 3 strings representing the organism (name, which is the old string returned until now, plus: label for naming downstream analysis directories, and a yaml key or filepath for downstream analyses e.g. dorado, cellranger, snakePipes, etc.)

Non-breaking changes:

- Fixed 'DoesNotExist' error when deleting a Request, due to a wrong implementation of History tracking.
- Fixed an edge case where latency could swap samples/ libs from one request to the other when User changed its view too quickly. (#178)


24.11.14
========

- Follow-up to the organisms' name changes: we added 'label' and 'yaml' fields to the model. They are very much like name, but curated for downstream analyses' needs that were before handled by either dissectBCL, BigRedButton, and nanoporeReads_dataTransfer. On our next release, we'll update the corresponding API endpoint to return all needed information.
- **We're now running on Python 3.12** (its CI jobs were reintroduced), and we have also added support for Python 3.13.
- We have switched over to `uv` everywhere (Makefile, Docker, CI) instead of plain `pip-tools`.
- Replaced `isort` and `black` with `ruff` (CI).
- Added a 'Get Flowcell' context menu for staff users to find where each sample is being sequenced.
- Fixed a bunch of typos.
- Added history tracking to some of our key underlying models (e.g. Duties, Requests, Samples, Libraries, Organisms, Library Type, Library Protocol, Organization, PI, and CostUnit).


24.10.18
========

- E-mail communications: grayed-out "send" button after 1 click, to avoid spamming inboxes.
- Fixtures: `save_initial_data` management command will now be using the built-in json formatter instead of `jq`.
- Updated clipboard functionality at Incoming submodule.
- Updated organisms names on both production database and fixtures.
- Updated dependencies.


24.08.20
========

Breaking changes:

- Temporarily dropped CI tests for Python 3.12, which were [broken via Numpy dependency](https://numpy.org/doc/stable//release/1.26.0-notes.html)). We're using Python 3.11 since Parkour2 version 0.3.9 anyway. We'll catch-up to Python 3.12 once the situation stabilizes and other projects are successful sailing through this difficulty... For now, our `requirements.txt` environment is unable to resolve under 3.12

Non-breaking changes:

- Fixed a bug that made flowcells on the last day of the month not to be listed under Load FCs or Invoicing. Now, we are only blind over the last minute of the last day of the month.
- New retrieve_samplesheet API endpoint under flowcells. By default, it gets you the XLSX samplesheet containing all lanes of a flowcell. For example, `<URL>/api/flowcells/retrieve_samplesheet/?flowcell_id=...`
- Dropped pip cache (experimental Dockerfile syntax) to avoid obscure error messages. We are dealing with these (and other pkg caches) by using a cronjob that runs the build in the VMs.


24.07.24
========

- Index Generator was adjusted to work coherently with Samples that were coming back after 'Destroy Pool' (indexes are fixed, as Libraries.)
- Fix crash (FPDFUnicodeEncodingException) when user tries downloading the Request signature form with non-UTF8 characters in the Description.
- Dev deployments now have an integrated tool available for generating, saving, and running SQL queries: [SQL Explorer](https://www.sqlexplorer.io)  (use: `make enable-explorer` to activate, and then navigate to `<URL>/explorer`.)
- Updated all of our Python package dependencies.


24.06.28
========

- 'Destroy Pool' option when right-clicked on pools, in the 'Pooling' submodule. (#109)
- New search bar component in the 'Libraries & Samples' submodule, which searches either by pressing enter or clicking the search button. (#110)
- Logout method changed from GET to POST to make it compatible with Django v5.0. (#111)
- Fixed: "Bad Request" notification after adding Libraries or Samples while creating any request and the description is kept empty. (#112)
- Option to select OS under "File Paths" to modify the file paths according to the selection. (#113)
- Feature to add paths from the user's end, via "User Paths" in File Path right-click option. (#117)


24.05.10
========

- Example XLSX file for import index plate pairs is columwise now.
- Description is no longer required for adding libraries and samples in the 'New Request' window. (#106)
- Added (*) to the Description label in 'New Request' window. (#106)
- Set the default value to 1 to create empty records in 'Add Libraries' window. (#106)
- Changed the color of link 'Max page on Intranet' from Golden to White in 'Add Libraries' window. (#106)
- In 'Add Libraries' window, fixed the 'Sequencing Depth' validation error popping up while editing. (#106)
- In 'Add Libraries' window, fixed the 'Size (bp)' column always has a default value of 0 whenever an empty record is created. (#106)
- In 'Add Libraries' window, renamed 'size (bp)' to 'Size (bp)'. (#106)
- Changed the naming format of Benchtop Protocol File in 'Library Preparation' and 'Pooling' to have the 'Request IDs' and 'Pool ID' in front. (#105)
- New Benchtop Protocol File in 'Pooling' with the introduction of 'Smear Analysis' (#107)


24.03.27
========

- Renamed 'Nucleic Acid Type' to 'Input Type', to accommodate the latest type addition ('Cells').
- In 'Invoicing', Download Report, Upload Reports, and View Uploaded Reports buttons are functional again. (#101)
- Standardized date parameter format to "YYYY-MM" in 'Invoicing' and 'Load Flowcells' submodule. (#101)
- While downloading, renamed the Benchtop Protocol File in 'Library Preparation' and 'Pooling' to have the 'Request IDs' and 'Pool ID' respectively. (#102)
- BugFix: Fixed various costs in 'Invoicing' appear as 0. (#103)


24.03.15
========

- Added date-range picker in 'Invoicing' submodule. (#99)
- Fix to PI accounts being unable to access all corresponding media files.
- Allow lengthier indeces' name or prefixes.
- BugFix: "Delivered" status has now a green-colored circle at 'Libraries & Samples' app submodule. (#100)
- Rephrased text in email sent after Electronic Approval.
- Added Seq. Length and Depth to Electronic Approval. Old PDF was not updated (yet) because of reasons.


24.02.20
========

- Added date-range picker in 'Load Flowcells' submodule. (#96)
- Added a library protocol filter, and added pool into search functionality, for 'Libraries & Samples' staff UI. (#95)
- Fixed a misconfiguration with Django that interfered with the URL shared to PIs for Paperless/ Electronic Approval of sequencing requests. (`7a85900`)
- new URL: `/api_user_details` (not really an api endpoint), gives some basic user data to upcoming frontend (VueJS).
- new URL: `/danke` (users are redirected after seq. request approval)
- new nucleic acid and library protocol types for single cell sequencing.
- `put-old-migras` and `sweep` rules are more robust now.


24.01.31
========

Breaking changes:

- Dropped support for Python 3.9 (no more CI tests, which were [broken via dependencies](https://github.com/maxplanck-ie/parkour2/actions/runs/7543943036/job/20536098669#step:8:99)). We're using Python 3.11 since Parkour2 version 0.3.9 anyway.
- Enabled pre-commit hook to run a new linter (prettier).

Non-breaking changes:

- Added a statuses filter and search functionality for 'Libraries & Samples' staff UI. (#93)
- Added support for Python 3.12 (CI tests are passing), consider this experimental.
- Upgraded Python dependencies.
- Hidden Print button from Usage charts, since it was redirecting to a different site. (#90)
- Request model has a new JSONfield, `metapaths`. It's meant to be like filepaths, but editable by users and the strings most probably refer to URLs (e.g. eLabJournal).
- Added a 'Solicit approval via e-mail' context menu option for sequencing requests that belong users with both their own and their PI's email address at same server as the admin (`settings.SERVER_EMAIL`). Such PIs doesn't need an account on the system, the link is open to everyone. That's why we are logging some metadata from the HTTP request.
- Playwright tests for the new frontend, Vue.js for Duties. (#86)
- Added new option "Short + Long" to the Platform field for Duties. (#89)
- Minor cosmetic changes, and a new search bar for Libraries and Samples. (#87)


23.11.22
========

- Updated all dependencies.
- Subfolders were re-arranged. Basically, the old frontend (ExtJS), its tests (playwright), and the Django Project (`./parkour_app`) are now under `./backend`. Meanwhile, there's a new frontend under development, using ViteJS; and it's under `./frontend` subfolder. Also, there's a new Dockerfile, and container, for it.
- A new column (`Pool Paths`) was added to the 'Libraries and Samples' section of the app, to easily find where each sample (or lib) was loaded.
- Staff users will find a new calendar icon that takes them to 'Duties', our first module using the new VueJS framework. Over there, we'll be keeping track of our rotations as to who is responsible of what (e.g. X person from Bioinformatics Facility is in charge of processing the short-read sequence data for ~3 months).


23.11.02
========

Breaking changes:

- `<URL>/api/requests/<id>/get_email/` was renamed to `get_contact_details`, and the JSON Response now includes more data from the user.
- Removed the \[broken\] import and export functionality at IndexPairs. Instead, we have a custom bulk import button now that works exclusively with plate coordinates. This may be a temporal solution until we work out the rough edges with the extension custom import (foreingkeywidget)
- Removed `DJANGO_SETTINGS_MODULE` from `misc/parkour.env`, given that it's implemented as part of the Docker build stages. To be clear, if you don't remove it there, the hardcoded value will overrule over the docker-compose switch that we are using for makefile rules `dev`, etc.
- Breaking changes for backup locations! `./rsnapshot` was moved under `./misc`, so the config files will be there.. that's not much of an issue. Yet, the backups subfolder (or symlink) will need to be adjusted manually.
- `/media_dump` is no longer a symbolic link. ~~We're now actually using it for each update (the docker volume recycling trick we were relying on stopped working in latest docker versions).~~ EDIT: seems like it does work, but we're keeping this change; at least for now.

Non-breaking changes:

- **Updated our core dependency**, Django, to version 4.2 (LTS). The previous LTS release 3.2 reached end of extended support in April. We thank the Django core team that kept releasing security fixes even after.
- New dependency added, navigate to `<URL>/openapi/schema/redoc` or `<URL>/openapi/schema/swagger-ui` to enjoy either ReDoc or Swagger UI over the automagically generated OpenAPI 3.0 schema.
- New dependency added, navigate to `<URL>/schema-viewer` to enjoy it (installed on dev settings only). Remember: use `models` rule if you'd like to have these in static print-friendly PDF docs.
- Added a new Django management command: list_templates
- Added `filepaths` JSONField to Request model. We'd like to track the location of, for example, delivered FASTQ files and QC reports.
- Deprecated and removed bpython. shell_plus now uses ipython. This was to avoid runtime errors while compiling the requirements.txt files, given that greenlet dependency would be pinned under contradicted version numbers (testing.txt has playwright that asks for greenlet v2, meanwhile bpython in dev.txt asked for v3..)
- Email address displayed next to User (its string representation) now skips the email host if it's the same as in EMAIL_HOST settings (parkour.env) and instead displays `<user>@~`.
- Added Phone next to email address for User display (if available).
- Added 'archival' feature to CostUnit(s).
- Renamed rules `import-migras` to `put-old-migras`, `export-migras` to `tar-old-migras`, and `restore-migras` to `put-new-migras`. This is to avoid confusion with `import-pgdb`, where importing means bringing file from prod VM.
- Rule `import-pgdb` now brings migration files (to reproduce database schema) by default (if available).
- The `<URL>/api/samples/<id>` doesn't fail anymore if no `pk` was given.
- Added an EmailField to PrincipalInvestigator. This field is going to be used in the 'paperless approval' feature (see next release.)
- Added new endpoint, `<URL>/api/requests/<id>/get_poolpaths/`, returns a dictionary with records' barcode as keys and pool names as values, to easily find where each sample (or lib) was loaded.


23.09.20
========

- New rule `db-migras`: loads production database snapshot with a proper reset of migration files. See source code and its help message for instructions on how to use it. It is a drop-in replacement to `db` rule when development version moved forward with changes into Django models that are not synchronized (yet) with production deployment that shall always run a version following github releases.
- New 'Duties' model, to keep track in charge of whom are the responsibilities (both dry and wet processing of both short and long read sequencing.); so far it lists all users in database, but it's meant to be used only within the sequencing facility, and bioinformaticians.
- New 'archived' field replaces the old obsolescence functionality that was broken in many if not all models. By default, all archived instances of models are filtered out at the Site Admin panel.
- BUGFIX: Uploaded files appeared and disappeared just by switching sequenced to True.
- BUGFIX: One API endpoint (`/api/samples/?request_id=nnnn`) was giving error 400 to non-staff users.
- Renamed `parkour_app/migrations` to `parkour_app/extras` to avoid confusion with actual migrations. Renamed the corresponding `test.py` in there to `test_migrations.py` accordingly.
- Added user email to mailed traceback when Django encounters any errors. This way we can contact users if they were experiencing a bug.
- Added database from parkour-demo in JSON format under `misc/` subfolder. Integrated all `**/fixtures/*.json` into it.
- Updated fixtures with parkour-demo database, useful to overwrite or further customize such entries.
- Restored old makefile rules to save or load database in json. Do not use them with production data, BarcodeCounter bug is still in place, and it will be reset to 0 every time you use the json format. These rules are only meant to be helpers for the demo data which we prefer to have in JSON so that it's more robust to models' migrations.
- Added `tblib` as a base dependency to have proper traceback when running tests in parallel.
- Improvement: sweep rule won't remove current symlink targets anymore.


23.08.21
========

- BUGFIX: the rule `load-fixtures` was missing the pre-requisite rule `apply-migrations` (#59)
- BUGFIX: password reset was redirecting to a missing success URL (giving a 404 to users right after resetting their passwords, what seemed misleading). We now redirect to login.
- IMPROVEMENT: Django Linear Migrations extension moved from `dev.py` to `base.py` settings. This way we are ready to run `makemigrations` in any deployment (Be it production or development.)


23.08.17
========

**Full commit history**: https://github.com/maxplanck-ie/parkour2/compare/0.3.9...23.08.17

## Important News

- We abandoned semantic versioning, from now on we will use dates. This is displayed on the `login.html`, right above where users input their credentials.

- `parkour.env.sample` has a new environmental variable (`CSRF_TRUSTED_ORIGINS`) that requires manual intervention/ copy to your deployments configuration. This way we are prepared for upcoming Django 4.2

- Ever since our pre-relased 0.3.9 version, some seemingly redundant files corresponding to our frontend were removed. **We did our best to fix any issues in this release**. Yet, if you see a blank page on a fresh installation, please check the browser console (e.g. pressing F12) and [file a new issue](https://github.com/maxplanck-ie/parkour2/issues/new) with the corresponding log message (e.g. pressing F12 and looking for the 'could not load **.js' or 'file not found' error messages.)

## Dependencies

- Updated all python requirements, but keeping on Django 3.2 to avoid an ongoing issue with sequencing depth miscalculation.
- **New CSRF_TRUSTED_ORIGINS option in `misc/parkour.env`**, lists domains were application is deployed. You may use a wildcard to trust all subdomains. Be sure to add it, as in the file we provide: `misc/parkour.env.sample`. This will be mandatory once we update to Django 4.2
- The docker image is now using Debian Bullseye as base, to match [playwright system requirements](https://playwright.dev/python/docs/intro#system-requirements).

## Bugfix

- Failed sequencing are now skipped from invoice XLS report. In the past staff users (sequencign team) needed to go request by request un-checking the 'sequenced' status on each.

## Testing

- **new rules: coverage-html coverage-xml**, run pytest with code coverage report(s).
- **new rule: playwright**, to run end-to-end tests (frontend), for now 2 test were implemented.
- The old test rule is now renamed as **djtest**, and it only runs the django unittests (functional + integration).
- added django-linear-migrations extension, to ease up fixing merge conflicts if we were to change models on different git branches.
- added django-migration-linter with a **new rule**: lint-migras. This is now part of the **test rule** too, even though it's failing for 25 out of 38 migrations (see: [incompatibilities](https://github.com/3YOURMIND/django-migration-linter/blob/main/docs/incompatibilities.md) for details, we have plenty of altering columns and a couple of missing default values on DB schema..)
- Removed old debugging strategy of attaching term to docker container to work with PDB. It was too clunky, and we've been using werkzeug traceback interpreter anywayz.

## Improvements

- New permission for users: 'Access as PI', grants them the ability to see all requests shared under their PrincipalInvestigator, whichever that is.
- **new rule: reload-code**, sends the hung-up signal to green unicorn, gracefully reloading the wsgi config and the app code (details [here](https://docs.gunicorn.org/en/latest/signals.html#reload-the-configuration)) (note: development deployments run on werkzeug and auto-reload code via the docker bind mounts anyway!)
- Fixtures (JSON) are in long format now, and a new django-admin custom command `save_initial_data` is available to share some of our data to other research facilities. The good old `load_initial_data` is there too.
- Backup cronjobs are more separated in time now, to avoid [a known issue](https://serverfault.com/a/221646) with `rsnapshot`.
- rule `models` now generates 3 PDF files, one is a simple A4 sheet for quick preview, and the other two are for printing posters in A1 size using multiple sheets in either A4 or A3 sizes.
- Support for developers working on Windows is better now. Feel free to open an issue if you face further difficulties.

## Changes

- Submission of sample and libraries updated, we are hardcoding values for columns that are now hidden in frontend (e.g. concentration_method and RQN). Like always, custom parameters and its values can be passed in the free-text form inside Description or using file attachments to each request.


0.3.9
=====

**Full Changelog**: https://github.com/maxplanck-ie/parkour2/compare/0.3.8...0.3.9

- **Removed some redundant static files**[^1]. In case of any errors while updating UI or doing new deployments, developers are advised to go grab these from the previous release zip file.
- Updated dependencies
- Dropped support for Python 3.8 that reached end of life
- Upgraded to python 3.11, while maintaining support for 3.10 and 3.9 in our CI builds
- Moving away from pytz to the new lib under datetime module
- Tests now check for missing migrations. And they run in parallel
- Doubled the number of green unicorn workers
- Log messages are enriched now. Also, added delay option so that file opening is deferred until the first call to emit().
- Development deployments now have PYTHONDEVMODE enabled (e.g. expect to see warnings from underlying core dependencies, e.g. mixing django 4.2 with python 3.9)
- Updated link to readthedocs to our current wiki here on GitHub
- Added a visible link to MAX intranet so that users can see all documentation from the Deep Sequencing Facility when submitting new requests
- From now own, user request only accept Sequencing Depth values >= 10M. See our internal announcement for further details[^2].

---

[^1]: A new UI, with a modern JS framework, is in the works...

[^2]: Before, we only recommended 10 million reads per sample as a minimum, but did not restrict entries in Parkour. Background is that we use large scale analyzers to sequence samples. For technical reasons, the lower the sequencing depth per sample, the more difficult it is to accurately reach the sequencing depth ordered. Hence, quite some outliers will be produced. Please note: The overall read quality is not affected by shallow sequencing. Most of our requests will be unaffected by this change, since a transcriptome or genome typically requires a much deeper sequencing per sample (30M, 50M etc.). - Users that used sequencing depth below 10M on the NovaSeq, we kindly ask you to try this new system to hopefully avoid discussions on differences in reads requested and reads delivered ("I ordered 3M reads but got only 0.7"). It can still happen that sequencing depth is off. As usual, we will investigate and re-sequence if needed. - Miseq Users: we understand that this new regulation is not helpful for MiSeq requests. The MiSeq is hardly in use, and we ask you to use the comment field in Parkour to additionally specify depth per sample. Thanks for your comprehension.

