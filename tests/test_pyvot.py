from sqlite3 import Row, connect

import pytest
from fastapi.testclient import TestClient

from pyvot.main import TABLE, _connect, app
from pyvot.olap import pivot_table

ROWS = [
    ("NY", "DEMOCRAT", "ELECTION DAY", 10, 0.5),
    ("NY", "REPUBLICAN", "ELECTION DAY", 7, 0.25),
    ("NY", "DEMOCRAT", "ABSENTEE", 3, 0.25),
    ("NJ", "REPUBLICAN", "ELECTION DAY", 5, 1.0),
    ("NJ", "", "ABSENTEE", 1, None),
]


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "test.db"
    with connect(path) as conn:
        conn.execute(
            f"CREATE TABLE {TABLE} "
            "(state TEXT, party_simplified TEXT, mode TEXT, votes INTEGER, share REAL)"
        )
        conn.executemany(f"INSERT INTO {TABLE} VALUES (?, ?, ?, ?, ?)", ROWS)
    return path


@pytest.fixture
def conn(db_path):
    with connect(db_path) as conn:
        conn.row_factory = Row
        yield conn


@pytest.fixture
def client(db_path):
    def override():
        with connect(db_path, check_same_thread=False) as conn:
            conn.row_factory = Row
            yield conn

    app.dependency_overrides[_connect] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


def _values(result):
    return [[cell["formatted"] for cell in row] for row in result["values"]]


def test_single_measure(conn):
    result = pivot_table(conn, TABLE, ["state"], ["party_simplified"], {"votes": sum})
    assert [c["value"] for c in result["col_labels"]["Party_Simplified"]] == [
        "Democrat",
        "Other",
        "Republican",
    ]
    assert [r["value"] for r in result["row_labels"]["State"]] == ["Nj", "Ny"]
    assert _values(result) == [["", "1", "5"], ["13", "", "7"]]


def test_two_measures_stay_aligned(conn):
    result = pivot_table(
        conn, TABLE, ["state"], ["party_simplified"], {"votes": sum, "share": sum}
    )
    assert [c and c["value"] for c in result["col_labels"]["Measure"]] == [
        "Share",
        None,
        None,
        "Votes",
        None,
        None,
    ]
    assert _values(result) == [
        ["", "", "1.00", "", "1", "5"],
        ["0.75", "", "0.25", "13", "", "7"],
    ]


def test_no_cols_uses_measure_header(conn):
    result = pivot_table(conn, TABLE, ["state", "mode"], [], {"votes": sum})
    assert list(result["col_labels"]) == ["Measure"]
    assert _values(result) == [["1"], ["5"], ["3"], ["17"]]


@pytest.mark.parametrize(
    ("rows", "measures"),
    [(['state", sqlite_version() AS "x'], {"votes": sum}), (["state"], {"mode": sum})],
)
def test_rejects_unknown_columns(conn, rows, measures):
    with pytest.raises(ValueError):
        pivot_table(conn, TABLE, rows, [], measures)


def test_landing_page_has_default_view(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "13" in response.text
    assert "unpkg" not in response.text


def test_table_accepts_missing_fields(client):
    response = client.post("/table", data={"rows": "state"})
    assert response.status_code == 200
    assert '<option value="votes">' in response.text
    assert '<option value="mode">' in response.text


def test_table_rejects_injection(client):
    response = client.post(
        "/table", data={"rows": "(SELECT sqlite_version())", "measures": "votes"}
    )
    assert response.status_code == 400


def test_missing_database_is_unavailable_and_not_created(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    response = TestClient(app).get("/")
    assert response.status_code == 503
    assert not (tmp_path / "elections.db").exists()


def test_existing_database_is_served(db_path, monkeypatch):
    monkeypatch.chdir(db_path.parent)
    monkeypatch.setattr("pyvot.main.DATABASE", db_path.name)
    assert TestClient(app).get("/").status_code == 200
