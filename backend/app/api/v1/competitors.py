from app.api.v1.child_crud import build_child_router
from app.models import Competitor
from app.schemas.api.brands import CompetitorCreate, CompetitorResponse, CompetitorUpdate

router = build_child_router(
    model=Competitor,
    plural="competitors",
    singular="competitor",
    create_schema=CompetitorCreate,
    update_schema=CompetitorUpdate,
    response_schema=CompetitorResponse,
    clearable=frozenset({"url"}),
)
