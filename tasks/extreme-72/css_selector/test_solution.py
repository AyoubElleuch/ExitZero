from solution import query_selector_all, selector_specificity


def _dom():
    return {
        "tag": "div", "id": "app", "classes": ["root"], "attrs": {},
        "children": [
            {"tag": "h1", "id": "title", "classes": ["hero"], "attrs": {"data-role": "heading"}, "children": []},
            {"tag": "ul", "id": None, "classes": ["list"], "attrs": {}, "children": [
                {"tag": "li", "id": None, "classes": ["item", "active"], "attrs": {"data-k": "alpha-1"}, "children": []},
                {"tag": "li", "id": None, "classes": ["item"], "attrs": {"data-k": "beta-2"}, "children": []},
                {"tag": "li", "id": None, "classes": ["item", "disabled"], "attrs": {"data-k": "alpha-3"}, "children": []},
            ]},
            {"tag": "p", "id": "foot", "classes": [], "attrs": {}, "children": []},
        ],
    }


def test_basic_and_attribute_selectors():
    dom = _dom()
    assert [n["attrs"]["data-k"] for n in query_selector_all(dom, "li[data-k^=alpha]")] == ["alpha-1", "alpha-3"]
    assert [n["id"] for n in query_selector_all(dom, "#title, #foot")] == ["title", "foot"]


def test_combinators_child_and_siblings():
    dom = _dom()
    assert [n["tag"] for n in query_selector_all(dom, "#app > ul > li.active + li")] == ["li"]
    assert [n["attrs"]["data-k"] for n in query_selector_all(dom, "li.active ~ li")] == ["beta-2", "alpha-3"]


def test_nth_child_and_not_pseudo():
    dom = _dom()
    assert [n["attrs"]["data-k"] for n in query_selector_all(dom, "li:nth-child(2n+1)")] == ["alpha-1", "alpha-3"]
    assert [n["attrs"]["data-k"] for n in query_selector_all(dom, "li:not(.disabled)")] == ["alpha-1", "beta-2"]


def test_specificity_calculation():
    assert selector_specificity("#app > ul.list li:not(.disabled)") == (1, 2, 2)
    assert selector_specificity("* > div#x[data-a=1]:first-child") == (1, 2, 1)
