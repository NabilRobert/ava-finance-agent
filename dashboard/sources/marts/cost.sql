-- Grain and meaning: transform/models/marts/mart_cost.sql
-- Token sums are HUGEINT in DuckDB, which Evidence doesn't read; a day's tokens fit a BIGINT.
select
    day, step_kind, model, steps, requests,
    input_tokens::bigint as input_tokens,
    output_tokens::bigint as output_tokens,
    estimated_cost_usd, estimated_cost_per_request_usd
from mart_cost
