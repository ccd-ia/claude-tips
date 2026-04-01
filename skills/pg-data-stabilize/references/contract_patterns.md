# Contract Patterns Reference

Common data contract patterns and their PostgreSQL-native implementations.

## Check Types

### not_null
Column must have a non-empty value.
```sql
select contracts.add_contract('clean.entities', 'name', 'not_null',
    '{}', 'Entity name is required');
```

### range
Numeric value must be within bounds. Supports `min`, `max`, or both.
```sql
select contracts.add_contract('clean.contenedores', 'weight_kg', 'range',
    '{"min": 0, "max": 50000}', 'Container weight 0-50,000 kg');

-- One-sided range
select contracts.add_contract('clean.contenedores', 'dwell_hours', 'range',
    '{"min": 0}', 'Dwell time cannot be negative');
```

### regex
Value must match a regular expression pattern.
```sql
-- Mexican CURP format
select contracts.add_contract('clean.personas', 'curp', 'regex',
    '{"pattern": "^[A-Z]{4}\\d{6}[HM][A-Z]{5}[A-Z0-9]\\d$"}',
    'Valid CURP format');

-- ISO date
select contracts.add_contract('clean.events', 'fecha', 'regex',
    '{"pattern": "^\\d{4}-\\d{2}-\\d{2}"}',
    'Date in YYYY-MM-DD format');

-- Port code (5-letter UN/LOCODE)
select contracts.add_contract('clean.shipments', 'port_code', 'regex',
    '{"pattern": "^[A-Z]{5}$"}',
    'UN/LOCODE port format');
```

### allowed_values
Value must be in a predefined set. Good for categorical columns.
```sql
select contracts.add_contract('clean.contenedores', 'status', 'allowed_values',
    '{"values": ["arrived", "inspected", "released", "departed"]}',
    'Valid container statuses');

-- Mexican states
select contracts.add_contract('clean.locations', 'estado', 'allowed_values',
    '{"values": ["AGU","BCN","BCS","CAM","CHP","CHH","CMX","COA","COL",
      "DUR","GUA","GRO","HID","JAL","MEX","MIC","MOR","NAY","NLE","OAX",
      "PUE","QUE","ROO","SLP","SIN","SON","TAB","TAM","TLA","VER","YUC","ZAC"]}',
    'Valid Mexican state abbreviation');
```

### numeric
Value must be castable to numeric. Catches non-numeric values in columns
that should contain numbers.
```sql
select contracts.add_contract('clean.financial', 'monto', 'numeric',
    '{}', 'Amount must be a valid number');
```

### date_format
Value must be castable to a date.
```sql
select contracts.add_contract('clean.events', 'event_date', 'date_format',
    '{}', 'Must be a valid date');
```

### min_length / max_length
String length constraints.
```sql
select contracts.add_contract('clean.entities', 'rfc', 'min_length',
    '{"min": 12}', 'RFC must be at least 12 characters');
select contracts.add_contract('clean.entities', 'rfc', 'max_length',
    '{"max": 13}', 'RFC must be at most 13 characters');
```

## Custom SQL Contracts

For complex validations, use `custom_sql` check type. The SQL must return
boolean `true` for passing rows.

```sql
-- Cross-column validation: departure must be after arrival
select contracts.add_contract('clean.contenedores', '*', 'custom_sql',
    '{"sql": "departure_time > arrival_time OR departure_time IS NULL"}',
    'Departure must be after arrival');

-- Referential integrity without formal foreign key
select contracts.add_contract('clean.events', 'entity_source_id', 'custom_sql',
    '{"sql": "entity_source_id IN (SELECT source_id FROM ontology.entities)"}',
    'Entity must exist in ontology');
```

## PostgreSQL DOMAINs

For reusable type contracts, define PostgreSQL DOMAINs:

```sql
-- Mexican RFC
create domain contracts.rfc_type as text
    check (value ~ '^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$');

-- Mexican phone number
create domain contracts.phone_mx as text
    check (value ~ '^\+?52?\d{10}$');

-- Positive money amount
create domain contracts.money_positive as numeric
    check (value >= 0);

-- UN/LOCODE port code
create domain contracts.port_code as text
    check (value ~ '^[A-Z]{5}$');

-- Usage in clean table DDL:
create table clean.shipments (
    id serial primary key,
    shipper_rfc contracts.rfc_type,
    origin_port contracts.port_code,
    amount contracts.money_positive
);
```

## Severity Levels

- **`error`**: Row fails validation. Not promoted to clean. Logged in violations.
- **`warning`**: Row is suspicious but still promoted. Logged for review.

Use warnings for soft expectations (e.g., "weight usually < 30,000")
and errors for hard constraints (e.g., "arrival_time cannot be null").

## Typical Contract Development Flow

1. Run `lineage.column_profile` to see value distributions
2. Identify columns that need contracts
3. Start with `not_null` and `numeric`/`date_format` for type safety
4. Add `range` based on observed distributions (with generous bounds)
5. Add `allowed_values` for categorical columns
6. Add `regex` for formatted identifiers (CURP, RFC, port codes)
7. Add `custom_sql` for cross-column or referential checks
8. Run validation on existing clean data to establish baseline
9. Tighten contracts iteratively as more deliveries arrive
