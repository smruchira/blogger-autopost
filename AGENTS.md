# Blogger publisher

- `main.py` is the local entry point. It validates all post folders, lists live Blogger titles, uploads covers to Cloudinary, and inserts posts.
- `get_token.py` is the one-time Blogger OAuth helper. `.env.example` lists the local configuration variables.
- Keep the root folder spelled `Posts/`. Each immediate child directory pairs one UTF-8 Gemini Markdown export with one local cover. The sample in `Posts/New folder/` shows the export format, including Sinhala text and a `.jfif` cover.
- Extract the single fenced HTML block with an H1. Use the checklist’s `SEO Title (Search Preview)` for the Blogger title, with the H1 text as the fallback. Insert the cover immediately after the original H1 in the body. Read checklist values inside backticks in the article’s chat turn, ignoring any trailing notes.
- Read inputs before contacting either service. Check both title forms against live Blogger titles so reruns also skip articles published under their H1 by older versions. Use a Cloudinary asset ID based on the cover bytes so reruns can reuse an uploaded cover.
- Apply the 30-second pause only before a new post when the current run has already published a post.
- Verify locally with `python main.py --dry-run`. Use mocked Cloudinary uploads and Blogger list/insert calls to check publishing changes. A normal run creates live posts.
- Keep the project focused on local publishing from prepared files.
