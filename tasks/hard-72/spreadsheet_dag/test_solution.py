from solution import Spreadsheet


def test_formulas_and_ranges():
    s = Spreadsheet()
    s.set_cell("A1", 10)
    s.set_cell("A2", 20)
    s.set_cell("B1", 30)
    s.set_cell("B2", 40)
    s.set_cell("C1", "=SUM(A1:B2)")
    s.set_cell("C2", "=AVG(A1:B2) + MAX(A1:B2) - MIN(A1:B2)")
    assert s.get_value("C1") == 100.0
    assert s.get_value("C2") == 55.0


def test_incremental_recalc_only_dirty():
    s = Spreadsheet()
    s.set_cell("A1", 1)
    s.set_cell("A2", "=A1 * 2")
    s.set_cell("B1", 5)
    s.set_cell("B2", "=B1 + 10")
    before = s.recalc_count()
    s.set_cell("A1", 10)
    assert s.get_value("A2") == 20.0
    assert s.get_value("B2") == 15.0
    assert s.recalc_count() - before == 1  # only A2 recalculated
    # Replacing a formula must detach its old dependencies.
    s.set_cell("A2", "=B1 + 1")
    s.set_cell("C1", "=A2 + B2")
    assert s.get_value("C1") == 21
    before = s.recalc_count()
    s.set_cell("A1", 99)
    assert s.get_value("C1") == 21
    assert s.recalc_count() == before
    s.set_cell("b1", 7)
    assert s.get_value("C1") == 25


def test_cycle_detection_and_recovery():
    s = Spreadsheet()
    s.set_cell("A1", "=B1 + 1")
    s.set_cell("B1", "=A1 + 1")
    s.set_cell("C1", "=B1 * 2")
    assert s.get_value("A1") == "#CYCLE!"
    assert s.get_value("B1") == "#CYCLE!"
    assert s.get_value("C1") == "#CYCLE!"
    # Break cycle -> recovers cleanly
    s.set_cell("B1", 10)
    assert s.get_value("A1") == 11.0
    assert s.get_value("C1") == 20.0


def test_div_zero_propagation():
    s = Spreadsheet()
    s.set_cell("A1", 0)
    s.set_cell("B1", "=10 / A1")
    s.set_cell("C1", "=B1 + 5")
    assert s.get_value("B1") == "#DIV/0!"
    assert s.get_value("C1") == "#DIV/0!"
    s.set_cell("A1", 2)
    assert s.get_value("C1") == 10.0
