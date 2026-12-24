# pyvot

A small web app for building pivot tables over a SQLite table, in the
spirit of [PivotTable.js](https://pivottable.js.org/). Pick row and column
dimensions (text columns) and one or more measures (numeric columns, summed);
the table updates in place via [htmx](https://htmx.org/). Aggregation happens
in SQLite, so it stays responsive on a few million rows.

The bundled dataset is the MIT Election Lab precinct-level U.S. House results.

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
```
