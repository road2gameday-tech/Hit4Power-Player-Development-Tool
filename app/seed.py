from sqlalchemy.orm import Session
from .models import Instructor
from .utils import hash_password, get_env

def ensure_default_instructor(db: Session):
    email = get_env("DEFAULT_INSTRUCTOR_EMAIL", "coach@hit4power.com")
    passwd = get_env("DEFAULT_INSTRUCTOR_PASSWORD", "demo123")
    inst = db.query(Instructor).filter(Instructor.email == email).first()
    if not inst:
        inst = Instructor(email=email, name="Head Coach", password_hash=hash_password(passwd))
        db.add(inst)
        db.commit()
