from solution import run_program


def test_mutable_upvalue_counters():
    src = """
    let make = fn(start) {
        let n = start;
        fn(step) { n = n + step; n }
    };
    let c1 = make(10);
    let c2 = make(100);
    c1(1);
    c1(4);
    c2(5);
    c1(0) + c2(0)
    """
    assert run_program(src) == 120


def test_nested_closures_and_shadowing():
    src = """
    let x = 1;
    let outer = fn() {
        let x = 10;
        let mid = fn() {
            let bump = fn() { x = x + 5; x };
            bump() + bump()
        };
        mid() + x
    };
    outer() + x
    """
    # bump() -> 15, bump() -> 20, mid -> 35, outer -> 35 + 20 = 55, total -> 56
    assert run_program(src) == 56


def test_recursion_and_higher_order():
    src = """
    let fib = fn(n) {
        if (n <= 1) { n } else { fib(n - 1) + fib(n - 2) }
    };
    let compose = fn(f, g) { fn(x) { f(g(x)) } };
    let dbl = fn(x) { x * 2 };
    let f = compose(dbl, fib);
    f(8)
    """
    assert run_program(src) == 42
    # Both functions close over the same scope before odd is bound.
    assert run_program("""
        let even = fn(n) { if (n == 0) { 1 } else { odd(n - 1) } };
        let odd = fn(n) { if (n == 0) { 0 } else { even(n - 1) } };
        even(12) * 10 + odd(11)
    """) == 11


def test_while_loop_closure_capture():
    src = """
    let i = 0;
    let f1 = 0;
    let f2 = 0;
    while (i < 2) {
        let snap = i * 10;
        if (i == 0) { f1 = fn() { snap + i }; }
        else { f2 = fn() { snap + i }; }
        i = i + 1;
    };
    f1() + f2()
    """
    # At call time i == 2; f1 has snap=0 -> 2, f2 has snap=10 -> 12; total 14
    assert run_program(src) == 14
