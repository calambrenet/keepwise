# Decision log

Decisions that affect more than one change, the product, or how we work. Implementation details of a single change stay in its OpenSpec `design.md`.

- Product decisions D-01–D-23 live in the foundational document (`private-docs/Keepwise-documento-fundacional.md`, §20). This log continues from D-24.
- Add a row when a decision is taken; never edit past rows. To change a decision, add a new row and mark the old one as superseded (`Superseded by D-xx`).
- Link the OpenSpec change where it is detailed, if any.

| ID | Date | Decision | Reason | Change |
|---|---|---|---|---|
| D-24 | 2026-10-30 | Code, identifiers, commits and technical docs in English. UI translatable with Django i18n: Spanish (default) and English. | Open source audience; Spanish-speaking first market. | `project-foundation` |
| D-25 | 2026-10-30 | One organization per installation; company settings in the `Organization` singleton. No multi-tenancy for now. | Matches on-premise and dedicated hosting; avoids tenant isolation work. | `users-teams-organization` |
| D-26 | 2026-10-30 | Background tasks with Celery + Redis. | Mature, retries and monitoring; Redis also usable as cache. | — (plan step 15) |
| D-27 | 2026-10-30 | Settings split in `keepwise/settings/{base,development,production}.py`, configuration from environment variables with `os.environ` (no django-environ). | Auditable production profile; no extra dependency. | `project-foundation` |
| D-28 | 2026-10-30 | Tests with pytest + pytest-django, lint/format with ruff. No CI until the repository has a remote. | Standard tooling; nowhere to run CI yet. | `project-foundation` |
| D-29 | 2026-10-30 | `private-docs/` is not versioned. | Internal business documents; the repository will become open source. | `project-foundation` |
| D-30 | 2026-10-31 | Custom user model with email login (case-insensitive, no username). `User.role` (`admin`, `member`) is the only source for KeepWise authorization; `is_staff`/`is_superuser` are left to Django tooling. | User model can only be swapped before the first migration; one clear authorization field. | `users-teams-organization` |
| D-31 | 2026-10-31 | Own management panel with Django templates + Tailwind CSS v4 (standalone CLI, no Node) + htmx. Assets served locally, no CDN or external fonts. The Django admin is removed. | Product UI under our control; works on networks without internet (sovereign tier). | `panel-foundation` |
| D-32 | 2026-10-31 | Panel authentication with Django's built-in auth views. Adopt django-allauth when MFA or SSO is needed. | No dependency while only password login is required; allauth sits on the same user model. | `panel-foundation` |
| D-33 | 2026-10-31 | No public sign-up: administrators create users, who receive an email link to set their password. Users are deactivated, never deleted. | Company tool; keeps history and future audit references intact. | `panel-foundation` |
| D-34 | 2026-10-31 | Project roles `lead` and `member`. Only users (not teams) are project members. Administrators manage clients, projects and memberships; every user sees their own projects read-only. Projects a user can't see return 404. | Simple permission model for step 6; doesn't reveal what exists. | `clients-projects-memberships` |
| D-35 | 2026-10-31 | Projects are identified as `client-slug/project-slug`; slugs are immutable after creation. Clients and projects are deactivated, not deleted. | MCP calls and generated `AGENTS.md` files reference projects by slug. | `clients-projects-memberships` |
| D-36 | 2026-10-31 | Repositories are matched by a normalized remote key (host + path, lowercase), unique across the installation. | Lets hooks and captures find the project from any form of the remote URL. | `clients-projects-memberships` |
| D-37 | 2026-10-31 | Cross-change decisions are recorded in `docs/decisions.md`; per-change details stay in OpenSpec. | One place to see what was decided; OpenSpec explains how. | — |
| D-38 | 2026-10-31 | Panel design system: semantic color tokens (CSS variables, indigo accent) with light/dark values; theme option System/Light/Dark stored in the browser (`localStorage`), System by default; IBM Plex Sans self-hosted (OFL); inline Lucide icons vendored as template partials (ISC); `<details>` menus; shared form field template via `FORM_RENDERER`; server-side validation (`novalidate`). New screens use the tokens and component classes, never raw palette colors. | Modern, consistent UI that works offline and in both themes without libraries. | `panel-visual-refresh` |
