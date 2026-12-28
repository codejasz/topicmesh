# ADR 0004: Content extraction with semantic selectors

- **Status:** accepted
- **Date:** 2026-12-28

## Context

Ingest needs the main text split by heading, without navigation, and every in-body link with its paragraph. Extraction errors surface later as bad retrieval results and bad link suggestions.

Two options were compared on all sitemap pages of two own sites (16 and 25 pages, both built with Astro):

- **trafilatura 2.4.0**, a main-content extractor, default settings
- **selectors** with selectolax 1.0.2: the `<main>` element without `nav`, `aside`, `form` and `button`

## Measurements

"Words kept" is the share of the words in `<main>` that trafilatura also returned. The selector output is the reference, so this measures disagreement, not accuracy. Which side was right was judged by listing the text blocks that trafilatura dropped on nine pages.

| Page type | Words kept by trafilatura | Dropped blocks seen on the checked pages |
|---|---|---|
| Site A, 12 pages: articles, most service pages, contact, about | 0.87–0.95 | closing call to action, article byline |
| Site A, 4 pages: home, portfolio, two product pages | 0.46–0.61 | product and portfolio cards with their headings |
| Site B, 14 articles | 0.60–0.73 | FAQ section, article summary, closing call to action |
| Site B, pricing page | 0.28 | price cards, lead paragraph; also 0 of 12 links kept |

The other ten pages of site B range from 0.43 to 1.00.

Dropping the call to action is correct. Dropping FAQ sections, product cards, price cards and in-body links is not: they are the content that queries match and the links that suggestions must exclude.

## Decision

Use selectors on semantic HTML:

- Content root: `<main>`, otherwise `<body>` without `<header>`.
- Never content: `nav`, `footer`, `aside`, `form`, `button`, `dialog`, scripts, and elements marked `hidden` or `aria-hidden="true"`.
- Links outside the content are stored with `in_body = false`.
- Repeated calls to action stay in the content and are flagged by the site-wide repetition pass.

## Consequences

- Navigation and footers never become chunks, so the boilerplate flag only has to catch repeated blocks inside the content.
- Text in `<aside>` is lost. On the inspected pages it is the author box; a site that puts real content there needs a change here.
- Sites without `<main>` fall back to `<body>`, where cookie banners and sidebars built from plain `<div>` elements can leak in. This matters mostly for competitor sites and was not measured.
- The comparison covers two sites with the same generator. It does not show that selectors win in general.

## Token counting

The embedding model is chosen in T5. Until then chunk sizes use a dependency-free approximation: one token per started group of five word characters, and one per punctuation mark. Against the XLM-RoBERTa tokenizer on 544 paragraphs and list items from both sites, the ratio has a median of 1.01 (5th–95th percentile 0.87–1.17).
