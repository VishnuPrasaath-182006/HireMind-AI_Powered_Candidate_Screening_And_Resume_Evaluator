from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.database_models import Users
from app.models.schemas import (
    SignUp,
    SignIn,
    UserResponse,
    Token,
    UserUpdate,
    ChangePassword,
    ForgotPassword,
    MessageResponse
)
from app.core.authentication import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user
)

router = APIRouter(prefix="/api/auth", tags=["1. Authentication & Onboarding"])


# ======================================================
# 🚀 STEP 1: AUTHENTICATION & ONBOARDING (SIGNUP & SIGNIN)
# ======================================================

@router.post(
    "/signup",
    response_model=Token,
    status_code=status.HTTP_201_CREATED,
    summary="[Step 1A] Sign Up - Register a new user account"
)
def signup(user_in: SignUp, db: Session = Depends(get_db)):
    if user_in.password != user_in.c_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and Confirm Password do not match."
        )

    existing_user = db.query(Users).filter(Users.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email already exists."
        )

    hashed_pwd = hash_password(user_in.password)
    role_clean = (user_in.role or "user").lower().strip()
    comp_name = user_in.company_name if role_clean == "recruiter" else None
    comp_id = user_in.company_id if role_clean == "recruiter" else None

    new_user = Users(
        name=user_in.name,
        email=user_in.email,
        dob=user_in.dob,
        phone_no=user_in.phone_no,
        role=role_clean,
        company_name=comp_name,
        company_id=comp_id,
        password=hashed_pwd,
        c_password=hashed_pwd
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    access_token = create_access_token(data={"sub": new_user.email, "name": new_user.name})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": new_user
    }


@router.post(
    "/signin",
    response_model=Token,
    summary="[Step 1B] Sign In - Authenticate with Email & Password"
)
def signin(login_data: SignIn, db: Session = Depends(get_db)):
    user = db.query(Users).filter(Users.email == login_data.email).first()

    if not user or not verify_password(login_data.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = create_access_token(data={"sub": user.email, "name": user.name})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


@router.post(
    "/token",
    response_model=Token,
    summary="[Step 1C] OAuth2 Form Token (For Swagger UI Authorize)"
)
def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(Users).filter(Users.email == form_data.username).first()

    if not user or not verify_password(form_data.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    access_token = create_access_token(data={"sub": user.email, "name": user.name})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user
    }


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="[Step 1D] Forgot Password - Reset password"
)
def forgot_password(data: ForgotPassword, db: Session = Depends(get_db)):
    if data.new_password != data.c_new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and Confirm password do not match."
        )

    user = db.query(Users).filter(Users.email == data.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with this email does not exist."
        )

    hashed_new_pwd = hash_password(data.new_password)
    user.password = hashed_new_pwd
    user.c_password = hashed_new_pwd
    user.updated_at = datetime.utcnow()

    db.commit()
    return {"status": "success", "message": "Password has been successfully reset."}


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="[Step 1E] Change Password for Logged-in User [Protected]"
)
def change_password(
    data: ChangePassword,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(data.old_password, current_user.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect."
        )

    if data.new_password != data.c_new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and Confirm password do not match."
        )

    hashed_new_pwd = hash_password(data.new_password)
    current_user.password = hashed_new_pwd
    current_user.c_password = hashed_new_pwd
    current_user.updated_at = datetime.utcnow()

    db.commit()
    return {"status": "success", "message": "Password changed successfully."}


@router.post(
    "/logout",
    response_model=MessageResponse,
    summary="[Step 1F] Logout User [Protected]"
)
def logout(current_user: Users = Depends(get_current_user)):
    return {
        "status": "success",
        "message": f"User {current_user.email} logged out successfully. Please clear token on client."
    }


# ======================================================
# ?? STEP 2: USER & PROFILE MANAGEMENT
# ======================================================

profile_router = APIRouter(tags=["2. User & Profile Management"])


@profile_router.get("/me", response_model=UserResponse, summary="[Step 2A] Get Current User Profile [Protected]")
@profile_router.get("/api/auth/me", response_model=UserResponse, summary="[Step 2A] Get Current User Profile [Protected]")
def get_me(current_user: Users = Depends(get_current_user)):
    return current_user


@profile_router.put("/me", response_model=UserResponse, summary="[Step 2B] Update Profile Details [Protected]")
@profile_router.put("/api/auth/profile", response_model=UserResponse, summary="[Step 2B] Update Profile Details [Protected]")
def update_my_profile(
    user_update: UserUpdate,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user_update.name is not None:
        current_user.name = user_update.name
    if user_update.role is not None:
        current_user.role = user_update.role
    if user_update.phone_no is not None:
        current_user.phone_no = user_update.phone_no
    if user_update.dob is not None:
        current_user.dob = user_update.dob

    current_user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(current_user)
    return current_user


@profile_router.get("/api/users", response_model=List[UserResponse], summary="[Step 2C] List All Users (Admin/Recruiter) [Protected]")
def get_all_users(
    skip: int = Query(0, ge=0, description="Offset"),
    limit: int = Query(20, ge=1, le=100, description="Limit"),
    role: Optional[str] = Query(None, description="Filter by role"),
    search: Optional[str] = Query(None, description="Search by name or email"),
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Users)
    if role:
        query = query.filter(Users.role == role)
    if search:
        query = query.filter(
            (Users.name.ilike(f"%{search}%")) | (Users.email.ilike(f"%{search}%"))
        )
    return query.offset(skip).limit(limit).all()


@profile_router.get("/api/users/{user_id}", response_model=UserResponse, summary="[Step 2D] Get User by ID [Protected]")
def get_user_by_id(
    user_id: int,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found."
        )
    return user


@profile_router.put("/api/users/{user_id}", response_model=UserResponse, summary="[Step 2E] Update User by ID [Protected]")
def update_user_by_id(
    user_id: int,
    user_update: UserUpdate,
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user = db.query(Users).filter(Users.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found."
        )

    if user_update.name is not None:
        user.name = user_update.name
    if user_update.role is not None:
        user.role = user_update.role
    if user_update.phone_no is not None:
        user.phone_no = user_update.phone_no
    if user_update.dob is not None:
        user.dob = user_update.dob

    user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(user)
    return user


@profile_router.delete("/me", response_model=MessageResponse, summary="[Step 2F] Delete My Account [Protected]")
def delete_my_account(
    current_user: Users = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db.delete(current_user)
    db.commit()
    return {"status": "success", "message": f"User account {current_user.email} deleted successfully."}

