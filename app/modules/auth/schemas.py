from pydantic import BaseModel, Field

from app.core.security.rbac import Role


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class MeResponse(BaseModel):
    id: int
    full_name: str
    role: Role
    permissions: list[str]
    must_change_password: bool
