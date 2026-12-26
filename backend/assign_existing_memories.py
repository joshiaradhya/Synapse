from sqlalchemy import select, update

from backend.app.database import SessionLocal
from backend.app.models.user import User
from backend.app.models.memory import Memory


db = SessionLocal()

try:
    dev_user = db.scalar(
        select(User).where(
            User.email == "dev@synapse.local"
        )
    )

    if not dev_user:
        raise ValueError("Development user not found")

    statement = (
        update(Memory)
        .where(Memory.user_id == None)
        .values(user_id=dev_user.id)
    )

    result = db.execute(statement)

    db.commit()

    print("Memories assigned:", result.rowcount)
    print("Assigned to user:", dev_user.email)

except Exception:
    db.rollback()
    raise

finally:
    db.close()