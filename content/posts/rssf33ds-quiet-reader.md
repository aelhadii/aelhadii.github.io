---
title: "A quieter way to read engineering blogs"
slug: rssf33ds-quiet-reader
description: rssf33ds is a terminal reader for 36 backend and systems blogs. The interesting part was not the TUI — it was deciding what to leave out.
date: 2026-10-18
tags: [go, tui, tooling]
category: Tooling
---

I read a lot of engineering blogs, and I was doing it badly. Forty tabs, three newsletter digests, a read-later app I never opened. The writing was good; the interface around it was not. Every reader wanted to be a feed, a social network, and a recommendation engine at the same time.

[rssf33ds](https://github.com/aelhadii/rssf33ds) is the opposite: a terminal reader for 36 curated backend and systems blogs, with three views and no algorithm. Feed list, article list, reader. Search when you want it; quiet when you do not.

## The constraints came first

The design brief fit on an index card:

- **Keyboard only.** No mouse, no toolbars, no mode I have to discover.
- **Full text, cleaned.** If a feed only publishes an excerpt, fetch the article and extract the main content.
- **One hundred columns.** Long lines are re-wrapped when the terminal resizes; nothing is horizontally scrolled.
- **Never block.** Fetching, parsing, indexing, searching, and rendering happen in the background.
- **Offline is a state, not an error.** Cached articles remain readable and are marked as cached.
- **Hostile input is input.** Strip escape sequences and control characters before display.

Those constraints are the product. A terminal reader that blocks on a slow feed is worse than a browser tab, because at least the tab shows a spinner.

## Three views, one model

The app follows the Bubble Tea model: state, update, view. Every network event becomes a message; every key press becomes a message; the view is a pure function of the current model.

| Layer | Responsibility |
| --- | --- |
| `feed` | fetch, validate, parse RSS/Atom, cache responses |
| `article` | extract main content, clean markup, render Markdown |
| `index` | tokenize titles, authors, and bodies; serve as-you-type search |
| `ui` | three screens, key bindings, layout, resize handling |
| `cache` | ETag/Last-Modified revalidation, bounded disk use |

Separating the reader from the network was the decision that made the rest easy. The UI never calls `http.Get`; it sends a command, and the result arrives as a message. Resizing the terminal does not refetch anything. Searching does not block the render loop.

## Fetch eight at a time

At startup the app loads all 36 feeds. Sequentially, that would be slow; unbounded, it would be rude. A small worker pool gives a predictable bound without a scheduler dependency.

```go title="internal/feed/fetch.go"
type Result struct {
	Feed     Feed
	Articles []Article
	Err      error
	Cached   bool
}

func FetchAll(ctx context.Context, feeds []Feed) <-chan Result {
	out := make(chan Result, len(feeds))
	sem := make(chan struct{}, 8)
	var wg sync.WaitGroup

	for _, feed := range feeds {
		wg.Add(1)
		go func(feed Feed) {
			defer wg.Done()
			select {
			case sem <- struct{}{}:
				defer func() { <-sem }()
			case <-ctx.Done():
				out <- Result{Feed: feed, Err: ctx.Err()}
				return
			}
			out <- fetchOne(ctx, feed)
		}(feed)
	}

	go func() {
		wg.Wait()
		close(out)
	}()

	return out
}
```

The buffer is sized to the number of feeds so a worker never blocks forever if the consumer is slow. Eight concurrent requests is fast enough on a home connection and small enough that no single site sees a spike.

## Cache with ETags, not hope

A feed reader should not redownload unchanged articles. The cache stores the response body plus the validator headers, then sends them back on the next request.

```go title="internal/feed/cache.go"
type Entry struct {
	URL          string    `json:"url"`
	ETag         string    `json:"etag,omitempty"`
	LastModified string    `json:"last_modified,omitempty"`
	Body         []byte    `json:"body"`
	FetchedAt    time.Time `json:"fetched_at"`
}

func (c *Fetcher) conditionalGet(ctx context.Context, entry Entry) (Entry, bool, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, entry.URL, nil)
	if err != nil {
		return entry, false, err
	}
	if entry.ETag != "" {
		req.Header.Set("If-None-Match", entry.ETag)
	}
	if entry.LastModified != "" {
		req.Header.Set("If-Modified-Since", entry.LastModified)
	}

	resp, err := c.client.Do(req)
	if err != nil {
		return entry, false, err
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusNotModified {
		return entry, true, nil // cached copy is still current
	}
	// ... read a size-capped body and update the entry
}
```

Two details matter more than they look. First, the body read is size-capped and time-limited; a feed is untrusted input. Second, a failed refresh falls back to the cached copy and flags it as offline. The reader degrades into a local archive instead of an error screen.

## Treat feed text as hostile

Feeds are HTML from the internet, rendered into a terminal that interprets escape sequences. That combination is a security boundary. Before anything reaches the renderer, control sequences are removed.

```go title="internal/article/sanitize.go"
var ansi = regexp.MustCompile(`\x1b\[[0-9;?]*[ -/]*[@-~]`)

func Sanitize(s string) string {
	s = ansi.ReplaceAllString(s, "")
	return strings.Map(func(r rune) rune {
		if r == '\n' || r == '\t' || r >= 0x20 {
			return r
		}
		return -1
	}, s)
}
```

The extraction step is similarly conservative: strip scripts, navigation, share bars, sponsor blocks, and images, then render the remaining prose as Markdown wrapped to the terminal width. If extraction fails, show the feed's own summary. An incomplete article is better than a broken screen.

## Search as you type

Full-text search runs over a local index of titles, blog names, authors, and article bodies. Queries are cheap because the corpus is small — a few thousand articles, not the web. Results update on each keystroke, and the selected result opens in the reader without leaving the keyboard.

The search UI shows a count and the active scope:

```text
  Search · all blogs

  / kafka
  34 results · 36/36 blogs
  │ Kafka 101
  │ High Scalability · 2024-05-09 · This is a guest article by Stanislav Kozlovski…
```

That tiny header does a lot of work. It tells you the query ran, how much it searched, and where the results came from. No infinite scroll, no ranking mystery.

## What I would not add

The temptation with a reader is to add the things readers usually have: unread counts, folders, highlights, sync, recommendations. I have resisted all of them so far.

Unread counts turn reading into inbox zero. Folders are a taxonomy I would maintain instead of reading. Sync is a distributed system hiding behind a checkbox. Recommendations are the thing I was trying to escape.

What remains is a tool that opens fast, shows the writing, and gets out of the way. That is a small feature list, but it is the one I actually use every day.
