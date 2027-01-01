"""AH-M01 Domain Rating (DR) and URL Rating (UR)."""

from modules.module_02_backlinks.dr_ur.routes import router as dr_ur_router
from modules.module_02_backlinks.dr_ur.service import (
    get_domain_url_rating_service,
    reset_domain_url_rating_service,
)

__all__ = ["dr_ur_router", "get_domain_url_rating_service", "reset_domain_url_rating_service"]
