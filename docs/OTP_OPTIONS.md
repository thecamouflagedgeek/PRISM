# Sign-in code (OTP) options

PRISM signs people in with their mobile number plus a one-time code. How the code reaches
the person is set by one setting, `PRISM_OTP_PROVIDER`, in `.env` (Docker) or `backend/.env`
(native). Change it and restart PRISM. Nothing else in the application changes.

Only free, open-source options are used. No paid SMS service and no account with an outside
company is needed.

## What each option needs

| Option (`PRISM_OTP_PROVIDER`) | Licence | Maintenance status (checked 10 Dec 2026) | What it needs | Running cost | Who at IIT would own it | Built and tested in PRISM? |
|---|---|---|---|---|---|---|
| **`totp`: authenticator app (default)** | pyotp: MIT; segno (QR codes): BSD-3-Clause | pyotp 2.12.4, segno 1.6.6 on PyPI, both maintained. TOTP itself is a fixed standard (RFC 6238). | Each user installs a free authenticator app on their phone (for example Google Authenticator, Microsoft Authenticator, FreeOTP, Aegis). No SIM, no network to the phone, no server. | None | PRISM administrator (issues lender keys with `manage_users`) | Yes. Default. Automated tests, plus the end-to-end test signs in with it. |
| `email`: code by e-mail | Python standard library (`smtplib`, PSF licence) | Part of Python | An SMTP server PRISM may send through (for example the IIT mail relay): host, port, user name and password, sender address. Users need an e-mail address. | None if IIT's mail server is used | IIT mail / IT services team (relay account), PRISM administrator | Yes. Tested against a real local SMTP server (aiosmtpd) in the automated tests. Not tested against an IIT mail server. |
| `android_sms_gateway`: SMS through an Android phone | SMS Gateway for Android (capcom6): Apache-2.0 | Active: v1.79.6 released 8 Dec 2026 | An Android phone (Android 5.0 or newer) with a working SIM and SMS pack, on the same network as the PRISM server, running the app in "local server" mode. PRISM calls the phone's address. | The SIM's SMS charges | Lab or project staff who keep the phone charged, connected and topped up | Adapter built. Tested against a local HTTP server that copies the app's API. **Not tested with a real phone and SIM.** |
| `kannel`: SMS through a Kannel gateway | Kannel Software License 1.0 (BSD-style) | Stable release 1.4.5 is from 2018. Little recent development, but widely deployed. | A Linux machine running Kannel, plus either a USB GSM modem with a SIM, or an SMPP account from a telecom operator. | SIM charges, or the operator's SMPP charges | IIT network / telecom team | Adapter built. Tested against a local HTTP server that copies Kannel's `sendsms` interface. **Not tested with a real Kannel and modem.** |

Other open-source SMS gateways considered but not built: **Gammu SMSD** (GPL-2.0, USB modem,
last release about 1.44; release date not confirmed) and **Jasmin SMS Gateway** (Apache-2.0,
SMPP; current version not confirmed). Either can be added as another adapter in
`backend/integrations/sms.py` later.

**SMS always needs hardware or a telecom account.** No open-source software can send an SMS on
its own. Something must hold a SIM (a phone or a GSM modem) or connect to a mobile operator
(SMPP). Bulk or commercial SMS in India must also follow TRAI's DLT registration rules for
sender IDs and message templates. IIT would need to check this with its telecom provider
before sending codes to the public. That is why the default is the authenticator app.

## Why the authenticator app is the default

It works on the first day with no hardware, no SIM, no mail server and no outside account,
and it works with no internet connection (the phone and server only need roughly correct
clocks). It is also more secure than SMS, because codes cannot be intercepted on the phone
network. The cost is that each user must install an app once. See `docs/DECISIONS.md`.

## How each option works in PRISM

**Authenticator app**

* Borrowers: on first sign-in PRISM shows a QR code. The borrower scans it with their app
  and types the 6-digit code to finish. Until a code is confirmed, a new QR code is issued on
  each attempt. An administrator can reset a borrower's authenticator:
  `manage_users reset-authenticator --phone ...`.
* Lenders and administrators cannot set themselves up. The administrator creates the account
  with `manage_users add`, which prints a QR code (and the key, to type by hand) to give to that
  person privately. The first administrator is created by the setup script from
  `PRISM_ADMIN_PHONE`.
* A code is valid for its 30-second window and one window either side, to allow for clock
  drift. Each code can be used once (replay is refused).
* Authenticator secrets are stored encrypted with a key derived from `PRISM_SECRET_KEY`. If
  that key changes, every authenticator must be set up again.

**E-mail**: the borrower gives an e-mail address on first sign-in. Later sign-ins send the
code to the stored address. Lenders' addresses are set with `manage_users add --email`.

**SMS (either gateway)**: PRISM generates the code and passes it to the gateway with the text
"Your PRISM sign-in code is NNNNNN. It expires in N minutes. Do not share it."

## Protections that apply to every option

| Protection | Setting (default) |
|---|---|
| Code expiry | `PRISM_OTP_TTL_MINUTES` (5) |
| Wrong attempts before the code is locked | `PRISM_OTP_MAX_ATTEMPTS` (5) |
| Wait before a new code can be requested | `PRISM_OTP_RESEND_COOLDOWN_SECONDS` (30) |
| Codes per phone number per hour | `PRISM_OTP_MAX_PER_HOUR` (5) |
| Codes per client IP address per hour | `PRISM_OTP_MAX_PER_IP_PER_HOUR` (30) |
| Storage | Codes are stored only as an HMAC-SHA256 hash keyed with `PRISM_SECRET_KEY`. |
| Logging | Codes are never logged. Sign-in events go to the `security_events` table with a masked phone number. |
| Lender access | Checked again on every lender request. Disabling an account (`manage_users disable`) also ends its sessions. |

## Settings for each option

```
# authenticator app
PRISM_OTP_PROVIDER=totp
PRISM_TOTP_ISSUER=PRISM                 # name shown in the app

# e-mail
PRISM_OTP_PROVIDER=email
PRISM_SMTP_HOST=smtp.example.iitb.ac.in
PRISM_SMTP_PORT=587
PRISM_SMTP_SECURITY=starttls            # starttls | ssl | none
PRISM_SMTP_USERNAME=...
PRISM_SMTP_PASSWORD=...
PRISM_SMTP_FROM=prism-noreply@example.iitb.ac.in

# SMS Gateway for Android (app in "Local server" mode; it shows address, user and password)
PRISM_OTP_PROVIDER=android_sms_gateway
PRISM_SMS_GATEWAY_URL=http://192.168.1.50:8080/message
PRISM_SMS_GATEWAY_USERNAME=sms
PRISM_SMS_GATEWAY_PASSWORD=...

# Kannel
PRISM_OTP_PROVIDER=kannel
PRISM_KANNEL_URL=http://kannel-host:13013/cgi-bin/sendsms
PRISM_KANNEL_USERNAME=...
PRISM_KANNEL_PASSWORD=...
PRISM_KANNEL_FROM=PRISM
```

If a setting the chosen provider needs is missing, PRISM refuses to start and lists what is missing.
`scripts/verify` also reports whether the sign-in provider is fully configured.

Switching from `totp` to another provider does not delete anything. Users simply get codes
the new way. Switching back to `totp` reuses the authenticators already set up.
