# MedicaCare
Landing page with the original Arabic interface, GoatCounter analytics (medicacaree), and a private PostgreSQL waitlist.

## Deployment
Render Python Web Service. Set DATABASE_URL and ADMIN_PASSWORD in Render Environment (never commit credentials). Build: `pip install -r requirements.txt`. Start: `python app.py && gunicorn app:application --bind 0.0.0.0:$PORT --workers 1 --threads 4`. Health check: /healthz. The server enables the existing endpoint mode while plain static/local previews remain demo-only.

## Registrations
POST /api/waitlist accepts the existing form JSON. It validates required fields and consent, rejects the honeypot, deduplicates contact details, and stores submissions in the separate Neon project. No public read endpoint. Authorized owner can download /admin/registrations.csv using username admin and the ADMIN_PASSWORD stored in Render.

## Analytics
https://medicacaree.goatcounter.com/ shows visits and referrers. Share tagged links e.g. ?src=instagram, ?src=whatsapp. Use ?demo=1 for a non-saving preview; use ?src=internal-test for a real synthetic smoke test, then delete only that test row.

Do not distribute the CSV publicly; it contains contact information and questionnaire responses. Confirm the project owner and data-deletion contact before recruiting participants.
