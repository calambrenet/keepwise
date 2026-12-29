# KeepWise

**English** | [Español](README.es.md)

[![CI](https://github.com/calambrenet/keepwise/actions/workflows/ci.yml/badge.svg)](https://github.com/calambrenet/keepwise/actions/workflows/ci.yml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)

KeepWise is a self-hosted context layer for AI agents: company memory that your tools can read. It keeps each project's rules and decisions in one place and serves them to agents such as Claude Code, opencode and Claude Desktop over the [Model Context Protocol](https://modelcontextprotocol.io) (MCP), with per-user permissions and an audit log.

> **Status: early development.** There are no releases yet, and data models and APIs can change without notice.

## What works today

- **Web panel** in Spanish and English to manage users, teams, clients, projects and repositories.
- **Rules and decisions** with approval, history and replacement. Rules apply to the company, a client or a project.
- **MCP server** at `/mcp`:
  - Tools: `list_projects`, `project_context` and `search`.
  - Prompt: `work_on_project`.
  - Resource template: `keepwise://projects/{client}/{project}/context`.
- **Agent instructions**: a block for each project, ready to paste into a repository's `AGENTS.md`.
- **Personal access tokens** with read or write scope, expiry and revocation.
- **Audit log** of writes, MCP calls and security events, without their content.
- **Document search** through a separate [Onyx](https://github.com/onyx-dot-app/onyx) instance. Everything else works without it.

Planned: MCP write tools, session memory, a REST API and OAuth.

## Quick start

You need Docker with Docker Compose.

```sh
git clone https://github.com/calambrenet/keepwise.git
cd keepwise
cp .env.example .env    # then set SECRET_KEY and POSTGRES_PASSWORD
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

Open <http://localhost:8000> and sign in with the administrator you just created.

This setup is for development. For production, use the `keepwise.settings.production` profile behind an HTTPS proxy.

### Connect an agent

1. In the panel, create a personal access token.
2. Open **Connect an agent** (`/connect/`) and copy the configuration for your client.
3. In a project's context page, copy the agent instructions into your repository's `AGENTS.md`.

### Document search

Set `ONYX_URL` and `ONYX_API_KEY` in `.env`, restart the `web` service, and link the Onyx document sets to your clients and projects in the panel. To check the connection:

```sh
docker compose exec web python manage.py check_search_engine --help
```

## Stack

Python 3.13, Django 6.1, FastMCP, PostgreSQL 17, Tailwind CSS and htmx. No Node.js is needed.

## Contributing

Contributions go through pull requests: see [CONTRIBUTING.md](CONTRIBUTING.md). Authors must accept the [Contributor License Agreement](CLA.md). Design decisions are recorded in [docs/decisions.md](docs/decisions.md). Report vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

## License

[GNU Affero General Public License v3.0](LICENSE). If you run a modified version as a network service, you must offer its source code to its users.

Bundled third-party assets keep their own licenses: [IBM Plex Sans](apps/panel/static/panel/fonts/OFL.txt) (OFL), [Lucide icons](apps/panel/templates/panel/icons/LICENSE.txt) (ISC) and [htmx](https://github.com/bigskysoftware/htmx/blob/master/LICENSE) (0BSD).
