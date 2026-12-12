---
title: "The outbox pattern, end to end"
slug: outbox-pattern-end-to-end
description: A dual write will eventually lose an event. Here is the small table, the relay loop, and the dedupe key that make a database-to-Kafka pipeline survive its own failures.
date: 2026-11-24
tags: [distributed-systems, kafka, go, databases]
category: Distributed systems
featured: true
---

The first version of SumFlow was honest about being a demo. An HTTP request called the adder service, the adder published a Kafka event, and the totalizer consumed it. It worked on my laptop. Then I stopped the broker during a write and watched a request return success while its event disappeared.

That is the dual-write problem, and it is not really a Kafka problem. It is what happens whenever a single logical change has to touch two systems that do not share a transaction. If the database commits and the publish fails, you lose the event. If the publish succeeds and the database rolls back, you have announced something that never happened. Retrying the publish inside the request only shrinks the window; it does not close it.

The fix in SumFlow is deliberately boring: write the event to the same database, in the same transaction, and let a separate relay move it to Kafka afterward.

## A table is a queue if you treat it like one

The outbox is an ordinary table. Its rows are events waiting to be published. The important part is that the business write and the event insert commit together.

```sql title="migrations/001_outbox.sql"
CREATE TABLE sums (
  id          uuid PRIMARY KEY,
  a           numeric NOT NULL,
  b           numeric NOT NULL,
  total       numeric NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE outbox (
  id           bigserial PRIMARY KEY,
  aggregate_id uuid NOT NULL,
  topic        text NOT NULL,
  payload      jsonb NOT NULL,
  created_at   timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz,
  attempts     integer NOT NULL DEFAULT 0
);

-- The relay only ever scans unpublished rows.
CREATE INDEX outbox_unpublished_idx
  ON outbox (id)
  WHERE published_at IS NULL;

CREATE TABLE processed_events (
  consumer   text NOT NULL,
  event_id   bigint NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, event_id)
);
```

The partial index matters. Without it, the relay's query gets slower as the archive of already-published events grows. With it, Postgres only indexes the backlog — usually a few hundred rows, even after millions of events.

The write path becomes one transaction:

```go title="internal/adder/service.go"
func (s *Service) Add(ctx context.Context, a, b int64) (int64, error) {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return 0, err
	}
	defer tx.Rollback()

	sum := a + b
	id := uuid.New()

	if _, err := tx.ExecContext(ctx, `
		INSERT INTO sums (id, a, b, total) VALUES ($1, $2, $3, $4)`,
		id, a, b, sum,
	); err != nil {
		return 0, err
	}

	payload, _ := json.Marshal(map[string]any{
		"id": id, "a": a, "b": b, "total": sum,
	})

	if _, err := tx.ExecContext(ctx, `
		INSERT INTO outbox (aggregate_id, topic, payload)
		VALUES ($1, 'sums', $2)`,
		id, payload,
	); err != nil {
		return 0, err
	}

	return sum, tx.Commit()
}
```

There is no broker call in that function. A request can succeed while Kafka is down, which is exactly the point: the user's write is durable, and delivery becomes an internal obligation rather than a user-visible failure.

## The relay claims, publishes, marks

The relay polls the outbox, claims a batch, publishes each event, and marks the rows. The claim uses `FOR UPDATE SKIP LOCKED` so two relay instances can run safely without publishing the same batch twice.

```go title="internal/outbox/relay.go"
type Event struct {
	ID      int64
	Topic   string
	Payload []byte
}

func (r *Relay) drain(ctx context.Context) error {
	tx, err := r.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	rows, err := tx.QueryContext(ctx, `
		SELECT id, topic, payload
		FROM outbox
		WHERE published_at IS NULL
		ORDER BY id
		LIMIT 100
		FOR UPDATE SKIP LOCKED`)
	if err != nil {
		return err
	}

	var batch []Event
	for rows.Next() {
		var event Event
		if err := rows.Scan(&event.ID, &event.Topic, &event.Payload); err != nil {
			rows.Close()
			return err
		}
		batch = append(batch, event)
	}
	if err := rows.Err(); err != nil {
		rows.Close()
		return err
	}
	rows.Close()

	ids := make([]int64, 0, len(batch))
	for _, event := range batch {
		if err := r.producer.Publish(ctx, event.Topic, event.Payload); err != nil {
			return fmt.Errorf("publish %d: %w", event.ID, err)
		}
		ids = append(ids, event.ID)
	}

	if len(ids) == 0 {
		return tx.Commit()
	}

	if _, err := tx.ExecContext(ctx, `
		UPDATE outbox
		SET published_at = now(), attempts = attempts + 1
		WHERE id = ANY($1)`, ids,
	); err != nil {
		return err
	}

	return tx.Commit()
}
```

This is **at-least-once**, not exactly-once. If the process crashes after publishing but before committing the update, the batch is published again on restart. That is acceptable because the consumer is idempotent. Claiming otherwise — that a database and a broker can be made exactly-once with a `defer` — is how systems get mysterious duplicate rows in production.

One subtlety: holding the transaction open while publishing can hold row locks for as long as the broker takes. For a small relay that is fine. At higher throughput, split the work into a claim step (mark `claimed_at` with `SKIP LOCKED`), publish outside the transaction, then mark published. The invariant stays the same; only the lock duration changes.

## Idempotency is a primary key

The totalizer never trusts that an event arrives once. It records the event ID and updates the running total in the same transaction. If the insert conflicts, the event was already applied, so it acknowledges and moves on.

```sql title="migrations/002_consumer.sql"
BEGIN;

INSERT INTO processed_events (consumer, event_id)
VALUES ('totalizer', $1)
ON CONFLICT DO NOTHING;

-- Only apply the event if the insert above actually inserted.
UPDATE totals
SET total = total + $2
WHERE id = 'sums'
  AND EXISTS (
    SELECT 1 FROM processed_events
    WHERE consumer = 'totalizer' AND event_id = $1
  );

COMMIT;
```

In Go, it is cleaner to check the result of the insert rather than rely on a conditional update:

```go title="internal/totalizer/consumer.go"
func (c *Consumer) apply(ctx context.Context, event Event) error {
	tx, err := c.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()

	result, err := tx.ExecContext(ctx, `
		INSERT INTO processed_events (consumer, event_id)
		VALUES ('totalizer', $1)
		ON CONFLICT DO NOTHING`, event.ID)
	if err != nil {
		return err
	}
	inserted, err := result.RowsAffected()
	if err != nil {
		return err
	}
	if inserted == 0 {
		return tx.Commit() // duplicate: already applied
	}

	if _, err := tx.ExecContext(ctx, `
		UPDATE totals SET total = total + $1 WHERE id = 'sums'`,
		event.Total,
	); err != nil {
		return err
	}

	return tx.Commit()
}
```

The dedupe table grows forever unless you prune it. A retention window longer than the maximum redelivery window is enough; anything older can be deleted in a background job. The key is to make the window a documented number, not an accident.

## What the pipeline guarantees

| Failure | Before the outbox | With the outbox |
| --- | --- | --- |
| Broker down during write | event lost, request succeeds | event waits in Postgres |
| Relay crashes mid-batch | — | batch redelivered |
| Duplicate delivery | double-counted total | deduped by event ID |
| Database commit fails | event may still be published | nothing is published |
| Relay instances race | — | `SKIP LOCKED` partitions the batch |

The cost is latency: the total is eventually consistent, not immediate. For SumFlow that is an explicit design choice. The read endpoint returns the last committed total, and the UI can show a small "catching up" state. If a product truly needs read-your-writes, the aggregate should be computed from the write database — not patched by making the queue synchronous again.

## Make the backlog visible

An outbox is a queue, so it needs queue metrics. The most useful one is age, not depth:

```sql title="queries/outbox_lag.sql"
SELECT
  count(*)                              AS pending,
  COALESCE(max(now() - created_at), '0') AS oldest_age
FROM outbox
WHERE published_at IS NULL;
```

In SumFlow this is exported to Prometheus alongside the relay's publish counter and error counter. The Grafana panel that matters is oldest age. Depth can be high during a burst and still healthy; age climbing means the relay is stuck or the broker is refusing writes.

I like this pattern because it turns a distributed-systems slogan into three concrete artifacts: a table, a loop, and a primary key. The elegance is not in the code. It is in the fact that every failure has an obvious place to wait.
