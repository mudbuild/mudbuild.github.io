# mudbuild.github.io

The site of [mudskipper](https://github.com/flicksell/mudskipper) (`mud`), a build tool for C and C++: https://mudbuild.github.io. Static pages, made with Astro and Starlight, that load nothing from elsewhere.

| Page | Comes from |
|---|---|
| The landing page | [src/pages/index.astro](src/pages/index.astro) |
| The documents | `README.md` and `docs/*.md` of [mudskipper](https://github.com/flicksell/mudskipper) |
| The list of libraries, and a page for each | [mudskipper-index](https://github.com/flicksell/mudskipper-index), the mud index |

To correct a document or what is said of a library, change it there. "Improve this page" on a library's page leads to the file.

## Build

You need Node 22.23 or newer, Python 3.11 or newer, and a clone of both repositories. The index needs its history, which says when each version was added.

```sh
git clone https://github.com/flicksell/mudskipper ../mudskipper
git clone https://github.com/flicksell/mudskipper-index mud-index
export MUDSKIPPER=../mudskipper
npm ci
npm run build                 # into dist/
npm run check                 # links, libraries, commands, contrast, search
npm run check:reproducible    # two builds, same bytes
```

`dist/index.html` opens from the disk. Only the search through the documents needs a server:

```sh
python3 -m http.server --directory dist 8000
```

## Settings

They are in `site.json`. A variable replaces one for a single build:

| Setting | Variable | What it is |
|---|---|---|
| `origin`, `base` | `SITE_BASE` | The site's address, and the path it is served under |
| `url` | | The repository of the site |
| `tool` | `MUDSKIPPER` | The clone of mudskipper, from this folder, and its address |
| `index` | `INDEX` | The same for the mud index |

`SOURCE_DATE_EPOCH` is the time of the build, in seconds. Without it, the time of the newest commit is used.

## How it is put together

1. `npm run data` runs [data/build_data.py](data/build_data.py), which writes `.data/`: the order of the documents, a file for each library ([data/library_data.py](data/library_data.py)), and the facts on the landing page: the number of libraries, the version and the install commands.
2. Astro makes the pages. [src/content.config.ts](src/content.config.ts) reads the documents and the libraries, and [src/styles/site.css](src/styles/site.css) has all styles.
3. [integrations/relative-links.mjs](integrations/relative-links.mjs) makes the links relative, so that the site works under any path.
4. [checks/](checks/) looks at the result.

`data/upstream.json` holds what GitHub says of the libraries' repositories. `python3 data/fetch_upstream.py` writes it anew.

The logo is [brand/mark.svg](brand/mark.svg). `public/social.png`, the picture that a link to the site shows, is `brand/social.html` at 1200 by 630.

## Deploy

[deploy.yml](.github/workflows/deploy.yml) builds, checks and deploys on a push to `main`, by hand, and once an hour when one of the three repositories has changed. It compares their newest commits with those in the site's `/build.json`. On another branch, a run by hand builds and checks without deploying. Another repository can start it with a token that may write to this one:

```sh
gh api repos/mudbuild/mudbuild.github.io/dispatches -f event_type=sources-changed
```

The repository's Pages settings must name GitHub Actions as the source.

## Writing for the landing page

The reader is a C or C++ programmer who was told to open the link and knows nothing about `mud`. Each sentence makes sense alone, in plain words, and is true of the newest version. The page is about building without writing CMake; a CMake project that adopts `mud` step by step has one short section. The page stays within about three screens: the rest is in the documents.
