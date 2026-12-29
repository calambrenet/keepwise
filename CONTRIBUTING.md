# Contributing to KeepWise

Thanks for your interest. By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

- **Bugs and ideas:** open an issue. Search the existing ones first.
- **Larger changes:** agree on the approach in an issue before writing code, so your work is not wasted.
- **Vulnerabilities:** never open a public issue. Follow [SECURITY.md](SECURITY.md).

## Pull requests

Nobody pushes contributions directly to `main`. The maintainer, [@calambrenet](https://github.com/calambrenet), reviews and merges every pull request.

1. Fork the repository and create a branch from `main`.
2. Set up the project with the [quick start](README.md#quick-start).
3. Make one focused change, with tests.
4. Run the checks:

   ```sh
   docker compose exec web ruff check .
   docker compose exec web ruff format --check .
   docker compose exec web pytest
   ```

5. Open a pull request against `main`. CI must pass before it can be merged.

## Conventions

- Code, comments, commits and documentation are in English.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), for example `feat(users): add email login`.
- Text shown to users must be translatable, with Spanish and English translations. Run `makemessages -l es -l en` and `compilemessages` through `manage.py`.
- Authorization goes through `apps.access`, and audit events through `apps.audit.services.record()`. Never log content, queries, passwords or tokens.
- Read [docs/decisions.md](docs/decisions.md) before changing the design. Discuss new dependencies in an issue first.
- Never commit `.env` or real credentials.

## License

KeepWise is published under the [AGPL-3.0 license](LICENSE). Before a pull request can be merged, its author must accept the [Contributor License Agreement](CLA.md) by ticking the box in the pull request description.

You keep the copyright of your work. The agreement lets HappyAndroids Software Labs S.L. distribute it under the AGPL-3.0 and also under other licenses, including commercial ones.
