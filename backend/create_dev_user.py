from sqlalchemy import select

from backend.app.database import SessionLocal
from backend.app.models.user import User


db = SessionLocal()

try:
    existing_user = db.scalar(
        select(User).where(
            User.email == "dev@synapse.local"
        )
    )

    if existing_user:
        print("Development user already exists:", existing_user.id)

    else:
        dev_user = User(
            email="dev@synapse.local",
            password_hash="TEMPORARY_NOT_A_REAL_PASSWORD"
        )

        db.add(dev_user)
        db.commit()
        db.refresh(dev_user)

        print("Development user created:", dev_user.id)

finally:
    db.close()