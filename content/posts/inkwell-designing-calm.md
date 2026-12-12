---
title: "Inkwell: designing a calm notes app"
slug: inkwell-designing-calm
description: One ember accent, five paper tints, and an OpenMono wordmark. Notes on building a quiet iPhone notes app in TSX, and why restraint is a feature.
date: 2026-12-10
tags: [design, ios, typescript]
category: Design
---

Most notes apps are afraid of empty space. They fill the screen with toolbars, badges, and suggestions until writing feels like filling out a form. Inkwell started with the opposite constraint: the note should be the loudest thing on the screen.

It is a small, offline notes app for iPhone, written in TSX and rendered with native UIKit through [nsh](https://nsh.dev). Two-column grid, pinned notes first, search across titles and bodies, autosave as you type. Five note colours, light and dark themes, haptics, VoiceOver labels. Everything stays on the device.

The interesting work was not the feature list. It was deciding what not to add.

## Paper, ink, and one ember

The palette came before the code. I wanted the feeling of warm paper without the cliché of a faux-leather notebook. That means no pure white, no pure black, and exactly one saturated colour.

```json title="theme.json"
{
  "cssVars": {
    "light": {
      "background": "40 33% 97%",
      "foreground": "30 12% 12%",
      "card": "40 40% 99%",
      "primary": "16 52% 49%",
      "secondary": "38 20% 91%",
      "muted": "38 12% 55%"
    },
    "dark": {
      "background": "36 8% 8%",
      "foreground": "38 30% 93%",
      "card": "36 8% 12%",
      "primary": "16 60% 60%",
      "secondary": "36 6% 18%",
      "muted": "36 8% 54%"
    }
  }
}
```

The ember is the only accent. It marks the active state, the caret, the pinned indicator, and the wordmark. Everything else is paper, ink, or a tint of one of the five note colours. When a colour is scarce, it means something.

The note tints are deliberately desaturated: sand, sage, clay, sky, and rose. They are background washes, not highlights. A note should still be readable in a dark room at low brightness.

## The shared contract is a type

The app is small enough that the data model fits in one file, which is a feature. `Note` is the contract between the store, the model, and every screen.

```ts title="src/types.ts"
export type NoteColor = "paper" | "sand" | "sage" | "clay" | "sky";
export type NoteFilter = "all" | "pinned" | NoteColor;

export interface Note {
  id: string;
  title: string;
  body: string;
  color: NoteColor;
  pinned: boolean;
  createdAt: number;
  updatedAt: number;
}
```

The filtering logic is pure and testable, separate from the UI:

```ts title="src/model.ts"
export function visibleNotes(
  notes: Note[],
  query: string,
  filter: NoteFilter
): Note[] {
  const normalized = query.trim().toLocaleLowerCase();

  return notes
    .filter((note) => {
      if (filter === "all") return true;
      if (filter === "pinned") return note.pinned;
      return note.color === filter;
    })
    .filter((note) => {
      if (!normalized) return true;
      const haystack = `${note.title}\n${note.body}`.toLocaleLowerCase();
      return haystack.includes(normalized);
    })
    .sort(
      (a, b) =>
        Number(b.pinned) - Number(a.pinned) || b.updatedAt - a.updatedAt
    );
}
```

Pinned first, then most recently edited. No "smart" ordering, no algorithmic section. The order is predictable, which is what a notes app needs more than cleverness.

## Native rendering, without the ceremony

Inkwell is written in TSX but rendered with UIKit. nsh compiles the component tree to native views, so the app gets native scrolling, text input, and accessibility without a JavaScript runtime in the shipped binary.

A note card is a small component:

```tsx title="src/ui/NoteCard.tsx"
export function NoteCard({ note, onOpen, onLongPress }: NoteCardProps) {
  return (
    <Pressable
      onPress={() => onOpen(note.id)}
      onLongPress={() => onLongPress(note)}
      accessibilityLabel={`${note.title || "Untitled note"}, ${
        note.color
      }${note.pinned ? ", pinned" : ""}`}
      className={`note-card note-${note.color}`}
    >
      <Text className="note-card-title" numberOfLines={2}>
        {note.title || "Untitled"}
      </Text>
      <Text className="note-card-body" numberOfLines={3}>
        {note.body}
      </Text>
      <View className="note-card-meta">
        <Text className="note-card-date">{relativeDate(note.updatedAt)}</Text>
        {note.pinned ? <PinGlyph /> : null}
      </View>
    </Pressable>
  );
}
```

The important part is what is absent: no toolbar, no overflow menu, no floating action button. Creating a note is a single tap on the compose control. Everything else lives behind a long press, where it is discoverable but not in the way.

## Autosave should be invisible

The editor saves as you type, debounced. There is no Save button and no "unsaved changes" dialog. The only visible state is a subtle "Saved" that appears after the write completes and fades away.

That sounds simple, and it is, but it requires respecting a few edges:

- **App backgrounding.** Flush the pending write when the app leaves the foreground.
- **Fast navigation.** Closing the editor should not race the debounce and lose the last sentence.
- **Corrupt reads.** A malformed JSON file should not take down the list; fall back to an empty store and keep the bad file.
- **Search while typing.** Filtering should not fight the editor for the same state.

The store is a small reactive object with a debounced persistence layer. The UI reads from it; the editor writes to it; the disk is an implementation detail.

## Dark mode is not an inversion

The dark theme is not the light theme with the values flipped. The paper becomes a warm charcoal, the ink becomes a warm off-white, and the ember gets slightly brighter to hold its contrast. The note tints drop in saturation so they remain backgrounds rather than glowing panels.

I checked the app in a dark room, at low brightness, and with Increase Contrast enabled. The final palette is less dramatic than my first attempt, and much easier to read. Good dark mode is boring in the best way.

## Restraint is a feature

Inkwell is not trying to replace a productivity suite. It is trying to be a good place to put a thought. That goal justifies every omission:

- No folders; search and pin are enough for a personal notebook.
- No sync; offline is the default, not a degraded state.
- No collaboration; the note is yours.
- No AI suggestions; the blank page should stay blank until you fill it.

The wordmark is set in OpenMono, the same monospace used for code on this site. It is a small nod to the idea that a notes app is a tool, not a toy. The rest of the interface is system type, because the fastest way to make an app feel native is to use the platform's own text.

Inkwell is open source at [github.com/aelhadii/inkwell](https://github.com/aelhadii/inkwell). The design notes and tokens live in `DESIGN.md` and `theme.json`, so the system is inspectable rather than locked in a mockup.
