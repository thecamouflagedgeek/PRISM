from pydantic import BaseModel, Field

# Deliberately simple: one "@", no spaces, a dot in the domain. Real validation is the delivered code.
EMAIL_PATTERN = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$"


class SignupRequest(BaseModel):
    # Normalised to E.164 server-side (auth/phone.py); 10-digit Indian numbers default to +91.
    phone_number: str = Field(..., min_length=8, max_length=20)
    role: str = Field(default="borrower", pattern="^(borrower|lender)$")
    # Only used when PRISM_OTP_PROVIDER=email, and only the first time a borrower signs in.
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)


class VerifyOTPRequest(BaseModel):
    phone_number: str = Field(..., min_length=8, max_length=20)
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")
    role: str = Field(default="borrower", pattern="^(borrower|lender)$")
