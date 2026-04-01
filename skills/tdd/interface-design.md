# Interface Design for Testability

Good interfaces make testing natural:

1. **Accept dependencies, don't create them**

   ```python
   # Testable
   def process_vessel(vessel, db_conn):
       ...

   # Hard to test
   def process_vessel(vessel):
       conn = psycopg2.connect(os.environ["DATABASE_URL"])
       ...
   ```

2. **Return results, don't produce side effects**

   ```python
   # Testable
   def calculate_dwell_fee(container) -> DwellFee:
       return DwellFee(amount=container.days_in_yard * rate_per_day)

   # Hard to test
   def apply_dwell_fee(container) -> None:
       container.balance -= container.days_in_yard * rate_per_day
   ```

3. **Small surface area**
   - Fewer methods = fewer tests needed
   - Fewer params = simpler test setup
