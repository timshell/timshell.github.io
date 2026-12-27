# Essay publishing

Run from the repository root with Python 3.12 or newer and the dependencies in
`_tools/requirements.txt`. Card rendering uses Menlo on macOS or DejaVu Sans Mono on Linux.

- `python _tools/essays.py` rebuilds the archive, RSS summaries and sitemap. It creates missing sharing cards. To refresh a card after a title change, remove that essay's og.jpg first.
- `python _tools/essays.py --sync` also imports new public posts in the Substack feed. The publication profile redirects article paths, so the importer uses the feed's working host. Existing pages and the homepage selections remain hand-edited. Edit selected essay subtitles in the homepage’s writing list, and set archive-only subtitles in ARCHIVE_SUBTITLES in _tools/essays.py. Rebuild to update the archive, article subtitles, search and social descriptions, structured data, and RSS. New imports use the original description until a subtitle is added. The CAPTCHA post already has a homepage link.
- The daily GitHub Actions job produces a downloadable patch only when files change. After downloading and unzipping it, run `git apply --check essays.patch` and then `git apply essays.patch` from the same checkout. Review the changes before publishing. Neither the script nor the workflow commits or pushes.

Rebuilds match in-text Substack links to local essays by the original post URL and publication slug stored in each footer. This runs after all imports, so essays imported together can link to each other. Keep the footer’s original link and data-substack-slug attribute intact. Unmatched links and links targeting specific Substack fragments stay external.

New imports reference Substack CDN images. Check for truncated text, embeds, footnotes and captions before publishing. The public feed can omit older posts. When adding new top-level pages, include their paths in rebuild().

The rebuild also updates reading times (220 words per minute), related links,
chronological navigation, and archive filters. Add new slugs to TOPICS in
essays.py to classify them. Posts without tags appear under all. Set two slugs in RELATED to curate recommendations in display order. Posts without an entry use topic overlap and publication date. Edit the
essay body inside the article element. The generated navigation follows it.
