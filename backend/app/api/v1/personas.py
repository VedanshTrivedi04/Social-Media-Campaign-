from app.api.v1.child_crud import build_child_router
from app.models import Persona
from app.schemas.api.brands import PersonaCreate, PersonaResponse, PersonaUpdate

router = build_child_router(
    model=Persona,
    plural="personas",
    singular="persona",
    create_schema=PersonaCreate,
    update_schema=PersonaUpdate,
    response_schema=PersonaResponse,
    clearable=frozenset({"age_min", "age_max", "gender", "income_band"}),
)
