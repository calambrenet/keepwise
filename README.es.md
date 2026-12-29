# KeepWise

[English](README.md) | **Español**

[![CI](https://github.com/calambrenet/keepwise/actions/workflows/ci.yml/badge.svg)](https://github.com/calambrenet/keepwise/actions/workflows/ci.yml)
[![Licencia: AGPL v3](https://img.shields.io/badge/licencia-AGPL--3.0-blue.svg)](LICENSE)

KeepWise es una capa de contexto autoalojada para agentes de IA: la memoria de la empresa, accesible desde tus herramientas. Reúne las reglas y decisiones de cada proyecto en un solo lugar y las ofrece a agentes como Claude Code, opencode y Claude Desktop mediante el [Model Context Protocol](https://modelcontextprotocol.io) (MCP), con permisos por usuario y registro de auditoría.

> **Estado: desarrollo inicial.** Todavía no hay versiones publicadas, y los modelos de datos y las API pueden cambiar sin previo aviso.

## Qué funciona hoy

- **Panel web** en español e inglés para gestionar usuarios, equipos, clientes, proyectos y repositorios.
- **Reglas y decisiones** con aprobación, historial y sustitución. Las reglas se aplican a la empresa, a un cliente o a un proyecto.
- **Servidor MCP** en `/mcp`:
  - Herramientas: `list_projects`, `project_context` y `search`.
  - Prompt: `work_on_project`.
  - Plantilla de recurso: `keepwise://projects/{client}/{project}/context`.
- **Instrucciones para agentes**: un bloque por proyecto, listo para pegar en el `AGENTS.md` de un repositorio.
- **Tokens de acceso personales** con permiso de lectura o escritura, caducidad y revocación.
- **Registro de auditoría** de escrituras, llamadas MCP y eventos de seguridad, sin guardar su contenido.
- **Búsqueda de documentos** mediante una instancia independiente de [Onyx](https://github.com/onyx-dot-app/onyx). Todo lo demás funciona sin ella.

Previsto: herramientas MCP de escritura, memoria de sesiones, API REST y OAuth.

## Primeros pasos

Necesitas Docker con Docker Compose.

```sh
git clone https://github.com/calambrenet/keepwise.git
cd keepwise
cp .env.example .env    # después, define SECRET_KEY y POSTGRES_PASSWORD
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

Abre <http://localhost:8000> e inicia sesión con el administrador que acabas de crear.

Esta instalación es para desarrollo. En producción, usa el perfil `keepwise.settings.production` detrás de un proxy HTTPS.

### Conectar un agente

1. Crea un token de acceso personal en el panel.
2. Abre la página de conexión de agentes (`/connect/`) y copia la configuración de tu cliente.
3. En la página de contexto de un proyecto, copia las instrucciones para agentes en el `AGENTS.md` de tu repositorio.

### Búsqueda de documentos

Define `ONYX_URL` y `ONYX_API_KEY` en `.env`, reinicia el servicio `web` y vincula en el panel los conjuntos de documentos de Onyx a tus clientes y proyectos. Para comprobar la conexión:

```sh
docker compose exec web python manage.py check_search_engine --help
```

## Tecnologías

Python 3.13, Django 6.1, FastMCP, PostgreSQL 17, Tailwind CSS y htmx. No hace falta Node.js.

## Colaborar

Las contribuciones se hacen mediante pull requests: consulta [CONTRIBUTING.md](CONTRIBUTING.md). Quien las envíe debe aceptar el [acuerdo de licencia para colaboradores (CLA)](CLA.md). Las decisiones de diseño están en [docs/decisions.md](docs/decisions.md). Comunica las vulnerabilidades en privado, como se explica en [SECURITY.md](SECURITY.md). Estos documentos, las issues y los pull requests están en inglés.

## Licencia

[GNU Affero General Public License v3.0](LICENSE). Si ofreces una versión modificada como servicio en red, debes facilitar su código fuente a quienes lo usen.

Los recursos de terceros incluidos conservan sus propias licencias: [IBM Plex Sans](apps/panel/static/panel/fonts/OFL.txt) (OFL), [iconos Lucide](apps/panel/templates/panel/icons/LICENSE.txt) (ISC) y [htmx](https://github.com/bigskysoftware/htmx/blob/master/LICENSE) (0BSD).
