# models.py
from sqlalchemy import Column, Integer, String, Float
from .database import Base
from pydantic import BaseModel, EmailStr
from typing import Optional, List

# --- SQLAlchemy model for holdings ---
class Holding(Base):
    __tablename__ = "holdings"

    id = Column(Integer, primary_key=True, index=True)
    fundName = Column(String, index=True)
    nav = Column(Float, nullable=True)
    units = Column(Float, nullable=False)
    category = Column(String, default="Others")


# --- Pydantic models for user auth ---
class UserSignup(BaseModel):
    name: str
    email: EmailStr
    password: str
    confirmPassword: str
    phone: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class ForgotPassword(BaseModel):
    email: EmailStr

class ResetPassword(BaseModel):
    email: EmailStr
    otp: str
    new_password: str

class ChartData(BaseModel):
    debt: float
    equity: float
    hybrid: float
    others: float

class TopHolding(BaseModel):
    fundName: str
    percentage: float
    currentValue: float

class DashboardData(BaseModel):
    chartData: ChartData
    topHoldings: List[TopHolding]
    totalPortfolioValue: float
