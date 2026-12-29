# Development diary

`/diary/` is generated. Edit the entries, not `diary/index.html`.

## Add an entry

1. **Images.** Put each image in `diary/img/` as a JPEG: about 1600 px on the long edge,
   quality around 80, and no metadata:

   ```sh
   exiftool -overwrite_original -all= -tagsfromfile @ -icc_profile diary/img/your-image.jpg
   ```

   Only publish your own photos, and no identifiable faces. If a picture is generated, its
   caption says so.

   Two smaller files are optional. `your-image-1100.jpg` beside a picture is what phones load
   when the picture stands on the front of the page. `diary/img/thumb/<entry>.jpg`
   (264 × 176 px) is the little picture beside the entry's title in the list.

2. **Entry.** Add `diary/entries/YYYY-MM-DD-short-slug.json`. The file name (without `.json`)
   becomes the entry's anchor, e.g. `/diary/#2026-09-27-film-roll`.

   ```json
   {
     "date": "2026-09-27",
     "chapter": "film-roll",
     "title": "Film Roll, in progress",
     "body": [
       "A paragraph. **bold**, *italic*, `code` and [links](https://example.com) work.",
       {"list": ["a bullet", "another"]},
       {"steps": ["a numbered step", "the next one"]},
       {"table": {"head": ["Column", "Column"], "rows": [["a", "b"]]}},
       {"note": "A small grey line, e.g. under a table."},
       {"embed": {"src": "/diary/demos/your-page.html", "title": "What it is", "height": 700, "caption": "What to do with it."}}
     ],
     "images": [
       {"file": "img/your-image.jpg", "alt": "What is in the picture.", "caption": "What it shows and where it came from."}
     ]
   }
   ```

   `images` is optional. Every image needs `alt` and `caption`; width and height are read
   from the file. An `embed` shows a live page of this site, such as an interactive prototype
   kept in `diary/demos/`, in a lazy iframe with its caption and an "Open it full screen" link;
   its `src` must be a file in this repository, and it needs `title` and `caption`.

3. **Chapter.** `chapter` must be an `id` from `diary/chapters.json`. To start a new chapter,
   add `{"id": "...", "title": "..."}` to that list. Keep the ids that are there: old links
   such as `/diary/#film-roll` use them.

4. **Vietnamese.** Every string of the entry needs a row in `diary/strings.vi.csv`; see below.

5. **Build** from the repository root, then commit `diary/index.html`, `vi/diary/index.html`,
   `index.html` and `vi/index.html` with the rest:

   ```sh
   python3 tools/build_diary.py
   python3 tools/build_home.py
   python3 -m unittest discover -s tests
   ```

   `build_diary.py` writes both diary pages. It needs only Python 3, and it stops with a
   message if an entry names an unknown chapter, has no date, points at a missing image, or
   has a string with no row in `diary/strings.vi.csv`. It also stops if a page names a real
   film, a camera or a camera's file. `build_home.py` rebuilds the homepage,
   whose diary cards list the newest entries. Skipping it leaves the live homepage leading
   with the previous entry. The tests catch that (`test_pages_are_current`), and this repo
   has no CI to run them for you.

## The page

It reads as a visual journal: the photographs first, few words.

1. **The opening:** one photograph, the headline and one sentence.
2. **The stories,** newest first, then "Behind the camera". Which entries are told here is the
   `TOLD` list in `tools/build_diary.py`. A story uses its entry's own title and words, or a
   short text from `PAGE_EN` in the same file with the whole entry folded under it. To tell a
   new entry on the front, add it to `TOLD` and give it a place in `render()`.
3. **Release notes** and **every entry,** newest month first, on paper. An entry told above links
   up to its story; the others open in place. The list can be narrowed to one chapter.

Pictures of a switch must share one framing, or the view jumps when they change.

The styles are in `diary/diary.css` (fonts from `/fonts`, tokens and header/footer as on the
homepage), and `diary/diary.js` runs the switches, the slider, the roll, the dial and the chapter
list. The page reads without it. When either file changes, raise its `?v=` in `render()`.

Two kinds of links must keep working: `/diary/#<entry>` and `/diary/#<chapter>`. The tests check both.

## Vietnamese

English is at `/diary/` and Vietnamese at `/vi/diary/`, with the same structure string for string.
`diary/strings.vi.csv` has one row for each string: its key, the English, a draft, and the owner's
own words in `your_vietnamese`. The page shows the owner's words, or the draft while there are none,
and `build_diary.py` says how many drafts are left. Publish when it no longer mentions any.

When the English of a string changes, change its row too: the new English, a new draft, and an
empty `your_vietnamese`. The tests stop a row whose English is not the page's.
