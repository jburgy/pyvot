from collections.abc import Callable
from itertools import groupby
from sqlite3 import Connection, Row

from jinja2 import DictLoader, Environment

NUMERIC_TYPES = frozenset({"INTEGER", "REAL"})

_ENV = Environment(
    trim_blocks=True,
    lstrip_blocks=True,
    loader=DictLoader(
        {
            "table_info": "PRAGMA table_info({{ table|ident }})",
            "query": """
            {% set comma = ", " %}
            SELECT
                {% for dimension in dimensions %}
                {{ dimension|ident }},
                {% endfor %}
                {% set outer = joiner(comma) %}
                {% for measure, aggfunc in measures.items() %}
                {{ outer() }}{{ aggfunc.__name__ }}({{ measure|ident }}) AS {{ measure|ident }}
                {% endfor %}
            FROM (
                SELECT
                    {% for dimension in dimensions %}
                    IFNULL(NULLIF({{ dimension|ident }}, ''), 'OTHER') AS {{ dimension|ident }},
                    {% endfor %}
                    {% set inner = joiner(comma) %}
                    {% for measure in measures %}
                    {{ inner() }}{{ measure|ident }}
                    {% endfor %}
                FROM {{ table|ident }}
            ) AS t
            {% if dimensions %}
            GROUP BY {% for d in dimensions %}{{ d|ident }}{{ comma if not loop.last }}{% endfor %}
            ORDER BY {% for d in dimensions %}{{ d|ident }}{{ comma if not loop.last }}{% endfor %}
            {% endif %}
            """,
        }
    ),
)
# Names are validated against PRAGMA table_info before use; quoting is a second line of defense.
_ENV.filters["ident"] = lambda name: '"' + str(name).replace('"', '""') + '"'


def table_info(conn: Connection, table: str) -> list[Row]:
    return conn.execute(_ENV.get_template("table_info").render(table=table)).fetchall()


type Key = tuple[str, ...]


def _pivot(
    items: list[Row],
    measures: dict[str, Callable],
    rows: list[str],
    cols: list[str],
) -> tuple[list[Key], list[Key], list[list[float | None]]]:
    prefix_measure = len(measures) > 1 or not cols
    row_keys: dict[Key, None] = {}
    col_keys: set[Key] = set()
    cells: dict[tuple[Key, Key], float | None] = {}
    for item in items:
        row_key = tuple(item[name] for name in rows)
        col_key = tuple(item[name] for name in cols)
        row_keys.setdefault(row_key)
        for measure in measures:
            key = (measure, *col_key) if prefix_measure else col_key
            col_keys.add(key)
            cells[row_key, key] = item[measure]

    sorted_cols = sorted(col_keys)
    return (
        list(row_keys),
        sorted_cols,
        [[cells.get((r, c)) for c in sorted_cols] for r in row_keys],
    )


def _compress(names: list[str], keys: list[Key], span_name: str) -> dict:
    """Header cells per level; repeated labels collapse into one spanning cell."""
    levels = {}
    for depth, name in enumerate(names):
        cells: list[dict | None] = []
        for prefix, group in groupby(key[: depth + 1] for key in keys):
            span = sum(1 for _ in group)
            cells.append({span_name: span, "value": prefix[-1].title()})
            cells.extend([None] * (span - 1))
        levels[name.title()] = cells
    return levels


def _format(value: float | None) -> str:
    if value is None:
        return ""
    if isinstance(value, int):
        return f"{value:,d}"
    return f"{value:,.2f}"


def pivot_table(
    conn: Connection,
    table: str,
    rows: list[str],
    cols: list[str],
    measures: dict[str, Callable],
) -> dict:
    info = table_info(conn=conn, table=table)
    if not info:
        raise ValueError(f"unknown table {table!r}")
    dimensions = {item["name"] for item in info if item["type"] == "TEXT"}
    numeric = {item["name"] for item in info if item["type"] in NUMERIC_TYPES}
    if unknown := set(rows + cols) - dimensions:
        raise ValueError(f"unknown dimensions {sorted(unknown)}")
    if unknown := set(measures) - numeric:
        raise ValueError(f"unknown measures {sorted(unknown)}")

    if not rows or not measures:
        return {"col_labels": {}, "row_labels": {}, "values": []}

    query = _ENV.get_template("query").render(
        table=table, dimensions=rows + cols, measures=measures
    )
    row_keys, col_keys, values = _pivot(
        conn.execute(query).fetchall(), measures, rows, cols
    )
    col_names = (["measure"] if len(measures) > 1 or not cols else []) + cols

    return {
        "col_labels": _compress(col_names, col_keys, "colspan"),
        "row_labels": _compress(rows, row_keys, "rowspan"),
        "values": [
            [{"value": value, "formatted": _format(value)} for value in row]
            for row in values
        ],
    }


if __name__ == "__main__":
    from pprint import pprint
    from sqlite3 import connect

    with connect("elections.db") as conn:
        conn.row_factory = Row
        pprint(
            pivot_table(
                conn=conn,
                table="house_precinct_general",
                rows=["state"],
                cols=["party_simplified"],
                measures={"votes": sum},
            )
        )
