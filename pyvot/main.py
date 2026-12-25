from collections.abc import Generator
from pathlib import Path
from sqlite3 import Connection, OperationalError, Row, connect
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from pyvot.olap import NUMERIC_TYPES, pivot_table, table_info

HERE = Path(__file__).parent
TABLE = "house_precinct_general"
DATABASE = "elections.db"
DEFAULT_VIEW = (["state"], ["party_simplified"], ["votes"])

app = FastAPI()
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(
    env=Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=select_autoescape(),
        trim_blocks=True,
        lstrip_blocks=True,
    )
)


def _connect() -> Generator[Connection, None, None]:
    # read-only so that a missing database is an error rather than a new empty file
    try:
        conn = connect(f"file:{DATABASE}?mode=ro", uri=True, check_same_thread=False)
    except OperationalError as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    conn.row_factory = Row
    with conn:
        yield conn


def _template_response(
    request: Request,
    rows: list[str],
    cols: list[str],
    measures: list[str],
    conn: Connection,
    template_name: str,
) -> HTMLResponse:
    info = table_info(conn=conn, table=TABLE)
    try:
        pivot = pivot_table(
            conn=conn,
            table=TABLE,
            rows=rows,
            cols=cols,
            measures=dict.fromkeys(measures, sum),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    context = {
        "rows": rows,
        "cols": cols,
        "measures": measures,
        "dimension_options": sorted(
            {item["name"] for item in info if item["type"] == "TEXT"} - set(rows + cols)
        ),
        "measure_options": sorted(
            {item["name"] for item in info if item["type"] in NUMERIC_TYPES}
            - set(measures)
        ),
        **pivot,
    }
    return templates.TemplateResponse(request, template_name, context)


@app.get("/", response_class=HTMLResponse)
async def root(
    request: Request,
    conn: Annotated[Connection, Depends(_connect)],
    rows: Annotated[list[str] | None, Query()] = None,
    cols: Annotated[list[str] | None, Query()] = None,
    measures: Annotated[list[str] | None, Query()] = None,
):
    if rows is None and cols is None and measures is None:
        rows, cols, measures = DEFAULT_VIEW
    return _template_response(
        request, rows or [], cols or [], measures or [], conn, "index.html"
    )


@app.post("/table", response_class=HTMLResponse)
async def table(
    request: Request,
    conn: Annotated[Connection, Depends(_connect)],
    rows: Annotated[list[str] | None, Form()] = None,
    cols: Annotated[list[str] | None, Form()] = None,
    measures: Annotated[list[str] | None, Form()] = None,
):
    return _template_response(
        request, rows or [], cols or [], measures or [], conn, "fragments/body.html"
    )


def start(name: str = "pyvot.main:app"):
    import uvicorn

    uvicorn.run(name, host="0.0.0.0", port=8001, reload=True)


if __name__ == "__main__":
    start()
