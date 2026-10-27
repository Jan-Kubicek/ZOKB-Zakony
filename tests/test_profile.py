from auditor.steps.profile import size_class


def test_size_classes():
    assert size_class(5, 1e6, None) == "micro"
    assert size_class(30, 5e6, None) == "small"
    assert size_class(120, 18e6, 15e6) == "medium"
    assert size_class(400, 90e6, 80e6) == "large"
    assert size_class(None, None, None) is None
