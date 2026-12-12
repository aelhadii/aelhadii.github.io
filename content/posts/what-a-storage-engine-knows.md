---
title: "What a storage engine knows that your application doesn't"
slug: what-a-storage-engine-knows
description: An append-only log, a sparse index, and a bloom filter are three small ideas that explain why databases behave the way they do. I built a lab to make them visible.
date: 2026-02-08
tags: [storage, go, databases]
category: Storage
---

Most application code treats a database as a function: write a row, read a row, trust that it is there. That abstraction is useful right up until it leaks — a compaction stall, a read that touches four files, a delete that makes the disk usage go up.

I built two things to make those leaks legible: **SLSSE**, a small Bitcask-style storage engine in Go, and **Visualize It**, a browser lab that plays an LSM-tree's internals one step at a time. This post is the short version of what I learned building them.

## The log is the source of truth

A log-structured engine starts with one rule: never modify a file in place. Every write is appended. A record is just a key, a value, and enough framing to read it back.

```go title="internal/segment/record.go"
type Record struct {
	Key       string
	Value     []byte
	Tombstone bool
}

func (r Record) AppendTo(dst []byte) []byte {
	dst = binary.BigEndian.AppendUint32(dst, uint32(len(r.Key)))
	dst = append(dst, r.Key...)

	if r.Tombstone {
		// A zero-length value with the tombstone flag means "deleted".
		dst = append(dst, 0, 0, 0, 0)
		return dst
	}

	dst = binary.BigEndian.AppendUint32(dst, uint32(len(r.Value)))
	return append(dst, r.Value...)
}
```

That is the whole write path in SLSSE: append, update an in-memory map from key to file offset, return. Writes are sequential, which is friendly to disks. Reads are the interesting part. To find a key, you either have its offset in memory or you scan backward through the log. The in-memory index is the price of fast reads.

A production engine adds checksums, compression, and crash recovery. The shape does not change: the log is authoritative, and every other structure is a shortcut that can be rebuilt from it.

## An index is a promise about where not to look

An SSTable is an immutable sorted file. Because it is sorted, you do not need an index entry for every key. You need one every few kilobytes: a sparse index that tells you the range where the key could live, then one sequential scan inside that range.

```go title="internal/sstable/index.go"
type IndexEntry struct {
	Key    string
	Offset int64
}

// One entry every 16 records keeps the index small enough to hold in RAM.
func BuildIndex(records []Record) []IndexEntry {
	index := make([]IndexEntry, 0, len(records)/16+1)
	var offset int64
	for i, record := range records {
		if i%16 == 0 {
			index = append(index, IndexEntry{Key: record.Key, Offset: offset})
		}
		offset += int64(record.EncodedSize())
	}
	return index
}
```

The subtle win is not just speed. A sparse index bounds the work: a lookup touches at most one data block per file. That bound is what lets an LSM-tree reason about read amplification instead of hoping.

## Bloom filters buy negative answers

The most common read in a key-value store is a miss. If a key is not in an SSTable, the engine should not pay to scan it. A bloom filter answers "definitely not here" with no false negatives, at the cost of a few bits per key and occasional false positives.

The false-positive rate is tunable:

| Bits per key | Hash functions | False-positive rate |
| --- | --- | --- |
| 4 | 3 | ~14% |
| 8 | 5 | ~2% |
| 10 | 7 | ~1% |
| 16 | 11 | ~0.05% |

Visualize It implements the actual bit array and shows the false positives, rather than hiding them behind a library call. That was the point of the project: a bloom filter is easier to trust once you have watched it lie to you once.

## The write path, in five moves

An LSM-tree is a pipeline. Each step exists to turn random writes into sequential ones, and each step moves cost somewhere else.

1. **Write-ahead log.** Append the mutation for durability.
2. **Memtable.** Insert into an in-memory sorted structure.
3. **Flush.** When the memtable is full, write it out as an immutable SSTable.
4. **Read.** Check the memtable, then each SSTable from newest to oldest, using the sparse index and bloom filter.
5. **Compaction.** Merge SSTables, drop overwritten values and tombstones, and reclaim space.

Deletes are writes too. A tombstone is a value that says "this key is gone." The space is only reclaimed when compaction rewrites the older value out of existence. This is why deleting data can temporarily increase disk usage — a fact that surprises almost everyone the first time they see it.

## Amplification is the budget

Every storage engine spends three currencies:

| Currency | What it measures | LSM tendency | B-tree tendency |
| --- | --- | --- | --- |
| Write amplification | bytes written per logical write | high | low |
| Read amplification | files touched per read | high | low |
| Space amplification | disk used vs live data | medium | low |

There is no free lunch; there is only which currency you spend. Size-tiered compaction optimizes write amplification and tolerates space amplification. Leveled compaction optimizes space and read amplification and pays in writes. The right choice depends on whether the workload is write-heavy, read-heavy, or storage-constrained.

I put live counters for all three in Visualize It because the tradeoff is easier to feel than to memorize. Write a key, watch it enter the WAL, the memtable, a flushed SSTable. Force a compaction and watch the counters move.

## What changed in how I write application code

Building the engine changed three habits:

- **I treat deletes as writes with a delayed cost.** Retention and compaction are product decisions, not database trivia.
- **I ask what a read touches.** An index that exists in the schema may not be the index the query uses.
- **I measure the backlog, not just the latency.** Averages hide the compaction or queue that is about to become an outage.

The code is public in [SLSSE](https://github.com/aelhady03/slsse), and the lab is live at [aelhady03.github.io/visualize-it](https://aelhady03.github.io/visualize-it/). If you have ever wondered why your database gets slower after a bulk load, start with the flush.
