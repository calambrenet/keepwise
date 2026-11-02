from django.core.management.base import BaseCommand, CommandError

from apps.projects.models import Project
from apps.search.engine import EngineError, get_engine
from apps.search.services import effective_collections


class Command(BaseCommand):
    help = "Check the search engine and optionally run a project-scoped search."

    def add_arguments(self, parser):
        parser.add_argument(
            "--project", help="Project identifier in client/project form."
        )
        parser.add_argument("--query", help="Query to run against the project sources.")

    def handle(self, *args, **options):
        project_id = options["project"]
        query = options["query"]
        if bool(project_id) != bool(query):
            raise CommandError("--project and --query must be used together.")

        engine = get_engine()
        try:
            if not engine.check():
                raise EngineError("The search engine did not pass its health check.")
            collections = engine.list_collections()
        except EngineError as error:
            raise CommandError(str(error)) from error

        self.stdout.write(self.style.SUCCESS("Search engine is reachable."))
        self.stdout.write("Collections:")
        for collection in collections:
            self.stdout.write(f"- {collection}")
        if not collections:
            self.stdout.write("- None")

        if not project_id:
            return

        try:
            project = Project.objects.get_by_full_slug(project_id)
        except (Project.DoesNotExist, ValueError):
            raise CommandError(f"Project '{project_id}' was not found.") from None

        project_collections = effective_collections(project)
        self.stdout.write(f"Project: {project.full_slug}")
        if not project_collections:
            self.stdout.write("No document sets are linked to this project.")
            return

        try:
            response = engine.search(query, project_collections, limit=10)
        except EngineError as error:
            raise CommandError(str(error)) from error
        if not response.available:
            raise CommandError("Project search is unavailable.")

        self.stdout.write("Result titles:")
        for result in response.results:
            self.stdout.write(f"- {result.title}")
        if not response.results:
            self.stdout.write("- None")
