# pyvot

A small web app for building pivot tables over a SQLite table, in the
spirit of [PivotTable.js](https://pivottable.js.org/). Pick row and column
dimensions (text columns) and one or more measures (numeric columns, summed);
the table updates in place via [htmx](https://htmx.org/). Aggregation happens
in SQLite, so it stays responsive on a few million rows.

The bundled dataset is the MIT Election Lab precinct-level U.S. House results.

## Live demo

[![pyvot demo](docs/demo.png)](https://bur.gy/pyvot/)

**[Try it in your browser →](https://bur.gy/pyvot/)** No server needed:
the same FastAPI app runs under [Pyodide](https://pyodide.org/) in a Web
Worker, and a Service Worker routes the page's HTTP requests to it. The demo
uses a county-level aggregate of the data (~21k rows) to keep the download
small. The first load fetches Python and its packages (~16 MB), so give it a
few seconds. (GitHub READMEs can't embed iframes, so this is a link.)

## Run

Requires [uv](https://docs.astral.sh/uv/).

```sh
uv run scripts/install.py   # load HOUSE_precinct_general.tab.gz into elections.db
uv run python -m pyvot.main # serve on http://localhost:8001
```

The initial view can be set from the URL, e.g.
`http://localhost:8001/?rows=state&rows=mode&cols=party_simplified&measures=votes`.

## Develop

```sh
uv run pytest
uv run ty check
uvx ruff check
uv run scripts/build_demo.py  # build the Pyodide demo into _site/
```

To try the demo locally, serve `_site/` over HTTP (Service Workers need
`http://localhost` or HTTPS), e.g. `python -m http.server -d _site`.
