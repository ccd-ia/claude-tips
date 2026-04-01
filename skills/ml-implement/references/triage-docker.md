# Triage Docker Patterns

## Building the Image

There is **no official Triage Docker image**. Build your own from `python-slim` + `uv`.

```bash
# Build from the template Dockerfile
docker build -f Dockerfile.triage -t triage:local .

# Tag for your project
docker tag triage:local triage:v5.3.0
```

The `Dockerfile.triage` template in `templates/` installs Triage via `uv pip install`
on `python:3.10-slim` with all required system dependencies (libpq, GEOS, GDAL).

### Pinning versions

Always pin `TRIAGE_VERSION` in the Dockerfile for reproducibility:

```bash
docker build --build-arg TRIAGE_VERSION=5.3.0 -f Dockerfile.triage -t triage:5.3.0 .
```

## Common Operations

### Run full experiment
```bash
docker compose --profile triage run --rm triage experiment /app/experiment_config.yaml
```

### Generate matrices only (skip training)
```bash
docker compose --profile triage run --rm triage experiment /app/experiment_config.yaml --matrix-only
```

### Run with specific model groups
```bash
docker compose --profile triage run --rm triage experiment /app/experiment_config.yaml \
  --model-group-ids 1,2,3
```

### Interactive shell for debugging
```bash
docker compose --profile triage run --rm --entrypoint bash triage
# Inside container:
triage experiment /app/experiment_config.yaml --validate-only
psql $DATABASE_URL
```

### Run Audition (model selection)
```bash
docker compose --profile triage run --rm triage audition \
  --metric precision@10_pct \
  --metric-filters "metric_value > 0.3" \
  --selection-rules "best_avg_metric" \
  --output /app/data/audition_results.csv
```

## Troubleshooting

### Memory issues with large feature matrices
```yaml
# docker-compose.yaml
services:
  triage:
    # ...
    deploy:
      resources:
        limits:
          memory: 8G
    environment:
      - TRIAGE_CHUNK_SIZE=5000  # Process in chunks
```

### PostgreSQL connection issues
```bash
# Check database is ready
docker compose exec db pg_isready -U user -d project

# Check Triage can connect
docker compose --profile triage run --rm --entrypoint psql triage $DATABASE_URL -c "SELECT 1"
```

### Experiment config validation
```bash
# Validate config without running
docker compose --profile triage run --rm triage experiment /app/experiment_config.yaml --validate-only

# Show timechop visualization
docker compose --profile triage run --rm --entrypoint python triage -c "
from triage.component.timechop import Timechop
from triage.component.timechop.plotting import visualize_chops
import yaml
with open('/app/experiment_config.yaml') as f:
    config = yaml.safe_load(f)
tc = Timechop(**config['temporal_config'])
visualize_chops(tc)
"
```

### Build issues

```bash
# If GDAL/GEOS compilation fails, check system deps in Dockerfile
# Common fix: pin GDAL version to match libgdal-dev
uv pip install "GDAL==$(gdal-config --version)"

# If triage install fails on numpy/scipy
# Use --no-build-isolation for numpy-dependent packages
uv pip install --no-build-isolation triage==5.3.0
```

## Preparing for AWS

The Docker setup is portable to AWS. Build once, run anywhere.

### ECS/Fargate
```bash
# Push custom image to ECR
aws ecr create-repository --repository-name project-triage
docker tag triage:local $ECR_URI/project-triage:latest
docker push $ECR_URI/project-triage:latest

# Task definition uses same environment variables
# DATABASE_URL points to RDS instead of local container
```

### Batch
```bash
# AWS Batch job definition
# Uses same custom Docker image from ECR
# Mount experiment_config.yaml from S3
# DATABASE_URL from Secrets Manager
```

The experiment config and SQL files are the same regardless of where
Docker runs — local, ECS, or Batch.
