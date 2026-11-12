import logging

from apps.access.policy import require, visible_projects
from apps.search.engine import EngineError, SearchResponse, get_engine

logger = logging.getLogger(__name__)


def effective_collections(project):
    return list(
        dict.fromkeys([*project.client.search_collections, *project.search_collections])
    )


def search_project(user, project, query, limit=10):
    require(user, "project.view", project)
    collections = effective_collections(project)
    if not collections:
        return SearchResponse(results=[], available=True)

    try:
        return get_engine().search(query, collections, limit)
    except EngineError:
        logger.warning("Search engine unavailable for project search.")
        return SearchResponse(results=[], available=False)


def search_visible_projects(user, query, limit=10):
    collections = dict.fromkeys(
        collection
        for project in visible_projects(user).select_related("client")
        for collection in effective_collections(project)
    )
    if not collections:
        return SearchResponse(results=[], available=True)

    try:
        return get_engine().search(query, list(collections), limit)
    except EngineError:
        logger.warning("Search engine unavailable for cross-project search.")
        return SearchResponse(results=[], available=False)
