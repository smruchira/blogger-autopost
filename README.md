# Local Blogger publisher

Turn each folder in `Posts/` into a Blogger post from a Gemini chat export and a local cover.

```text
Posts/
  my-article/
    gemini-chat.md
    cover.jfif
```

Each folder needs one UTF-8 Markdown export and one cover (`.jfif`, `.jpg`, `.jpeg`, `.png`, or `.webp`). The export needs one fenced `html` block with an `<h1>` and an article body. The checklist’s `SEO Title (Search Preview)` supplies the Blogger title. If that entry is missing, the publisher uses the H1 text. In the article HTML, the original `<h1>` appears immediately above the cover. The optional `Blogspot Labels` and `Featured Image Alt Text` checklist entries supply the labels and alt text.

## Set up

1. With Python 3.11 or newer, run `python -m pip install -r requirements.txt`.
2. Copy `.env.example` to `.env`. Enter `BLOGGER_BLOG_ID` from your Blogger dashboard URL and your existing Google OAuth credentials.
3. If you need a refresh token, enable Blogger API v3 in Google Cloud and create a Desktop app OAuth client. Save the downloaded credentials as `client_secret.json` at the repository root. Run `python get_token.py`, sign in with an account that can publish to the blog, and copy the three `G_` values into `.env`.
4. Copy `CLOUDINARY_URL` from your Cloudinary API credentials into `.env` so the script can upload each cover and embed its public HTTPS URL.

## Run

```sh
python main.py --dry-run
python main.py
```

The dry run checks the local inputs without credentials. The normal run publishes live after all folders pass validation. It skips a folder if either its SEO title or its original H1 text matches a live post title. There is a 30-second wait between new posts. Duplicate checks run immediately. If publishing stops with an error, correct it and rerun.
