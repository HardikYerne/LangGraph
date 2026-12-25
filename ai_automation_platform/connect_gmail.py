"""Connect Gmail once: python -m ai_automation_platform.connect_gmail"""

from google_auth_oauthlib.flow import InstalledAppFlow

from . import config
from .services import mailbox


def main():
    client = config.data_dir() / "google_client.json"
    if not client.exists():
        raise SystemExit(f"Save your Google OAuth desktop client file as:\n  {client}\nThe README explains how to get it.")
    credentials = InstalledAppFlow.from_client_secrets_file(str(client), mailbox.SCOPES).run_local_server(port=0)
    mailbox.token_file().write_text(credentials.to_json(), encoding="utf-8")
    print("Gmail connected. Set EMAIL_MODE=gmail in ai_automation_platform/.env and restart.")


if __name__ == "__main__":
    main()
