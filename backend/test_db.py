from backend.app.database import engine
from backend.app.models.base import Base

from backend.app.models.memory import Memory


Base.metadata.create_all(bind=engine)

print("Database tables created successfully!")