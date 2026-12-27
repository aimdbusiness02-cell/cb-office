r"""Tell the database which signed-in user is the dashboard owner. Run once after creating your user in Supabase.

  python scripts\set_owner.py --email you@example.com            # register (or change) the owner
  python scripts\set_owner.py --require-mfa on                   # after you set up the authenticator app
  python scripts\set_owner.py --show                             # who is set (id only, never the email)

The email is typed on the command line only; it is never written to a file in the repo.
"""
import argparse
import sys

from office.core.db import connect


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--email")
    ap.add_argument("--require-mfa", choices=["on", "off"])
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    with connect() as conn:
        if a.email:
            row = conn.execute("select id from auth.users where lower(email) = lower(%s)", (a.email,)).fetchone()
            if not row:
                print("No Supabase user with that email. Create it first: Authentication > Users > Add user.")
                return 1
            conn.execute("delete from app_owner")
            conn.execute("insert into app_owner(user_id) values (%s)", (row[0],))
            print("Owner registered.")
        if a.require_mfa:
            n = conn.execute("update app_owner set require_mfa = %s", (a.require_mfa == "on",)).rowcount
            print(f"require_mfa set to {a.require_mfa}" if n else "No owner registered yet.")
        if a.show or not (a.email or a.require_mfa):
            rows = conn.execute("select user_id, require_mfa, set_at from app_owner").fetchall()
            print(rows if rows else "No owner registered yet.")
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
