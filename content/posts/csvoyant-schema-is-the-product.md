---
title: "CSVoyant: the schema is the product"
slug: csvoyant-schema-is-the-product
description: Point CSVoyant at a CSV URL and it infers a schema, creates a ClickHouse table, ingests the rows, and builds a dashboard. The hard part is deciding what the data means.
date: 2026-07-15
tags: [rust, clickhouse, data]
category: Data
---

A CSV file is a promise that every row has the same shape, made by someone who has not checked. Dates come in three formats, numbers carry currency symbols, empty strings mean both zero and unknown, and the header row might be metadata. "Just load it" is a much harder request than it sounds.

[CSVoyant](https://github.com/aelhadii/csvoyant) takes a URL to a CSV, streams it through a worker, infers a schema, writes it into ClickHouse, and renders an interactive dashboard from the result. It is multi-tenant, JWT-authenticated, and observable end to end. The architectural lesson is simple: in a data product, the schema is the product.

## The pipeline

```text
POST /datasets { url }
        │
        ▼
  API (Rust + Axum) ──► Postgres: job row (queued)
        │
        ▼
   RabbitMQ ──► Worker (Rust)
                   │  stream CSV from URL
                   │  sample → infer types
                   │  CREATE TABLE in ClickHouse
                   │  batched INSERT
                   ▼
              Postgres: job ready + dashboard spec
                   │
                   ▼
          Next.js: auto-generated dashboard
```

Every hop is durable. The API does not fetch the file; it enqueues a job and returns an ID. The worker owns the network call, the inference, and the insert. If the worker crashes, RabbitMQ redelivers; the job state machine decides whether to retry, fail, or resume.

The message is deliberately small and versioned:

```json title="contracts/ingest-job.json"
{
  "version": 1,
  "job_id": "01J8Z6Q4T7V9K2M3N5P6R7S8T9",
  "tenant_id": "t_8f2c1a",
  "source_url": "https://example.com/events-2026-07.csv",
  "dataset_id": "ds_4b91e0",
  "attempt": 1,
  "requested_at": "2026-07-15T09:14:03Z"
}
```

The worker never trusts `dataset_id` from the message for authorization. It reloads the job and tenant from Postgres. A queue message is an instruction to do work, not a source of truth about who is allowed to do it.

## Inference is a set of defensible defaults

A schema inference engine cannot be correct in the abstract. It can only be predictable. CSVoyant samples rows, scores each candidate type, and applies a fixed precedence.

| Observed values | Inferred type | Why |
| --- | --- | --- |
| `true`, `false`, `0`, `1` | `Bool` | only if the whole column matches |
| `42`, `-7`, `1_000` | `Int64` | strip grouping separators first |
| `3.14`, `1e6` | `Float64` | integers that overflow Int64 fall here |
| `2026-07-15`, ISO-8601 | `DateTime64(3)` | parse only with an explicit layout list |
| everything else | `String` | the safe default, never lossy |

The precedence is intentional. A column of `00123` is not an integer; it is a string that happens to contain digits. Leading zeros are data, and casting them away is a silent corruption. The same applies to phone numbers and postal codes.

```rust title="worker/src/infer.rs"
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum ColumnType {
    Bool,
    Int64,
    Float64,
    DateTime,
    Text,
}

fn infer(values: &[&str]) -> ColumnType {
    let non_empty: Vec<&str> = values
        .iter()
        .copied()
        .filter(|v| !v.trim().is_empty())
        .collect();

    if non_empty.is_empty() {
        return ColumnType::Text;
    }
    if non_empty.iter().all(|v| is_bool(v)) {
        return ColumnType::Bool;
    }
    if non_empty.iter().all(|v| is_int(v)) {
        return ColumnType::Int64;
    }
    if non_empty.iter().all(|v| is_float(v)) {
        return ColumnType::Float64;
    }
    if non_empty.iter().all(|v| is_datetime(v)) {
        return ColumnType::DateTime;
    }
    ColumnType::Text
}
```

Two guardrails keep this honest. The first is a **sample floor**: inference reads enough rows to see a late type conflict, not just the first ten. The second is a **visible report**: the dashboard shows which columns were inferred, which values failed, and how many rows were coerced. Silent coercion is how a dashboard becomes fiction.

## The table is generated, the identifier is not

ClickHouse DDL cannot parameterize table names. That makes identifier handling a security boundary, not a formatting detail. The tenant and dataset IDs are validated against an allowlist pattern, and the final identifier is quoted.

```sql title="clickhouse/dataset.sql"
CREATE TABLE IF NOT EXISTS "ds__8f2c1a__4b91e0" (
  _row_id      UInt64,
  _ingested_at DateTime64(3, 'UTC'),
  event_time   Nullable(DateTime64(3, 'UTC')),
  country      LowCardinality(Nullable(String)),
  revenue      Nullable(Float64),
  plan         LowCardinality(Nullable(String))
)
ENGINE = MergeTree
ORDER BY (_ingested_at, _row_id);
```

`LowCardinality` is not premature optimization here. A CSV with a country or plan column repeats the same few strings millions of times; dictionary encoding is exactly the right representation. Nullable is used only where the source actually had empty values, so "missing" and "zero" stay distinguishable.

Ingestion is batched. Each batch is a single `INSERT … FORMAT Native` (or JSONEachRow during the first pass), and the job records the row count and byte count per batch. If a batch fails, the retry starts from the last committed offset, not from row zero.

## Multi-tenancy is a bug class, not a feature flag

The first version of any multi-tenant system is one shared table with a `tenant_id` column. That is fine until someone writes a query without the filter. CSVoyant isolates at the table level and keeps the authorization check in one place:

- The API resolves the tenant from the JWT; it never accepts a tenant from the request body.
- The worker re-reads the job and tenant from Postgres before touching ClickHouse.
- Table names are derived from internal IDs and validated, never interpolated from user input.
- Dashboard queries are generated server-side against a known table and column set.

The frontend does not send SQL. It sends a dashboard spec — chart type, metric, dimension, filters — and the API compiles it against the stored schema. That keeps the query surface small enough to audit.

## Observability is part of the product

A background pipeline has no user watching it. Without traces, "it is still processing" is indistinguishable from "the worker died." CSVoyant exports OpenTelemetry traces, logs, and metrics to Axiom, with the job ID as a span attribute across the API, queue, worker, and ClickHouse insert.

The three metrics I care about:

- **Queue age**, not queue depth. A backlog is fine; an old job is not.
- **Inference failure rate** by column type. A sudden rise usually means a new CSV dialect, not a code bug.
- **Rows accepted vs rows rejected.** Silent rejection is worse than a visible failure.

## What I learned

Building CSVoyant made three things concrete:

1. **Inference is a product decision.** The precedence table is the contract. Document it, test it, and show it to the user.
2. **The generated schema is the interface.** The dashboard, the API, and the storage all depend on it. Version it.
3. **Durability is a sequence of small promises.** Enqueue, claim, infer, create, insert, mark ready. Each step should be safe to retry.

The demo is satisfying because it turns a URL into a dashboard. The engineering is satisfying because every step in that transformation is inspectable.
