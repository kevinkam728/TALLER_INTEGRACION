from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    correo: EmailStr
    nombre_usuario: str = Field(..., min_length=3, max_length=50)


class UserCreate(UserBase):
    contrasena: str = Field(..., min_length=8, max_length=100)


class UserLogin(BaseModel):
    username_or_email: str = Field(..., min_length=3)
    contrasena: str = Field(..., min_length=1)


class UserResponse(BaseModel):
    id_usuario: int
    correo: EmailStr
    nombre_usuario: str
    es_admin: bool
    fecha_registro: datetime

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse


class Message(BaseModel):
    mensaje: str


class TokenData(BaseModel):
    user_id: int | None = None


class UserUpdateDTO(BaseModel):
    nombre_usuario: str | None = Field(None, min_length=3, max_length=50)
    correo: EmailStr | None = None


class ChangePasswordDTO(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=100)
