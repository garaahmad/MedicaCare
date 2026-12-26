CREATE TABLE IF NOT EXISTS medicacare_waitlist (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  created_at timestamptz NOT NULL DEFAULT now(),
  contact_key text NOT NULL UNIQUE,
  submission jsonb NOT NULL
);
