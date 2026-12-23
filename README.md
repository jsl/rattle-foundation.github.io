# The website of Rattle

This is the source of <https://rattle-foundation.github.io>, the website of [rattle-foundation/rattle](https://github.com/rattle-foundation/rattle), an independent community project that isn't affiliated with Anthropic.

It is plain HTML and one style sheet. There is no JavaScript, and a page loads nothing from another server.

| File | What it is |
|---|---|
| `pages/` | The text of each page |
| `site.toml` | The current release and its sizes. A new release changes this file |
| `static/` | Style, fonts, logo |
| `build.py` | Puts the pages together into `out/` |
| `check.py` | Looks for broken links, missing titles and the like |

To see a change, you need Python 3.11 or newer:

```sh
python build.py
python check.py --links
python -m http.server --directory out
```

Every number and every compiler output on the pages has to come from a real run or from the repository. Pull requests are welcome, a typo included.

The text and code are under [Apache 2.0](LICENSE), the fonts under the [SIL Open Font License](static/fonts/LICENSE.txt).
