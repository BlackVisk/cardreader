import os
import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Text, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session

DATABASE_URL = "sqlite:///pokemon_inventory.sqlite"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

# Enable WAL mode for SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Profile(Base):
    __tablename__ = "profiles"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    created_at = Column(String, default=lambda: datetime.datetime.utcnow().isoformat())

class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True, index=True)
    profile_id = Column(Integer, index=True)
    name = Column(String)
    number = Column(String)
    set_name = Column(String)
    rarity = Column(String)
    quantity = Column(Integer, default=1)
    estimated_grade = Column(String)
    grade_score = Column(Float)
    price_low = Column(Float)
    price_mid = Column(Float)
    price_high = Column(Float)
    price_last_checked = Column(String)
    pricing_tiers = Column(Text)  # JSON blob
    image_path = Column(String)
    image_hash = Column(String)
    card_api_id = Column(String)
    ref_image_url = Column(String)
    created_at = Column(String, default=lambda: datetime.datetime.utcnow().isoformat())
    updated_at = Column(String, default=lambda: datetime.datetime.utcnow().isoformat(), onupdate=lambda: datetime.datetime.utcnow().isoformat())
    raw_price_payload = Column(Text)

class CardIndex(Base):
    __tablename__ = "card_index"
    card_id = Column(String, primary_key=True, index=True)
    name = Column(String)
    number = Column(String)
    set_id = Column(String)
    set_name = Column(String)
    image_url = Column(String)
    image_hash = Column(String) # dhash
    ahash = Column(String)
    phash = Column(String)
    added_at = Column(String, default=lambda: datetime.datetime.utcnow().isoformat())

class ValuationSnapshot(Base):
    __tablename__ = "valuation_snapshots"
    id = Column(Integer, primary_key=True, index=True)
    profile_id = Column(Integer, index=True)
    taken_at = Column(String, default=lambda: datetime.datetime.utcnow().isoformat())
    total_low = Column(Float)
    total_mid = Column(Float)
    total_high = Column(Float)
    notes = Column(Text)

def init_db():
    # Create the captures directory if it doesn't exist
    if not os.path.exists("captures"):
        os.makedirs("captures")

    Base.metadata.create_all(bind=engine)
    db: Session = SessionLocal()
    # Create a default profile if none exist
    if db.query(Profile).count() == 0:
        default_profile = Profile(name="Default")
        db.add(default_profile)
        db.commit()
    db.close()
