"""Discover blog articles, render their Markdown, and publish referenced attachments."""

from datetime import date
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import markdown
import yaml


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def _inside(base, path):
    """Reject traversal and links that resolve outside the permitted directory."""
    resolved = path.resolve()
    if not resolved.is_relative_to(base.resolve()):
        raise ValueError(f"{path}: path must stay inside {base}")
    return resolved


def _read_source(path):
    text = path.read_text(encoding="utf-8-sig")
    first, _, rest = text.partition("\n")
    if first.rstrip() != "---":
        return None, text
    end = re.search(r"^---[ \t]*$", rest, re.MULTILINE)
    if not end:
        raise ValueError("missing closing --- in YAML front matter")
    try:
        fields = yaml.safe_load(rest[:end.start()])
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML front matter: {exc}") from exc
    if not isinstance(fields, dict):
        raise ValueError("front matter must be a mapping")
    return fields, rest[end.end():].lstrip("\n")


def _text(fields, key):
    value = fields.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key} must be text")
    return value.strip()


def _metadata(fields, slug):
    if not SLUG.fullmatch(slug):
        raise ValueError(f"invalid article slug {slug!r}; use lowercase letters, digits and hyphens")
    title = _text(fields, "title")
    if not title:
        raise ValueError("title is required")
    stamp = str(fields.get("date", ""))
    try:
        parsed = date.fromisoformat(stamp)
        if parsed.isoformat() != stamp:
            raise ValueError
    except ValueError:
        raise ValueError("date must be a valid YYYY-MM-DD") from None
    tags = fields.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) and t.strip() for t in tags):
        raise ValueError("tags must be a list of text labels")
    return dict(slug=slug, date=stamp, title=title, summary=_text(fields, "summary"),
                tags=tags, image=_text(fields, "image"), assets={})


class _ArticleLinks(HTMLParser):
    """Edit actual URL attributes without changing code samples or other Markdown output."""

    def __init__(self, root, folder, post):
        super().__init__(convert_charrefs=False)
        self.root = root
        self.folder = folder
        self.post = post
        self.replacements = []

    def url(self, value, *, cover=False, link=False):
        target = urlsplit(value)
        if target.netloc or target.scheme:
            return value
        path = unquote(target.path)
        if not path:
            if link:
                return value
            raise ValueError(f"image or media URL has no path: {value!r}")
        if "\\" in path or ":" in path:
            raise ValueError(f"invalid local URL {value!r}; use forward slashes")
        relative = path.lstrip("/")
        if relative.startswith("assets/"):
            source = _inside(self.root / "assets", self.root / relative)
            public = quote(source.relative_to(self.root).as_posix())
        elif path.startswith("/") and link:
            # Links such as /blog/another-article.html reference the finished site.
            return value
        else:
            if self.folder is None:
                raise ValueError(f"{value!r}: local attachments require an article source folder")
            # Older config.json entries specified the cover relative to the repository.
            if relative.startswith("blog_src/"):
                candidate = self.root / relative
            elif path.startswith("/"):
                raise ValueError(f"{value!r}: use /assets/ for site-wide media")
            else:
                candidate = self.folder / path
            source = _inside(self.folder, candidate)
            asset_path = source.relative_to(self.folder)
            if any(part.startswith((".", "_")) for part in asset_path.parts):
                raise ValueError(f"{value!r}: private files cannot be published")
            destination = Path("blog", "media", self.post["slug"]) / asset_path
            self.post["assets"][destination] = source
            public = quote(destination.as_posix())
        if not source.is_file():
            raise ValueError(f"missing local file {value!r} ({source})")
        return urlunsplit(("", "", public if cover else "../" + public, target.query, target.fragment))

    def handle_starttag(self, tag, attrs):
        rewritten = []
        for key, value in attrs:
            if value is not None:
                if tag == "a" and key == "href":
                    value = self.url(value, link=True)
                elif (tag in ("img", "audio", "video", "source") and key == "src"
                      or tag == "video" and key == "poster"):
                    value = self.url(value)
            rewritten.append((key, value))
        if rewritten != attrs:
            attributes = "".join(f" {k}" if v is None else f' {k}="{escape(v, quote=True)}"'
                                 for k, v in rewritten)
            original = self.get_starttag_text()
            replacement = "<" + tag + attributes + (" />" if original.endswith("/>") else ">")
            line, column = self.getpos()
            start = self.line_starts[line - 1] + column
            self.replacements.append((start, start + len(original), replacement))

    def render(self, body):
        rendered = markdown.markdown(body, extensions=["tables", "fenced_code"])
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", rendered)]
        self.feed(rendered)
        self.close()
        pieces = []
        previous = 0
        for start, end, replacement in self.replacements:
            pieces.extend((rendered[previous:start], replacement))
            previous = end
        return "".join(pieces) + rendered[previous:]


def load_posts(root, legacy_entries, *, preview_slug=None):
    """Return publishable posts in date order, plus one explicitly requested local preview."""
    root = Path(root).resolve()
    source_dir = _inside(root, root / "blog_src")
    if preview_slug is not None and not SLUG.fullmatch(preview_slug):
        raise ValueError("preview slug must use lowercase letters, digits and hyphens")
    sources = {}
    summary_only = []
    if not isinstance(legacy_entries, list):
        raise ValueError("config.json: blog must be a list")
    for entry in legacy_entries:
        if not isinstance(entry, dict):
            raise ValueError("config.json: blog entries must be objects")
        if not entry.get("file"):
            summary_only.append(entry)
            continue
        source = _inside(source_dir, root / _text(entry, "file"))
        if any(part.startswith((".", "_")) for part in source.relative_to(source_dir).parts):
            continue
        if not source.is_file():
            raise ValueError(f"missing blog source {source}")
        if source in sources:
            raise ValueError(f"duplicate blog entry for {source}")
        sources[source] = entry

    for candidate in sorted(source_dir.glob("*/post.md")):
        if candidate.parent.name.startswith((".", "_")):
            continue
        resolved = _inside(source_dir, candidate)
        if resolved != candidate:
            raise ValueError(f"article source must not be a symlink: {candidate}")
        sources.setdefault(resolved, None)

    posts = {}

    def add(slug, fields, folder, body):
        if slug in posts:
            raise ValueError(f"duplicate article slug {slug!r}")
        post = _metadata(fields, slug)
        links = _ArticleLinks(root, folder, post)
        if post["image"]:
            post["image"] = links.url(post["image"], cover=True)
        post["html"] = links.render(body)
        posts[slug] = post

    for source, legacy in sources.items():
        slug = source.parent.name if source.stem == "post" else source.stem
        try:
            fields, body = _read_source(source)
            if fields is None and legacy is None:
                if slug == preview_slug:
                    raise ValueError("preview requires YAML front matter with title and date")
                continue
            # A legacy registration is explicit opt-in only for files without front matter.
            draft = fields.get("draft", True) if fields is not None else legacy.get("draft", False)
            if not isinstance(draft, bool):
                raise ValueError("draft must be a boolean (true or false)")
            if draft and slug != preview_slug:
                continue
            add(slug, {**(legacy or {}), **(fields or {})}, source.parent, body)
        except ValueError as exc:
            raise ValueError(f"{source}: {exc}") from exc

    for entry in summary_only:
        slug = _text(entry, "slug") or re.sub(r"[^a-z0-9]+", "-", _text(entry, "title").lower()).strip("-")
        draft = entry.get("draft", False)
        if not isinstance(draft, bool):
            raise ValueError("config.json: draft must be a boolean")
        if not draft or slug == preview_slug:
            add(slug, entry, None, _text(entry, "summary"))
    if preview_slug is not None and preview_slug not in posts:
        raise ValueError(f"unknown preview article {preview_slug!r} in {source_dir}")
    return sorted(posts.values(), key=lambda p: (-date.fromisoformat(p["date"]).toordinal(), p["slug"]))


def copy_post_assets(output, posts):
    """Copy only the attachments selected while rendering the included articles."""
    for post in posts:
        for destination, source in post["assets"].items():
            target = Path(output) / destination
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
