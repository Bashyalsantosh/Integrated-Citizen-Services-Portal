from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import unauthorized
from app.core.http import client_ip, user_agent
from app.modules.auth import service
from app.modules.auth.dependencies import (
    AuthContext,
    get_current_user,
    get_token_store,
    load_permissions,
)
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    LoginRequest,
    MeResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)
from app.modules.auth.token_store import RefreshTokenStore

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=COOKIE_NAME, path=COOKIE_PATH, httponly=True,
        secure=settings.cookie_secure, samesite="strict",
    )


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    return token if scheme.lower() == "bearer" and token else None


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> RegisterResponse:
    user, role_code = service.register_citizen(db, payload, client_ip(request), user_agent(request))
    _no_store(response)
    return RegisterResponse(
        id=user.id, citizen_id=user.citizen_id, role=role_code, email=user.email, phone=user.phone
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    store: RefreshTokenStore = Depends(get_token_store),
) -> TokenResponse:
    tokens = service.login(db, store, payload.identifier, payload.password,
                           client_ip(request), user_agent(request))
    _set_refresh_cookie(response, tokens.refresh_token)
    _no_store(response)
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    store: RefreshTokenStore = Depends(get_token_store),
) -> TokenResponse:
    if not refresh_token:
        raise unauthorized("invalid_refresh_token", "सत्र अमान्य छ, फेरि लगइन गर्नुहोस्।",
                           "Session is invalid, please log in again.")
    tokens = service.refresh_session(db, store, refresh_token, client_ip(request), user_agent(request))
    _set_refresh_cookie(response, tokens.refresh_token)
    _no_store(response)
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    store: RefreshTokenStore = Depends(get_token_store),
) -> MessageResponse:
    service.logout(db, store, refresh_token, _bearer_token(authorization),
                   client_ip(request), user_agent(request))
    _clear_refresh_cookie(response)
    _no_store(response)
    return MessageResponse(message="लगआउट भयो।")


@router.get("/me", response_model=MeResponse)
def me(
    response: Response,
    ctx: AuthContext = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeResponse:
    user = db.get(User, ctx.user_id)
    _no_store(response)
    return MeResponse(
        id=user.id,
        role=ctx.role,
        citizen_id=user.citizen_id,
        email=user.email,
        phone=user.phone,
        is_email_verified=user.is_email_verified,
        is_phone_verified=user.is_phone_verified,
        is_mfa_enabled=user.is_mfa_enabled,
        permissions=load_permissions(db, ctx.role_id),
    )
