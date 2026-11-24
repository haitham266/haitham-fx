"""HTTPS transactional-email adapter. Keep provider credentials server-side."""
import httpx


def send_reset_email(cfg, email: str, code: str) -> None:
    content = "رمز استعادة كلمة المرور / Password reset code: " + code + "\n\nExpires in 15 minutes. If you did not request it, ignore this email. لا تشارك الرمز مع أحد."
    # The workflow depends on this interface, not on one provider's API fields.
    key = cfg.reset_email_api_key or cfg.brevo_api_key
    if cfg.reset_email_provider == "brevo":
        url = "https://api.brevo.com/v3/smtp/email"
        headers = {"api-key": key}
        payload = {"sender": {"name": "HAITHAM FX", "email": cfg.reset_sender_email}, "to": [{"email": email}],
                   "subject": "HAITHAM FX - Password reset code", "textContent": content}
    elif cfg.reset_email_provider == "sendgrid":
        url = "https://api.sendgrid.com/v3/mail/send"
        headers = {"Authorization": "Bearer " + key}
        payload = {"from": {"name": "HAITHAM FX", "email": cfg.reset_sender_email},
                   "personalizations": [{"to": [{"email": email}]}], "subject": "HAITHAM FX - Password reset code",
                   "content": [{"type": "text/plain", "value": content}]}
    else:
        raise ValueError("Unsupported reset email provider")
    with httpx.Client(timeout=20) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
