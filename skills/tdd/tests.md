# Good and Bad Tests

## Good Tests

**Integration-style**: Test through real interfaces, not mocks of internal parts.

```python
# GOOD: Tests observable behavior
def test_container_can_be_assigned_to_yard_block_with_available_capacity(db_conn):
    yard_block = create_yard_block(db_conn, capacity=100)
    container = create_container(db_conn, size_teu=2)
    result = assign_container(db_conn, container, yard_block)
    assert result.status == "assigned"
```

Characteristics:

- Tests behavior users/callers care about
- Uses public API only
- Survives internal refactors
- Describes WHAT, not HOW
- One logical assertion per test

## Bad Tests

**Implementation-detail tests**: Coupled to internal structure.

```python
# BAD: Tests implementation details
def test_assign_container_calls_yard_service_update_block(monkeypatch):
    mock_yard = Mock()
    monkeypatch.setattr("app.services.yard_service", mock_yard)
    assign_container(db_conn, container, yard_block)
    mock_yard.update_block.assert_called_once_with(yard_block.id)
```

Red flags:

- Mocking internal collaborators
- Testing private methods
- Asserting on call counts/order
- Test breaks when refactoring without behavior change
- Test name describes HOW not WHAT
- Verifying through external means instead of interface

```python
# BAD: Bypasses interface to verify
def test_register_vessel_saves_to_database(db_conn):
    register_vessel(db_conn, name="Ever Given", imo="9811000")
    cur = db_conn.cursor()
    cur.execute("SELECT * FROM vessels WHERE name = %s", ("Ever Given",))
    row = cur.fetchone()
    assert row is not None

# GOOD: Verifies through interface
def test_register_vessel_makes_vessel_retrievable(db_conn):
    vessel = register_vessel(db_conn, name="Ever Given", imo="9811000")
    retrieved = get_vessel(db_conn, vessel.id)
    assert retrieved.name == "Ever Given"
```
