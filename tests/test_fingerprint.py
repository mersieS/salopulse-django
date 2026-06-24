from salopulse_django.local_fingerprint import fingerprint


def test_numbers_and_strings_normalized():
    a = fingerprint("SELECT * FROM users WHERE id = 5")
    b = fingerprint("SELECT * FROM users WHERE id = 42")
    assert a == b
    assert "?" in a


def test_string_literals_normalized():
    a = fingerprint("SELECT * FROM users WHERE name = 'alice'")
    b = fingerprint("SELECT * FROM users WHERE name = 'bob'")
    assert a == b


def test_in_clause_normalized():
    a = fingerprint("SELECT * FROM t WHERE id IN (1, 2, 3)")
    b = fingerprint("SELECT * FROM t WHERE id IN (9, 8)")
    assert a == b
    assert "in (?)" in a


def test_whitespace_collapsed():
    assert fingerprint("SELECT   *\n  FROM t") == "select * from t"
