from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime
import random
import string
import sqlite3
from passlib.context import CryptContext
import smtplib
from email.mime.text import MIMEText

# ------------------- DATABASE SETUP -------------------
SQLALCHEMY_DATABASE_URL = "sqlite:///./portfolio.db"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

USER_DB = "./users.db"
DATABASE = "portfolio.db"

def get_user_db():
    conn = sqlite3.connect(USER_DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_user_db():
    conn = get_user_db()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            phone TEXT,
            otp TEXT,
            otp_generated_at TEXT
        )
    """)
    conn.commit()
    conn.close()

# ✅ Initialize user DB
init_user_db()

# ✅ SQLite connection for holdings and nav_list
def get_portfolio_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

# ------------------- FASTAPI APP -------------------
app = FastAPI()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

origins = ["http://localhost:4200", "http://127.0.0.1:4200"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------- SQLALCHEMY MODEL -------------------
class Holding(Base):
    __tablename__ = "holdings"
    id = Column(Integer, primary_key=True, index=True)
    userId = Column(Integer, default=1)
    mfName = Column(String, index=True)
    navName = Column(String, nullable=True)
    fundType = Column(String, default="Others")
    units = Column(Float, nullable=False)
    latestValue = Column(Float, default=0.0)

Base.metadata.create_all(bind=engine)

# ------------------- PYDANTIC MODELS -------------------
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

class AddHoldingBase(BaseModel):
    userId: int
    mfName: str
    fundType: str
    navName: str
    units: float
    latestValue: float

class AddHolding(AddHoldingBase):
    id: int

class NavList(BaseModel):
    sdId: str
    mfName: str
    fundType: str
    navName: str
    latestValue: float   

# ------------------- HELPER FUNCTIONS -------------------
def generate_otp(length=6):
    return ''.join(random.choices(string.digits, k=length))

def send_otp_email(to_email: str, otp: str):
    sender_email = "vaibhavimahurkar@gmail.com"
    sender_password = "hfaz eulb qodu gdgy"  # ⚠️ Move to ENV in production
    msg = MIMEText(f"Your OTP for password reset is: {otp}")
    msg['Subject'] = "OTP Verification"
    msg['From'] = sender_email
    msg['To'] = to_email

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender_email, sender_password)
            server.send_message(msg)
        print("✅ Email sent successfully")
    except Exception as e:
        print("❌ Error sending email:", e)

# ------------------- API ROUTES -------------------
@app.get("/")
def home():
    return {"message": "🚀 FastAPI is running!"}

# ✅ SIGNUP
@app.post("/signup")
def signup(user: UserSignup):
    if user.password != user.confirmPassword:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    conn = get_user_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user WHERE email=?", (user.email,))
    if cur.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed_password = pwd_context.hash(user.password[:72])
    cur.execute(
        "INSERT INTO user (name, email, phone, password_hash) VALUES (?, ?, ?, ?)",
        (user.name, user.email, user.phone, hashed_password)
    )
    conn.commit()
    conn.close()
    return {"message": "User registered successfully"}

# ✅ LOGIN
@app.post("/login")
def login(user: UserLogin):
    conn = get_user_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user WHERE email=?", (user.email,))
    db_user = cur.fetchone()
    conn.close()

    if not db_user or not pwd_context.verify(user.password[:72], db_user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    return {
        "message": "Login successful",
        "user": {"name": db_user["name"], "email": db_user["email"]}
    }

# ✅ FORGOT PASSWORD
@app.post("/forgot-password")
def forgot_password(request: ForgotPassword):
    conn = get_user_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user WHERE email=?", (request.email,))
    user = cur.fetchone()

    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    otp = generate_otp()
    otp_time = datetime.utcnow().isoformat()
    cur.execute(
        "UPDATE user SET otp=?, otp_generated_at=? WHERE email=?",
        (otp, otp_time, request.email)
    )
    conn.commit()
    conn.close()

    send_otp_email(request.email, otp)
    return {"message": "OTP generated and sent to your email ✅"}

# ✅ RESET PASSWORD
@app.post("/reset-password")
def reset_password(request: ResetPassword):
    conn = get_user_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM user WHERE email=?", (request.email,))
    user = cur.fetchone()

    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    if len(request.new_password) < 8:
        conn.close()
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters long")

    new_hashed_password = pwd_context.hash(request.new_password[:72])
    cur.execute("UPDATE user SET password_hash=? WHERE email=?", (new_hashed_password, request.email))
    conn.commit()
    conn.close()
    return {"message": "Password reset successful ✅"}

# ✅ DASHBOARD (unchanged)
@app.get("/dashboard", response_model=DashboardData)
def get_dashboard_data(db: Session = Depends(SessionLocal)):
    holdings = db.query(Holding).all()
    if not holdings:
        return DashboardData(
            chartData=ChartData(debt=0, equity=0, hybrid=0, others=0),
            topHoldings=[],
            totalPortfolioValue=0
        )

    total_value = 0.0
    allocation = {"Debt": 0, "Equity": 0, "Hybrid": 0, "Others": 0}
    holdings_list = []

    for h in holdings:
        current_value = (h.latestValue or 0) * (h.units or 0)
        total_value += current_value
        cat = h.fundType if h.fundType in allocation else "Others"
        allocation[cat] += current_value
        holdings_list.append({"fundName": h.mfName, "currentValue": current_value})

    chart_data = ChartData(
        debt=round((allocation["Debt"] / total_value) * 100, 1) if total_value else 0,
        equity=round((allocation["Equity"] / total_value) * 100, 1) if total_value else 0,
        hybrid=round((allocation["Hybrid"] / total_value) * 100, 1) if total_value else 0,
        others=round((allocation["Others"] / total_value) * 100, 1) if total_value else 0,
    )

    holdings_sorted = sorted(holdings_list, key=lambda x: x["currentValue"], reverse=True)
    top_holdings = [
        TopHolding(
            fundName=h["fundName"],
            percentage=round((h["currentValue"] / total_value) * 100, 1) if total_value > 0 else 0,
            currentValue=h["currentValue"]
        )
        for h in holdings_sorted[:5]
    ]

    return DashboardData(
        chartData=chart_data,
        topHoldings=top_holdings,
        totalPortfolioValue=round(total_value, 2)
    )

# ------------------- ✅ ADD_HOLDINGS CRUD -------------------

@app.post("/add-holding", response_model=AddHolding)
def add_holding(holding: AddHoldingBase):
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO add_holdings (userId, mfName, fundType, navName, units, latestValue)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (holding.userId, holding.mfName, holding.fundType, holding.navName, holding.units, holding.latestValue))
    conn.commit()
    holding_id = cursor.lastrowid
    conn.close()
    return {**holding.dict(), "id": holding_id}

@app.put("/update-holding/{holding_id}", response_model=AddHolding)
def update_holding(holding_id: int, holding: AddHoldingBase):
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM add_holdings WHERE id = ?", (holding_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Holding not found")

    cursor.execute("""
        UPDATE add_holdings
        SET userId=?, mfName=?, fundType=?, navName=?, units=?, latestValue=?
        WHERE id=?
    """, (holding.userId, holding.mfName, holding.fundType, holding.navName, holding.units, holding.latestValue, holding_id))
    conn.commit()
    conn.close()
    return {**holding.dict(), "id": holding_id}

@app.delete("/delete-holding/{holding_id}")
def delete_holding(holding_id: int):
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM add_holdings WHERE id = ?", (holding_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Holding not found")

    cursor.execute("DELETE FROM add_holdings WHERE id = ?", (holding_id,))
    conn.commit()
    conn.close()
    return {"message": f"Holding with ID {holding_id} deleted successfully"}

@app.get("/get-holdings", response_model=List[AddHolding])
def get_holdings():
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM add_holdings")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/get-holdings/{user_id}", response_model=List[AddHolding])
def get_holdings_by_user(user_id: int):
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM add_holdings WHERE userId = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@app.get("/get-nav-list", response_model=List[NavList])
def get_nav_list():
    conn = get_portfolio_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM nav_list")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]
