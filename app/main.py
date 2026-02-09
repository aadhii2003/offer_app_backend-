
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from .database import engine, Base
from .routers import auth, admin, company, user
from .routers import offers
# Import the auth logic file (aliased to avoid conflict with the auth router)
from . import auth as authentication_logic 

# Create Tables (For dev only - use Alembic for production migrations)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="D4D Clone Backend")

# Include Routers
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(company.router)
app.include_router(user.router)
app.include_router(offers.router)

# Serve the admin frontend as static files at /admin-frontend
project_root = Path(__file__).resolve().parent.parent
frontend_dir = project_root / 'frontend' / 'admin'
app.mount("/admin-frontend", StaticFiles(directory=str(frontend_dir), html=True), name="admin_frontend")

@app.get("/admin-frontend")
def admin_frontend():
    return FileResponse(str(frontend_dir / "index.html"))

@app.get("/admin-frontend/")
def admin_frontend_root():
    return FileResponse(str(frontend_dir / "index.html"))

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
@app.get("/")
def root():
    return {"message": "Welcome to D4D Backend API"}

# --- TEMPORARY TOOL FOR PASSWORD HASHING ---
# Use this in your browser to get the correct hash for your database
@app.get("/generate-hash")
def generate_hash_tool(password: str):
    # This uses the exact same hashing logic as your login system
    hashed_value = authentication_logic.get_password_hash(password)
    return {
        "input_password": password,
        "hash_to_copy_to_db": hashed_value,
        "instruction": "Copy the 'hash_to_copy_to_db' string and paste it into your MySQL 'hashed_password' column."
    }

# --- TEMPORARY ADMIN USER CREATION ---
# ONLY FOR DEVELOPMENT - Remove in production
from sqlalchemy.orm import Session
from fastapi import Depends
from .database import get_db

@app.post("/create-admin")
def create_admin_user(email: str, password: str, db: Session = Depends(get_db)):
    from . import models
    
    # Check if admin already exists
    existing_admin = db.query(models.User).filter(
        models.User.email == email,
        models.User.role == "admin"
    ).first()
    
    if existing_admin:
        return {"message": "Admin user already exists"}
    
    # Create admin user
    hashed_password = authentication_logic.get_password_hash(password)
    admin_user = models.User(
        email=email,
        hashed_password=hashed_password,
        role="admin",
        is_active=True
    )
    
    db.add(admin_user)
    db.commit()
    db.refresh(admin_user)
    
    return {"message": "Admin user created successfully", "user_id": admin_user.id}