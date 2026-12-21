import asyncio
import json
import sys
from pathlib import Path

# Ensure `backend/` is on sys.path whether run as `python scripts/seed.py` or from repo root.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.auth import hash_password
from app.config import PROJECT_ROOT
from app.database import AsyncSessionLocal, Base, engine
from app.models import Dish, Restaurant, User

DATA_DIR = PROJECT_ROOT / "data"

TEST_USERS = [
    {
        "email": "veg@twiggy.dev",
        "password": "password123",
        "name": "Aarav (Veg)",
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 600,
        "address_lat": 12.9716,
        "address_lng": 77.5946,
    },
    {
        "email": "jain@twiggy.dev",
        "password": "password123",
        "name": "Diya (Jain)",
        "diet": "jain",
        "allergens": ["gluten"],
        "city": "Mumbai",
        "budget": 500,
        "address_lat": 19.0760,
        "address_lng": 72.8777,
    },
    {
        "email": "nonveg@twiggy.dev",
        "password": "password123",
        "name": "Rohan (Non-Veg)",
        "diet": "nonveg",
        "allergens": [],
        "city": "Delhi",
        "budget": 800,
        "address_lat": 28.6139,
        "address_lng": 77.2090,
    },
]


async def create_tables() -> None:
    """Create all database tables defined on Base.metadata."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def seed_restaurants() -> int:
    """Load restaurants from data/restaurants.json if not already present."""
    raw = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    async with AsyncSessionLocal() as session:
        existing_ids = set((await session.execute(select(Restaurant.id))).scalars().all())
        to_insert = [Restaurant(**item) for item in raw if item["id"] not in existing_ids]
        if to_insert:
            session.add_all(to_insert)
            await session.commit()
        return len(to_insert)


async def seed_dishes() -> int:
    """Load dishes from data/dishes.json if not already present."""
    raw = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    async with AsyncSessionLocal() as session:
        existing_ids = set((await session.execute(select(Dish.id))).scalars().all())
        to_insert = [Dish(**item) for item in raw if item["id"] not in existing_ids]
        if to_insert:
            session.add_all(to_insert)
            await session.commit()
        return len(to_insert)


async def seed_test_users() -> int:
    """Create default test users if they do not already exist."""
    async with AsyncSessionLocal() as session:
        existing_emails = set((await session.execute(select(User.email))).scalars().all())
        to_insert = []
        for u in TEST_USERS:
            if u["email"] in existing_emails:
                continue
            to_insert.append(
                User(
                    email=u["email"],
                    hashed_password=hash_password(u["password"]),
                    name=u["name"],
                    diet=u["diet"],
                    allergens=u["allergens"],
                    city=u["city"],
                    budget=u["budget"],
                    address_lat=u["address_lat"],
                    address_lng=u["address_lng"],
                    is_eval=False,
                )
            )
        if to_insert:
            session.add_all(to_insert)
            await session.commit()
        return len(to_insert)


async def main() -> None:
    await create_tables()
    r_count = await seed_restaurants()
    d_count = await seed_dishes()
    u_count = await seed_test_users()
    print(f"Seed complete: +{r_count} restaurants, +{d_count} dishes, +{u_count} test users.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
