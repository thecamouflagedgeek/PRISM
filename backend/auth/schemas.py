from pydantic import BaseModel, Field


class SignupRequest(BaseModel):
    # Normalised to E.164 server-side (auth/phone.py); 10-digit Indian numbers default to +91.
    phone_number: str = Field(..., min_length=8, max_length=20)
    role: str = Field(default="borrower", pattern="^(borrower|lender)$")


class VerifyOTPRequest(BaseModel):
    phone_number: str = Field(..., min_length=8, max_length=20)
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    role: str = Field(default="borrower", pattern="^(borrower|lender)$")
