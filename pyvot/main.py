from collections.abc import Generator
from sqlite3 import Connection, Row, connect
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape

from pyvot.olap import pivot_table, table_info

app = FastAPI()
app.mount("/static", StaticFiles(directory="pyvot/static", html=True), name="static")
templates = Jinja2Templates(
    env=Environment(
        loader=FileSystemLoader("pyvot/templates"),
        autoescape=select_autoescape(),
        trim_blocks=True,
        lstrip_blocks=True,
    )
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: Exception):
    print(await request.form())
    print(exc)
    return PlainTextResponse("", status_code=400)


def _connect() -> Generator[Connection, None, None]:
    with connect("elections.db", check_same_thread=False) as conn:
        conn.row_factory = Row
        yield conn


def _template_response(
    request: Request,
    rows: list[str],
    cols: list[str],
    measures: list[str],
    conn: Connection,
    template_name: str,
) -> HTMLResponse:
    context = {
        "rows": rows,
        "cols": cols,
        "measures": measures,
        "rest": sorted(
            {
                item["name"]
                for item in table_info(conn=conn, table="house_precinct_general")
                if item["type"] == "TEXT"
            }.difference(rows + cols + measures)
        ),
        **(
            pivot_table(
                conn=conn,
                table="house_precinct_general",
                rows=rows,
                cols=cols,
                measures=dict.fromkeys(measures, sum),
                format="{:d}",
            )
        ),
    }
    return templates.TemplateResponse(request, template_name, context)


@app.get("/", response_class=HTMLResponse)
async def root(
    request: Request,
    rows: Annotated[list[str], Form()],
    cols: Annotated[list[str], Form()],
    measures: Annotated[list[str], Form()],
    conn: Annotated[Connection, Depends(_connect)],
):
    return _template_response(
        request, rows, cols, measures or ["Votes"], conn, "index.html"
    )


@app.post("/table", response_class=HTMLResponse)
async def table(
    request: Request,
    rows: Annotated[list[str], Form()],
    cols: Annotated[list[str], Form()],
    measures: Annotated[list[str], Form()],
    conn: Annotated[Connection, Depends(_connect)],
):
    return _template_response(
        request, rows, cols, measures, conn, "fragments/body.html"
    )


def start(name: str = "pyvot.main:app"):
    uvicorn.run(name, host="0.0.0.0", port=8001, reload=True)


if __name__ == "__main__":
    start("main:app")
