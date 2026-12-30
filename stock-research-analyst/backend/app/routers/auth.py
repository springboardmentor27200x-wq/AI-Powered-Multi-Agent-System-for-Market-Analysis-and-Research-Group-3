from fastapi import APIRouter, Depends, HTTPException
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database import get_db
from app.deps import get_current_user
from app.models import DEFAULT_PREFERENCES, USERS, utcnow
from app.schemas import AuthOut, LoginIn, Preferences, RegisterIn, UserOut
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Verified against when the email is unknown, so "no such user" and "wrong
# password" take about the same time and return the same message.
_DUMMY_HASH = hash_password("not-a-real-password")


def user_out(doc: dict) -> UserOut:
    return UserOut(
        user_id=str(doc["_id"]),
        email=doc["email"],
        preferences=Preferences(**{**DEFAULT_PREFERENCES, **doc.get("preferences", {})}),
        created_at=doc["created_at"],
    )


def _auth_response(doc: dict) -> AuthOut:
    return AuthOut(access_token=create_access_token(str(doc["_id"]), doc["email"]),
                   user=user_out(doc))


@router.post("/register", response_model=AuthOut, status_code=201)
def register(body: RegisterIn, db: Database = Depends(get_db)):
    doc = {
        "email": body.email,
        "password_hash": hash_password(body.password),
        "preferences": dict(DEFAULT_PREFERENCES),
        "created_at": utcnow(),
    }
    try:
        doc["_id"] = db[USERS].insert_one(doc).inserted_id
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists.")
    return _auth_response(doc)


@router.post("/login", response_model=AuthOut)
def login(body: LoginIn, db: Database = Depends(get_db)):
    doc = db[USERS].find_one({"email": body.email})
    ok = verify_password(body.password, doc["password_hash"] if doc else _DUMMY_HASH)
    if not doc or not ok:
        raise HTTPException(401, "Incorrect email or password.")
    return _auth_response(doc)


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    return user_out(user)


@router.put("/preferences", response_model=UserOut)
def update_preferences(body: Preferences, user: dict = Depends(get_current_user),
                       db: Database = Depends(get_db)):
    db[USERS].update_one({"_id": user["_id"]}, {"$set": {"preferences": body.model_dump()}})
    user["preferences"] = body.model_dump()
    return user_out(user)
