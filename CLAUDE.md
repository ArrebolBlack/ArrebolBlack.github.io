# Project guide

This repository builds Jiaqi Yin’s academic homepage and blog for GitHub Pages. The author workflow and PowerShell examples are in [README.md](README.md).

## Build and preview

```sh
python -m pip install -r requirements.txt
python build.py --site-dir _site
python build.py --serve
python build.py --serve --preview-post my-first-post
```

The preview serves a temporary build at `http://127.0.0.1:8000/` and rebuilds changed inputs on HTML refresh. The optional `--preview-post` includes one named draft locally. The Pages workflow builds from `main` and uploads the generated site directory.

## Architecture

- `config.json` holds homepage content, project and publication entries, and navigation.
- `blog_src/<slug>/post.md` holds each article's YAML front matter and Markdown body. Article-local images belong alongside it, normally under `images/`. A directory named `<slug>` produces `blog/<slug>.html`.
- Only articles explicitly marked `draft: false` are discovered for publication. Underscore-prefixed directories are reserved for templates and unpublished material.
- `blog_content.py` discovers articles, validates metadata and media references, and renders Markdown, including tables and fenced code blocks.
- `build.py` renders the homepage, blog listing, and article pages. It contains the shared page styles and navigation. Edit the source files to change the site.
- `assets/` contains shared site images and videos. `app/` is the ignored legacy version.
