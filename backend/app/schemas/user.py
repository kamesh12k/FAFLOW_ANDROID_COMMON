from pydantic import BaseModel, EmailStr, model_validator, field_validator
from datetime import datetime
from app.models.user import Role, AdminLevel


class UserRegister(BaseModel):
    """Public self-registration — teachers only."""
    name: str
    email: EmailStr
    password: str
    department: str | None = None
    department_id: int | None = None


class UserLogin(BaseModel):
    """`identifier` accepts either a username (admins) or an email
    (teachers) so the frontend can use a single login field."""
    identifier: str
    password: str

    @field_validator("identifier")
    @classmethod
    def strip_identifier(cls, v: str) -> str:
        return v.strip() if v else v


class UserOut(BaseModel):
    id: int
    name: str
    email: str | None
    username: str | None
    role: Role
    admin_level: AdminLevel | None
    department: str | None
    department_id: int | None = None
    must_change_credentials: bool
    policy_version_accepted: str | None = None
    policy_accepted_at: datetime | None = None
    onboarding_completed: bool = False
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    active_role: str | None = None
    roles: list[str] = []
    permissions: list[str] = []
    tenant_id: str | None = None
    department_id: int | str | None = None
    expires_in: int = 900


class SwitchRoleRequest(BaseModel):
    target_role: str
    department_id: int | str | None = None
    context_department_id: int | str | None = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class AuthMeOut(BaseModel):
    user: UserOut
    active_role: str
    roles: list[str] = []
    permissions: list[str] = []
    tenant_id: str
    department_id: int | str | None = None


class UserCreate(BaseModel):
    """Admin creates a teacher account with a preset password."""
    name: str
    email: EmailStr
    password: str
    department: str | None = None
    department_id: int | None = None
    role: Role = Role.teacher

    @model_validator(mode="after")
    def teachers_only(self):
        if self.role != Role.teacher:
            raise ValueError("Use the Secondary Admin endpoint to create admin accounts")
        return self


class UserUpdate(BaseModel):
    name: str
    email: EmailStr
    department: str | None = None
    department_id: int | None = None
    is_active: bool
    password: str | None = None


class TeacherBulkItem(BaseModel):
    name: str
    email: EmailStr
    department_id: int | None = None
    default_password: str | None = "Password123!"


class TeacherBulkCreate(BaseModel):
    teachers: list[TeacherBulkItem]
    department_id: int | None = None


class TeacherBulkCreateOut(BaseModel):
    created_count: int
    skipped_count: int
    errors: list[str] = []
    teachers: list[UserOut]


