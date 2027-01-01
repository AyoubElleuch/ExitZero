from solution import run_sql


def test_select_where_order_limit():
    tables = {
        "users": [
            {"id": 1, "name": "Alice", "age": 30},
            {"id": 2, "name": "Bob", "age": 22},
            {"id": 3, "name": "Cara", "age": 35},
            {"id": 4, "name": "Dan", "age": 28},
        ]
    }
    res = run_sql("SELECT name, age FROM users WHERE age >= 25 ORDER BY age DESC LIMIT 2 OFFSET 1", tables)
    assert res == [{"name": "Alice", "age": 30}, {"name": "Dan", "age": 28}]


def test_inner_and_left_join():
    tables = {
        "emp": [{"id": 1, "dept_id": 10}, {"id": 2, "dept_id": 20}, {"id": 3, "dept_id": 99}],
        "dept": [{"id": 10, "title": "Eng"}, {"id": 20, "title": "Ops"}],
    }
    inner = run_sql("SELECT emp.id AS eid, dept.title AS dept FROM emp INNER JOIN dept ON emp.dept_id = dept.id ORDER BY eid ASC", tables)
    assert inner == [{"eid": 1, "dept": "Eng"}, {"eid": 2, "dept": "Ops"}]
    left = run_sql("SELECT emp.id AS eid, dept.title AS dept FROM emp LEFT JOIN dept ON emp.dept_id = dept.id ORDER BY eid ASC", tables)
    assert left == [{"eid": 1, "dept": "Eng"}, {"eid": 2, "dept": "Ops"}, {"eid": 3, "dept": None}]


def test_group_by_aggregates_and_having():
    tables = {
        "sales": [
            {"dept": "A", "amt": 10},
            {"dept": "A", "amt": 30},
            {"dept": "B", "amt": 5},
            {"dept": "C", "amt": 50},
        ]
    }
    res = run_sql(
        "SELECT dept, SUM(amt) AS total, COUNT(*) AS cnt FROM sales GROUP BY dept HAVING total >= 20 ORDER BY total DESC",
        tables,
    )
    assert res == [{"dept": "C", "total": 50, "cnt": 1}, {"dept": "A", "total": 40, "cnt": 2}]


def test_null_handling_and_aliases():
    tables = {"items": [{"id": 1, "note": None}, {"id": 2, "note": "ok"}]}
    res = run_sql("SELECT id FROM items WHERE note IS NULL", tables)
    assert res == [{"id": 1}]
    res2 = run_sql("SELECT COUNT(note) AS non_null, COUNT(*) AS all_rows FROM items", tables)
    assert res2 == [{"non_null": 1, "all_rows": 2}]
    rows = {"items": [{"g": "b", "v": 5}, {"g": "b", "v": None},
                      {"g": "a", "v": 5}, {"g": "c", "v": 2}]}
    assert run_sql(
        "SELECT g, COUNT(v) AS n, SUM(v) AS total FROM items "
        "GROUP BY g ORDER BY total DESC, g ASC LIMIT 2 OFFSET 1", rows
    ) == [{"g": "b", "n": 1, "total": 5}, {"g": "c", "n": 1, "total": 2}]
