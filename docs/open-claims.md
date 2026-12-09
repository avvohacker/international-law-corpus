# Open article claims

These phrases are not supported by the article they cite. They are recorded here
so that the article-claims checker treats them as known and open. If any of them
disappears or changes, the checker fails again. New unsupported phrases also
make it fail.

```json
[
  {
    "file": "site/method.html",
    "line": 58,
    "phrase": "Entry into force 27 January 1980 (article 84(1))",
    "article": "84",
    "article_says": "Article 84(1) provides that the Convention enters into force on the thirtieth day following the deposit of the thirty-fifth instrument of ratification or accession; it does not state the date 27 January 1980."
  },
  {
    "file": "site/text-defects.html",
    "line": 84,
    "phrase": "The cross-reference is to article 30(4)(b).",
    "article": "40",
    "article_says": "The stored text of article 40(4) reads 'article 30, paragraph 4(6)'; it does not read 4(b)."
  }
]
```


# Open label-confusion claims

These internal references are recorded as known and open. The label-confusion
checker treats them as accepted. If any of them disappears or changes, the
checker fails again. New suspicious references also make it fail.

```json
[
  {
    "file": "vienna-1969/units.jsonl",
    "line": 41,
    "phrase": "article 30, paragraph 4(6)",
    "tool": "label_confusion",
    "source": "https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf",
    "consulted": "9 December 2026"
  }
]
```
