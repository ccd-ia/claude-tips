# When to Mock

Mock at **system boundaries** only:

- External APIs (payment, shipping line, customs)
- Databases (sometimes - prefer test DB)
- Time/randomness
- File system (sometimes)

Don't mock:

- Your own classes/modules
- Internal collaborators
- Anything you control

## Designing for Mockability

At system boundaries, design interfaces that are easy to mock:

**1. Use dependency injection**

Pass external dependencies in rather than creating them internally:

```python
# Easy to mock
def process_vessel(vessel, db_conn):
    cur = db_conn.cursor()
    cur.execute(
        "INSERT INTO vessel_visits (imo, berth_id) VALUES (%s, %s)",
        (vessel.imo, vessel.berth_id),
    )
    db_conn.commit()

# Hard to mock
def process_vessel(vessel):
    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO vessel_visits (imo, berth_id) VALUES (%s, %s)",
        (vessel.imo, vessel.berth_id),
    )
    conn.commit()
```

**2. Prefer specific functions over generic ones**

Create specific functions for each external operation instead of one generic function with conditional logic:

```python
# GOOD: Each function is independently mockable
class PortAPI:
    def get_vessel(self, imo: str) -> dict:
        return httpx.get(f"{self.base_url}/vessels/{imo}").json()

    def get_berth_schedule(self, berth_id: int) -> dict:
        return httpx.get(f"{self.base_url}/berths/{berth_id}/schedule").json()

    def submit_manifest(self, data: dict) -> dict:
        return httpx.post(f"{self.base_url}/manifests", json=data).json()

# BAD: Mocking requires conditional logic inside the mock
class PortAPI:
    def request(self, endpoint: str, method: str = "GET", data: dict = None) -> dict:
        return httpx.request(method, f"{self.base_url}/{endpoint}", json=data).json()
```

The specific-function approach means:
- Each mock returns one specific shape
- No conditional logic in test setup
- Easier to see which endpoints a test exercises
- Type safety per function signature
