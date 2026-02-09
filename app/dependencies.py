from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from .database import get_db
from jose import JWTError, jwt
import os
from typing import Optional

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
security = HTTPBearer(auto_error=False)  # Don't raise error if no token

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        secret_key = os.getenv("SECRET_KEY")
        algorithm = os.getenv("ALGORITHM")
        
        if not secret_key or not algorithm:
            raise HTTPException(status_code=500, detail="Server configuration error: Missing SECRET_KEY or ALGORITHM")
            
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        email: str = payload.get("sub")
        role: str = payload.get("role")
        user_id: int = payload.get("id")
        # Extract company_id if it exists
        company_id: int = payload.get("company_id") 
        
        if email is None:
            raise HTTPException(status_code=401, detail="Invalid token")
            
        return {"email": email, "role": role, "id": user_id, "company_id": company_id}
    except JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")
    except Exception as e:
        print(f"Unexpected error in get_current_user: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")

def require_admin(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user

def require_company(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "company":
        raise HTTPException(status_code=403, detail="Company access required")
    return current_user

def require_user(current_user: dict = Depends(get_current_user)):
    if current_user["role"] != "user":
        raise HTTPException(status_code=403, detail="User access required")
    return current_user

def get_optional_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Optional authentication - returns user dict if valid token, None otherwise"""
    if not credentials:
        return None
    
    try:
        token = credentials.credentials
        secret_key = os.getenv("SECRET_KEY")
        algorithm = os.getenv("ALGORITHM")
        
        if not secret_key or not algorithm:
            print("Server configuration error: Missing SECRET_KEY or ALGORITHM")
            return None
        
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        email: str = payload.get("sub")
        role: str = payload.get("role")
        user_id: int = payload.get("id")
        company_id: int = payload.get("company_id") 
        
        if email is None:
            return None
            
        return {"email": email, "role": role, "id": user_id, "company_id": company_id}
    except JWTError:
        pass  # Continue to return None
    except Exception as e:
        print(f"Unexpected error in get_optional_user: {str(e)}")
    return None