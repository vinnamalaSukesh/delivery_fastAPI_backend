# Go-Live Checklist (buyer demonstration)

Tick each item before the demo. More items will be added after the full code review.

## 1. OTP service
- [ ] In `core/common/routes/auth/create_update_routes.py` (`/send-otp`): uncomment `get_otp_service(config)` and `await otp_service.send_otp(...)`
- [ ] Remove the `print(f"phone: {phone} otp: {otp}")` line (leaks OTPs into logs)
- [ ] Admin Config: set `otp_provider` (TWILIO or MSG91) and its credentials
  - Twilio: `twilio_account_sid`, `twilio_auth_token`, `twilio_phone_number`
  - MSG91: `msg91_auth_key`, optionally `msg91_template_id`, `msg91_sender_id`
- [ ] Admin Config: `default_country_code` and `otp_expiration_seconds` are correct
- [ ] Send a real OTP to a real phone and verify it end to end (customer login flow `/customer/verify-otp`)

## Found so far (to review)
- [ ] Email: confirm `email_provider` and its credentials in admin Config (SMTP / SendGrid / SES); the welcome email also needs the Celery worker running
- [ ] Chatbot: set `IS_PRODUCTION=true` in `.env` to disable the LLM/Qdrant (1GB RAM); guard or disable the `/embeddings/*` routes
- [ ] RAM: lower Celery `--concurrency` in `docker-compose.yml`; don't run Qdrant, MailHog or Ollama on the 1GB server
- [ ] Menu variants: add a stable `id` (uuid) to variants, addon groups and addons
