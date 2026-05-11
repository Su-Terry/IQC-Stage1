"""
Database models and connection utilities for the Alpha Factory system.
"""
from datetime import datetime
from enum import Enum
from typing import Optional
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Enum as SQLEnum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os

Base = declarative_base()


class AlphaStatus(Enum):
    """Alpha processing status enumeration."""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    APPROVED = "APPROVED"
    FAILED = "FAILED"
    REJECTED = "REJECTED"


class Alpha(Base):
    """Alpha model for storing generated formulas and their performance metrics."""
    __tablename__ = 'alphas'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    expression = Column(String, nullable=False, index=True)
    fitness = Column(Float, nullable=True)
    sharpe = Column(Float, nullable=True)
    turnover = Column(Float, nullable=True)
    margin = Column(Float, nullable=True)
    status = Column(SQLEnum(AlphaStatus), default=AlphaStatus.PENDING, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self) -> str:
        return f"<Alpha(id={self.id}, expression='{self.expression[:50]}...', status={self.status.value})>"


class DatabaseManager:
    """Database connection and session management."""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = os.getenv('DATABASE_PATH', '/app/data/alpha_results.db')
        
        self.db_path = db_path
        self.engine = create_engine(f'sqlite:///{db_path}', echo=False)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine, expire_on_commit=False)
        
    def create_tables(self):
        """Create all database tables."""
        Base.metadata.create_all(bind=self.engine)
        
    def get_session(self):
        """Get a database session."""
        return self.SessionLocal()
        
    def close(self):
        """Close the database connection."""
        self.engine.dispose()


# Global database instance
db_manager = DatabaseManager()


def init_database():
    """Initialize the database and create tables."""
    db_manager.create_tables()


def get_db_session():
    """Get a database session context manager."""
    session = db_manager.get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()