from pydantic import BaseModel, Field

from app.modules.identity.contracts.user import UserOut


class LoginInput(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=64)


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
