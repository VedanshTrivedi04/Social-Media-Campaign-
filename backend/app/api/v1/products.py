from app.api.v1.child_crud import build_child_router
from app.models import Product
from app.schemas.api.brands import ProductCreate, ProductResponse, ProductUpdate

router = build_child_router(
    model=Product,
    plural="products",
    singular="product",
    create_schema=ProductCreate,
    update_schema=ProductUpdate,
    response_schema=ProductResponse,
    clearable=frozenset({"price_inr", "offer", "landing_url"}),
)
