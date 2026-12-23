# The website of Rattle

This is the source of <https://rattle-foundation.github.io>, the website of [rattle-foundation/rattle](https://github.com/rattle-foundation/rattle), an independent community project that isn't affiliated with Anthropic.

It is plain HTML and one style sheet. The only script is `static/try/try.js`, on the page `/check/`, which runs the AnTT proof checker in a worker of the visitor's tab; `check.py` allows that script and no other. A page loads nothing from another server.

| File | What it is |
|---|---|
| `pages/` | The text of each page |
| `site.toml` | The current release and its sizes. A new release changes this file |
| `static/` | Style, fonts, logo |
| `build.py` | Puts the pages together into `out/` |
| `check.py` | Looks for broken links, missing titles and the like |
| `static/try/` | The script and worker of the check page. `antt.wasm.gz` and `std.bin.gz` (the checker and its library) are built from the repository and are not in git: `antt/tools/wasm/` builds them |
| `tests/try.mjs` | Drives the check page in Chrome, Firefox and Safari's engine: no answer but the checker's own exit 0 shows "Accepted" |
| `layout.py` | Measures every page in Chrome at 16 widths, from a small phone to a wide screen |

To see a change, you need Python 3.11 or newer:

```sh
python build.py
python check.py --links
python layout.py
python -m http.server --directory out
```

Every number and every compiler output on the pages has to come from a real run or from the repository. Pull requests are welcome, a typo included.

The text and code are under [Apache 2.0](LICENSE), the fonts under the [SIL Open Font License](static/fonts/LICENSE.txt).

## Open a proof in the editor

Append `#proof=` and the result of `encodeURIComponent(source)` to `/check/`.
For example, a link to [a small proof with a hole](https://rattle-foundation.github.io/check/#proof=id%20%3A%20%28A%20%3A%20Type%200%29%20%E2%86%92%20A%20%E2%86%92%20A%0Aid%20A%20x%20%3D%20%3Fgoal) fills the editor. Only Check starts the checker.
The fragment stays in the browser. Anyone with the link can read the proof,
and the browser may save it in history. Keep the encoded fragment within
8,000 characters including the hash. Extra fields such as Rattle Shed's
`&lesson=` are ignored.
