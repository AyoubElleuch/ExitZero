import json
import random
from itertools import permutations
from solution import RGADoc


def test_concurrent_inserts_converge():
    a = RGADoc("A")
    b = RGADoc("B")
    ops_a = [a.local_insert(0, "h"), a.local_insert(1, "i")]
    ops_b = [b.local_insert(0, "y"), b.local_insert(1, "o")]
    for op in ops_b:
        a.apply(op)
    for op in ops_a:
        b.apply(op)
    assert a.text() == b.text()
    assert sorted(a.text()) == sorted("hiyo")
    # Equal clocks break ties by descending replica ID, keeping descendants together.
    assert a.text() == "yohi"


def test_out_of_order_and_idempotence():
    a = RGADoc("A")
    op1 = a.local_insert(0, "X")
    op2 = a.local_insert(1, "Y")
    op3 = a.local_delete(0)
    b = RGADoc("B")
    # Deliver in reverse order + duplicates
    b.apply(op3)
    b.apply(op2)
    b.apply(op1)
    b.apply(op1)
    b.apply(op3)
    assert b.text() == "Y" == a.text()
    # A tombstone can arrive before its target, which still anchors descendants.
    ops = json.loads(json.dumps([op1, op2, op3]))
    for order in permutations(ops):
        replica = RGADoc("C")
        for op in order + order:
            replica.apply(op)
        assert replica.text() == "Y"


def test_concurrent_delete_and_insert():
    a = RGADoc("A")
    init = [a.local_insert(i, c) for i, c in enumerate("abc")]
    b = RGADoc("B")
    for op in init:
        b.apply(op)
    op_del = a.local_delete(1)       # delete 'b'
    op_ins = b.local_insert(2, "!")  # insert '!' after 'b'
    a.apply(op_ins)
    b.apply(op_del)
    assert a.text() == b.text() == "a!c"


def test_randomized_multi_replica_convergence():
    rng = random.Random(99)
    replicas = [RGADoc(f"R{i}") for i in range(4)]
    all_ops = []
    for step in range(40):
        r = replicas[step % 4]
        txt = r.text()
        if txt and rng.random() < 0.3:
            op = r.local_delete(rng.randrange(len(txt)))
        else:
            op = r.local_insert(rng.randint(0, len(txt)), chr(97 + (step % 26)))
        all_ops.append(op)
        # Randomly sync some ops mid-way
        if rng.random() < 0.4:
            target = rng.choice(replicas)
            target.apply(op)
    # Deliver all ops in different random shuffles to every replica
    for r in replicas:
        shuffled = list(all_ops)
        rng.shuffle(shuffled)
        for op in shuffled:
            r.apply(op)
    texts = {r.text() for r in replicas}
    assert len(texts) == 1
