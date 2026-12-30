"""Personal Keyword Difficulty persistence wrappers."""
from modules.module_01_keyword_research.shared_services.repository import get_module_repository


def repository():
    return get_module_repository()
