# Retro — S{n} {slug}

> **Wygenerowane:** {data} po zamknięciu sesji
> **Sesja planu:** [§S{n}]({relative-path-to-plan}#session-{n})
> **Handoff:** [{nazwa-handoffa}](../handoffs/{nazwa-handoffa})

## ✅ Co poszło dobrze (max 3)

<!-- Obserwacja z konkretem, nie pochwała. "Poszło gładko" nie jest
     obserwacją — "walidator wyłapał brak sekcji przed commitem, więc
     handoff nie trafił zepsuty do następnej sesji" jest. -->

- {obserwacja z konkretem}

## ❌ Co poszło źle (3–5)

<!-- Każda pozycja z severity. P0 = blokuje start następnej sesji,
     P1 = pogorszy ją, P2 = narastający dług. -->

- {obserwacja} — Severity: {P0|P1|P2}

## Action points

| ID | Severity | Działanie | Status | Rozwiązanie |
| --- | --- | --- | --- | --- |
| A1 | P0 | {fix} | ZAMKNIĘTE w tej sesji | `{sha}` |
| A2 | P1 | {fix} | ODŁOŻONE na pre-task S{n+1} | handoff §Pre-tasks |
| A3 | P2 | {fix} | KUMULUJE | `retro-backlog.md` |

## Trendy międzysesyjne (opcjonalnie)

<!-- Wypełniaj tylko, gdy wzorzec powtarza się 3. sesję z rzędu —
     wtedy to sygnał do dedykowanej sesji naprawczej, nie kolejny P2. -->

- {wzorzec} — {która to sesja z rzędu} → {co z tym zrobić}
