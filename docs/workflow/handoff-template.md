# Handoff prompt — S{n} {slug}

> **Master plan:** [§S{n}]({relative-path-to-plan}#session-{n})

<!-- Kolejność i obecność sekcji poniżej są walidowane grepem przeciw
     docs/workflow/required-sections.txt. Nie zmieniaj nagłówków ani ich
     kolejności — zmiana kontraktu idzie przez required-sections.txt,
     nie przez edycję pojedynczego handoffa. -->

## Done

<!-- Co ZAMKNIĘTE w poprzedniej sesji. Każda pozycja z dowodem: PR #, SHA,
     jedno zdanie weryfikacji. Bez dowodu to nie jest "done". -->

- {zadanie} — PR #{n}, commit `{sha}`; weryfikacja: {jedno zdanie}

## Open / deferred

<!-- Jawna lista. Każda pozycja z POWODEM odłożenia — bez powodu następna
     sesja nie wie, czy to zapomniane czy świadome. -->

- {pozycja} — odłożone, bo {powód}

## State snapshot

<!-- Stan, przeciw któremu następna sesja wykryje rozjazd. HEAD każdego repo
     z repos[] w configu — pominięty HEAD = niewykrywalny drift. -->

| Repo | Branch | HEAD |
| --- | --- | --- |
| {name} | {branch} | `{sha}` |

- **Prod:** {URL} → {oczekiwany status}
- **CI:** {stan}
- **WIP niescommitowany:** {opis lub "brak"}

## Memory updates

- {plik-pamięci}.md — {utworzony/zaktualizowany}, {co zawiera}

## Pre-flight

```bash
bash docs/workflow/preflight.sh
```

Oczekiwany HEAD repo primary: `{sha}`

## Pre-resolved decisions

<!-- OBOWIĄZKOWO min. 1 wpis. Autor handoffa rozstrzyga punkty decyzyjne,
     zanim świeża sesja będzie musiała o nie zapytać — to oszczędza round-trip
     do użytkownika. Zero decyzji → wpisz jawnie wariant "brak". -->

- **{temat}:** {wybór}. Uzasadnienie: {dlaczego}. Eskaluj do {alternatywa}, jeśli {warunek}.

<!-- albo: -->
<!-- - _brak — zakres w pełni określony przez plan_ -->

## Next session — S{n}

- **Co atakować:** {lista}
- **Szacunek nakładu:** {wielkość}
- **Kluczowe pliki:**
  - `{ścieżka}`
- **Oczekiwany stan wejściowy:** {jedno zdanie}

## Pre-tasks from S{n-1} retro

<!-- Pozycje P1 z retro poprzedniej sesji — do zrobienia PRZED głównym
     zakresem. Jeśli retro nie zostawiło P1: "None blocking". -->

- {P1} — {co konkretnie zrobić}

<!-- albo: None blocking -->

## Gotchas

- {lekcja w jednym zdaniu} (patrz `{plik-pamięci}.md`)

## Scope guard

<!-- Jawne "ignoruj X". Bez tego następna sesja rozjeżdża się na sąsiednią
     pracę, która wygląda na powiązaną. -->

- Ignoruj {X} — czeka na {Y}
