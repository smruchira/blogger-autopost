from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow


def main() -> None:
    secrets = Path(__file__).with_name("client_secret.json")
    flow = InstalledAppFlow.from_client_secrets_file(
        str(secrets), ["https://www.googleapis.com/auth/blogger"]
    )
    credentials = flow.run_local_server(port=0)
    print("Copy these values into your local .env file.")
    print(f"G_CLIENT_ID={credentials.client_id}")
    print(f"G_CLIENT_SECRET={credentials.client_secret}")
    print(f"G_REFRESH_TOKEN={credentials.refresh_token}")


if __name__ == "__main__":
    main()
