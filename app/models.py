from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base

AGE_GROUPS = ["7-9", "10-12", "13-15", "16-18", "18+"]

class Instructor(Base):
    __tablename__ = "instructors"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, default="Coach")
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)

    stars = relationship("Star", back_populates="instructor")

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, index=True)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    email = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    age_group = Column(String, nullable=False)
    login_code = Column(String, index=True, unique=True, nullable=False)
    photo_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    metrics = relationship("PlayerMetric", back_populates="player", cascade="all, delete-orphan")
    notes = relationship("Note", back_populates="player", cascade="all, delete-orphan")
    assignments = relationship("PlayerDrill", back_populates="player", cascade="all, delete-orphan")
    stars = relationship("Star", back_populates="player")

    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

class PlayerMetric(Base):
    __tablename__ = "player_metrics"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"))
    date = Column(DateTime, default=datetime.utcnow)
    exit_velocity = Column(Float, default=0.0)
    spin_rate = Column(Float, default=0.0)
    launch_angle = Column(Float, default=0.0)

    player = relationship("Player", back_populates="metrics")

class Note(Base):
    __tablename__ = "notes"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"))
    instructor_id = Column(Integer, ForeignKey("instructors.id"))
    content = Column(Text, nullable=False)
    shared_with_player = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    player = relationship("Player", back_populates="notes")
    instructor = relationship("Instructor")

class Drill(Base):
    __tablename__ = "drills"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, default="")
    video_url = Column(String, nullable=True)
    file_path = Column(String, nullable=True)  # stored under static/drills
    created_at = Column(DateTime, default=datetime.utcnow)

class PlayerDrill(Base):
    __tablename__ = "player_drills"
    id = Column(Integer, primary_key=True, index=True)
    player_id = Column(Integer, ForeignKey("players.id"))
    drill_id = Column(Integer, ForeignKey("drills.id"))
    assigned_at = Column(DateTime, default=datetime.utcnow)

    player = relationship("Player", back_populates="assignments")
    drill = relationship("Drill")

    __table_args__ = (UniqueConstraint("player_id", "drill_id", name="uc_player_drill_unique"),)

class Star(Base):
    __tablename__ = "stars"
    id = Column(Integer, primary_key=True, index=True)
    instructor_id = Column(Integer, ForeignKey("instructors.id"))
    player_id = Column(Integer, ForeignKey("players.id"))

    instructor = relationship("Instructor", back_populates="stars")
    player = relationship("Player", back_populates="stars")

    __table_args__ = (UniqueConstraint("instructor_id", "player_id", name="uc_star_unique"),)
