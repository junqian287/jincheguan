from pydantic import BaseModel, Field

from app.modules.identity.contracts.user import UserOut


class LoginInput(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=64)


class RegisterInput(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=100)
    username: str = Field(..., min_length=3, max_length=50)
    phone: str | None = Field(None, max_length=30)
    password: str = Field(..., min_length=6, max_length=64)
    real_name: str = Field(..., min_length=1, max_length=50)


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
