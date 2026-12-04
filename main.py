import argparse
import hashlib
import os
import re
import sys
import time
from dataclasses import dataclass
from html import escape, unescape
from pathlib import Path

from cloudinary import reset_config, uploader
from cloudinary.exceptions import Error as CloudinaryError
from cloudinary.utils import cloudinary_url
from dotenv import load_dotenv
from filelock import FileLock, Timeout
from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from httplib2 import HttpLib2Error


ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "Posts"
IMAGE_EXTENSIONS = {".jfif", ".jpg", ".jpeg", ".png", ".webp"}
HTML_BLOCK = re.compile(
    r"^ {0,3}(`{3,})html[^\S\n]*\n(.*?)^ {0,3}\1`*[^\S\n]*$",
    re.M | re.S | re.I,
)
H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1\s*>", re.I | re.S)
PUBLISH_ERRORS = (CloudinaryError, GoogleAuthError, HttpError, HttpLib2Error, OSError, ValueError)


@dataclass(frozen=True)
class Post:
    title: str
    heading_title: str
    article: str
    cover_position: int
    cover: Path
    alt_text: str
    labels: list[str]

    def blogger_body(self, cover_url: str) -> dict:
        image = f'<img src="{escape(cover_url)}" alt="{escape(self.alt_text)}">'
        before_cover = self.article[:self.cover_position]
        after_cover = self.article[self.cover_position:].lstrip()
        return {
            "title": self.title,
            "content": f"{before_cover}\n<p>{image}</p>\n{after_cover}".strip(),
            "labels": self.labels,
        }


def read_post(folder: Path) -> Post:
    files = [path for path in folder.iterdir() if path.is_file()]
    exports = [path for path in files if path.suffix.lower() == ".md"]
    covers = [path for path in files if path.suffix.lower() in IMAGE_EXTENSIONS]
    if len(exports) != 1 or len(covers) != 1:
        raise ValueError(f"expected one Markdown export and one cover, found {len(exports)} and {len(covers)}")
    if covers[0].stat().st_size == 0:
        raise ValueError("cover file is empty")

    export = exports[0].read_text(encoding="utf-8-sig")
    articles = [
        (block, heading)
        for block in HTML_BLOCK.finditer(export)
        if (heading := H1.search(block[2]))
    ]
    if len(articles) != 1:
        raise ValueError(f"expected one fenced HTML article with an H1, found {len(articles)}")
    block, heading = articles[0]
    article = block[2]
    heading_title = " ".join(unescape(re.sub(r"<[^>]+>", "", heading[1])).split())
    if not heading_title or not (article[:heading.start()] + article[heading.end():]).strip():
        raise ValueError("article must have a title and body")

    # Checklist fields belong to this chat turn. Gemini may add notes after a value.
    checklist = re.split(r"^## chat-\d+\s*$", export[block.end():], maxsplit=1, flags=re.M)[0]
    fields = dict(re.findall(
        r"^\s*\d+\.\s+\*\*(SEO Title \(Search Preview\)|Blogspot Labels|Featured Image Alt Text):\*\*"
        r"\s*`([^`\n]*)`",
        checklist,
        flags=re.M,
    ))
    raw_labels = fields.get("Blogspot Labels", "").split(",")
    labels = list(dict.fromkeys(label.strip() for label in raw_labels if label.strip()))
    return Post(
        title=fields.get("SEO Title (Search Preview)", "").strip() or heading_title,
        heading_title=heading_title,
        article=article,
        cover_position=heading.end(),
        cover=covers[0],
        alt_text=fields.get("Featured Image Alt Text", "").strip() or heading_title,
        labels=labels,
    )


def upload_cover(cover: Path) -> str:
    with cover.open("rb") as image:
        public_id = "blogger-cover-" + hashlib.file_digest(image, "sha256").hexdigest()
        image.seek(0)
        result = uploader.upload(
            image, filename=cover.name, public_id=public_id, overwrite=False, timeout=60
        )

    url = result.get("secure_url")
    if not url and result.get("existing"):
        url, _ = cloudinary_url(public_id, secure=True)
    if not url or not url.startswith("https://"):
        raise ValueError("Cloudinary did not return a public HTTPS cover URL")
    return url


def live_titles(posts, blog_id: str) -> set[str]:
    titles = set()
    page_token = None
    while True:
        page = posts.list(
            blogId=blog_id,
            status="LIVE",
            fetchBodies=False,
            fields="items(title),nextPageToken",
            pageToken=page_token,
        ).execute()
        titles.update(item["title"] for item in page.get("items", []))
        page_token = page.get("nextPageToken")
        if not page_token:
            return titles


def publish(posts, blog_id: str, batch: list[Post]) -> None:
    titles = live_titles(posts, blog_id)
    published_post = False
    for post in batch:
        folder = post.cover.parent.name
        # Older runs published the H1 as the Blogger title.
        if post.title in titles or post.heading_title in titles:
            print(f"Skipped {folder} (title already published)")
            continue
        if published_post:
            print(f"Waiting 30 seconds before publishing {folder}...", flush=True)
            time.sleep(30)
        try:
            cover_url = upload_cover(post.cover)
            result = posts.insert(
                blogId=blog_id, body=post.blogger_body(cover_url), isDraft=False
            ).execute()
        except PUBLISH_ERRORS as exc:
            raise RuntimeError(f"{folder}: {exc}") from exc
        titles.add(post.title)
        published_post = True
        print(f"Published {folder} → {result.get('url') or result['id']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish Gemini exports from Posts/ to Blogger.")
    parser.add_argument("--dry-run", action="store_true", help="validate inputs without uploading or publishing")
    args = parser.parse_args()

    try:
        folders = sorted(path for path in POSTS_DIR.iterdir() if path.is_dir())
    except OSError as exc:
        print(f"Cannot read Posts/: {exc}", file=sys.stderr)
        return 1

    batch = []
    for folder in folders:
        try:
            batch.append(read_post(folder))
        except (OSError, ValueError) as exc:
            print(f"{folder.name}: {exc}", file=sys.stderr)
    if len(batch) != len(folders):
        return 1
    if not batch:
        print("No post folders found in Posts/.")
        return 0
    if args.dry_run:
        for post in batch:
            print(f"Ready {post.cover.parent.name}: {post.title} ({post.cover.name})")
        return 0

    load_dotenv(ROOT / ".env")
    required = ("BLOGGER_BLOG_ID", "G_CLIENT_ID", "G_CLIENT_SECRET", "G_REFRESH_TOKEN", "CLOUDINARY_URL")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        print(f"Missing configuration: {', '.join(missing)}", file=sys.stderr)
        return 1

    credentials = Credentials(
        token=None,
        refresh_token=os.environ["G_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["G_CLIENT_ID"],
        client_secret=os.environ["G_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/blogger"],
    )
    try:
        reset_config()  # Reload Cloudinary's environment after reading .env.
        with FileLock(ROOT / ".publish.lock", timeout=0):
            with build("blogger", "v3", credentials=credentials) as service:
                publish(service.posts(), os.environ["BLOGGER_BLOG_ID"], batch)
    except Timeout:
        print("Another publisher is running in this checkout.", file=sys.stderr)
        return 1
    except (*PUBLISH_ERRORS, RuntimeError) as exc:
        print(f"Publishing stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
