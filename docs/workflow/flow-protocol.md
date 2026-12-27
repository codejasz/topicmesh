# Flow Protocol (Lite) — cykl sesji, handoffy, retro

> **Status:** kontrakt ciągłości między sesjami tego projektu.
> **Walidowany przez:** `/flow-open` (przy otwarciu) i `/flow-close` (przed commitem) — obie strony sprawdzają identycznie.
> **Konfiguracja projektu:** `docs/workflow/flow-config.json`. Ten dokument opisuje *kontrakt*; config opisuje *ten projekt*.
> **Wariant:** Lite — bez metryk plan-health, bez agregacji fazowej, bez spec-first. Rdzeń: handoff + retro + preflight + memory.

Sens dokumentu: świeża sesja startuje bez kontekstu poprzedniej. Handoff jest jedynym kanałem między nimi, a skoro jest jedynym, musi być walidowany maszynowo — inaczej cicho degraduje się do notatki, którą następna sesja musi zgadywać.

---

## 1. Cykl sesji

```
Preflight → Implementacja → Weryfikacja → Sync docs → Retro → Handoff
```

| Krok | Kto/co | Wynik | Można pominąć? |
| --- | --- | --- | --- |
| Preflight | `/flow-open` | `preflight.sh` exit 0 | NIE — najpierw zdiagnozuj |
| Implementacja | sesja, wg planu | commity, branch, PR | NIE |
| Weryfikacja | po implementacji | testy/build/smoke wg projektu | NIE |
| Sync docs | `/flow-close` | plan odhaczony + snapshot pamięci | NIE |
| Retro | `/flow-close` | `retros/<wzorzec z configu>` | NIE od sesji 2 |
| Handoff | `/flow-close` | `handoffs/<wzorzec z configu>` | NIE |
| Cleanup branchy | `/flow-close` | raport `branch-cleanup.sh` | TAK, gdy zero kandydatów |

**Preflight to gate stanu, nie jakości.** Blokuje wyłącznie to, co sprawia, że sesja nie ma od czego zacząć: niescommitowane zmiany śledzonych plików na chronionym branchu. Brak handoffa zatrzymuje `/flow-open` (Krok 1), nie preflight. Zepsuty build ostrzega, ale nie blokuje — nie otwierałbyś sesji, żeby naprawić build, gdyby otwarcie sesji wymagało naprawionego builda. Co jest sprawdzane dodatkowo i co z tego blokuje: `preflight.checks[]` w configu, każdy wpis z własnym `blocking`.

### Co jest egzekwowane, a co tylko zapisane

Config może deklarować regułę, ale reguła bez egzekutora jest komentarzem. Podział jest jawny:

| Reguła | Egzekutor | Kiedy działa |
| --- | --- | --- |
| brudne drzewo na chronionym branchu | `preflight.sh` | otwarcie sesji |
| `preflight.checks[]` | `preflight.sh` | otwarcie sesji |
| kształt configu (w tym `name` w checkach) | `flow-config.sh validate` | każde wywołanie flow |
| **`git.protectedBranches` przy commicie/pushu** | **hook `PreToolUse`** (`~/.claude/hooks/flow-protected-branch-block.sh`) | **moment commita** |
| zmergowane branche | `branch-cleanup.sh` | zamknięcie sesji (raport) |

Hook czyta chronione branche wyłącznie przez `flow-config.sh repos` (kolumna 5, per-repo), więc repo bez flow-configu jest nietknięte, a repo z pustą listą (`(none)`) świadomie bez ochrony. Blokuje `git commit`/`git push`, przepuszcza `--dry-run`, `status`, `log`. Bypass: `CLAUDE_FLOW_BRANCH_BYPASS=1`.

Bez hooka `protectedBranches` byłby czytany wyłącznie przez preflight przy otwarciu sesji — czyli nic nie chroniłoby `main` dokładnie wtedy, gdy commit faktycznie leci. Jeśli hook nie jest zainstalowany globalnie, ta reguła pozostaje deklaracją.

`branch-cleanup.sh` **domyślnie tylko raportuje**. `--apply` usuwa lokalnie (`git branch -d`, nigdy `-D`), `--remote` dotyka remote'u; oba wymagają zgody użytkownika w bieżącej rozmowie. Nigdy nie rusza brancha chronionego ani aktualnego HEAD.

### Typy sesji — rozbieżność w aktualizacji planu

Nie każda sesja realizuje task z planu. `/flow-close` rozróżnia trzy wzorce:

| Typ | Definicja | Co robi `/flow-close` z planem |
| --- | --- | --- |
| **Implementacyjna** | realizuje konkretny task/unit z planu | przestawia `[ ]` → `[x]` (albo `[~]` dla WIP) z SHA commita, linkiem PR i jednozdaniową weryfikacją |
| **Walidacyjna** | sprawdza istniejące bez nowego zakresu | NIE rusza checkboxów; dopisuje wpis do `## Validation log` (H3 na sesję, status per finding: PASS/FAIL/PARTIAL) |
| **Naprawcza** | zamyka P0/P1 z poprzedniego retro | przestawia checkboxy, jeśli takie taski istnieją; czysta naprawa action pointów → wpis do `## Validation log` |

Heurystyka: jeśli plan ma `## Validation log` i to sesja druga lub dalsza po MVP — prawdopodobnie walidacyjna lub naprawcza. Wątpliwość → zapytaj, zanim przestawisz checkbox.

---

## 2. Handoff — wymagane sekcje

Nazwa pliku: wzorzec `naming.handoff` z configu, w `<plansDir>/<slug>/handoffs/`.

**Lista poniżej jest generowana z `docs/workflow/required-sections.txt` — nie edytuj jej ręcznie.** To jedyne źródło; walidator (`grep -qE` linia po linii) i ten dokument czytają ten sam plik. W poprzedniej generacji tego systemu lista była zduplikowana w trzech miejscach i rozjechała się — kontrakt opisywał 11 sekcji, walidator wymagał 12, w tym jednej nieudokumentowanej.

1. `# Handoff prompt`
2. `> **Master plan:**`
3. `## Done`
4. `## Open / deferred`
5. `## State snapshot`
6. `## Memory updates`
7. `## Pre-flight`
8. `## Pre-resolved decisions`
9. `## Next session`
10. `## Pre-tasks from`
11. `## Gotchas`
12. `## Scope guard`

Co każda sekcja musi zawierać, żeby miała sens (walidator sprawdza obecność, człowiek sprawdza treść):

| Sekcja | Treść | Częsty błąd |
| --- | --- | --- |
| Handoff prompt | nagłówek z numerem sesji i slugiem | — |
| Master plan | **klikalny link** do sekcji planu, nie sam tekst | plain text zamiast `[...](...)` |
| Done | co zamknięte: PR #, SHA, jednolinijkowa weryfikacja | „zrobione" bez dowodu |
| Open / deferred | jawna lista z powodem odłożenia | wmieszane w inne sekcje |
| State snapshot | HEAD każdego repo z `repos[]`, stan proda, stan CI, WIP | pominięty HEAD → następna sesja nie wykryje rozjazdu |
| Memory updates | które pliki pamięci utworzone/zmienione | — |
| Pre-flight | jedna komenda + oczekiwany SHA | — |
| Pre-resolved decisions | rozstrzygnięte punkty decyzyjne: wybór + uzasadnienie + warunek eskalacji. Minimum jeden wpis; brak decyzji → jawnie `- _brak — zakres w pełni określony przez plan_` | pusta sekcja: świeża sesja traci round-trip na pytanie, które autor handoffa mógł rozstrzygnąć |
| Next session | co atakować, szacunek nakładu, 3–5 kluczowych plików, oczekiwany stan wejściowy | — |
| Pre-tasks from | pozycje P1 z retro do zrobienia PRZED głównym zakresem, albo `None blocking` | — |
| Gotchas | jedno zdanie na lekcję + odnośnik do pliku pamięci | — |
| Scope guard | jawna lista „ignoruj X — czeka na Y" | brak: następna sesja rozjeżdża się na sąsiednią pracę |

### Przypadki brzegowe

| Sytuacja | Postępowanie |
| --- | --- |
| Sesja przerwana (blocker/limit) | `[~]` w planie + sekcja BLOCKER w handoffie (błąd dosłownie, komenda repro, lista prób). Branch zostaje. |
| Brak commitów (samo planowanie) | Bez pliku handoffa. Plan `[~]` ze statusem. Snapshot do pamięci. Retro nadal piszesz. |
| Hotfix w środku fazy | Handoff z `hotfix` w slugu; przerwanie udokumentowane w planie. |
| Sesja pominięta (replan) | `[SKIPPED — powód]` w planie. Bez handoffa. |

---

## 3. Retro

Nazwa pliku: wzorzec `naming.retro` z configu, w `<plansDir>/<slug>/retros/`.

**Obowiązkowe od sesji 2.** Format zwięzły (do ~150 linii): co poszło dobrze (max 3), co poszło źle (3–5, każde z severity), tabela action pointów, opcjonalnie trendy międzysesyjne.

| Severity | Znaczenie | Kiedy naprawiane |
| --- | --- | --- |
| **P0** | blocker — uniemożliwia start następnej sesji | w tej samej sesji albo dedykowana sesja naprawcza przed kontynuacją |
| **P1** | luka jakościowa — pogorszy następną sesję | pre-task następnej sesji (handoff wpisuje do `## Pre-tasks from`) |
| **P2** | narastający dług — nieblokujący | dopisz do `retros/retro-backlog.md`; sesja naprawcza gdy >5 pozycji |

Antywzorce: retro jako samochwała („poszło dobrze") zamiast obserwacji z konkretem · retro pisane z pamięci bez sprawdzenia w git/grep · sesje naprawcze generujące własne retro (regres w nieskończoność — mają tylko checklistę wyjścia: P0/P1 zamknięte tak/nie).

---

## 4. Pamięć

Katalog z `memoryDir` w configu. `null` → `/flow-close` pomija ten krok.

| Wyzwalacz | Typ wpisu |
| --- | --- |
| koniec sesji | snapshot stanu (`type: project`) |
| zaskakująca porażka / nowy gotcha | `type: feedback` |
| zweryfikowane niestandardowe podejście | `type: feedback` (lekcja pozytywna) |
| odnośnik do systemu zewnętrznego | `type: reference` |

Higiena indeksu: `MEMORY.md` trzyma jedną linię na wpis — tytuł, link, zaczepka. Treść nigdy nie ląduje w indeksie. Stare snapshoty zostają jako pliki, ale ich wskaźniki wypadają z indeksu, gdy są nieaktualne.

Czego **nie** zapisywać: tego, co wynika z `git log`/`git blame`/aktualnych plików · przepisów na debugowanie (fix jest w kodzie) · treści z `CLAUDE.md` · stanu jednej rozmowy.

---

## 5. Handshake — najnowszy handoff

Najnowszy handoff to plik w `handoffs/` pasujący do `naming.handoff` z **najwyższym numerem sesji `{n}`** (remis: późniejsza data w nazwie). `/flow-close` sprawdza, że świeży handoff jest najnowszy; `/flow-open` wczytuje najnowszy. Obie strony używają jednej komendy:

```bash
bash docs/workflow/flow-config.sh latest <plansDir>/<slug>
```

Wskaźnik jest **wyliczany, nie przechowywany**. Osobny symlink `_LATEST.md` byłby drugim źródłem prawdy, a na Windowsie bez Developer Mode `ln -s` po cichu tworzy kopię pliku, która się dezaktualizuje. Wymóg: `naming.handoff` zawiera `{n}`; bootstrap handoff pierwszej sesji ma `n = 0`.

Zgodność wsteczna: repo, które ma działający symlink `handoffs/_LATEST.md`, dalej go używa — `latest` zwraca jego cel, a `/flow-close` go przestawia. Nowych symlinków się nie tworzy.

---

## 6. Zgodność skilli z tym dokumentem

`/flow-open` i `/flow-close` **wymuszają** ten protokół. Jeśli wynik skilla rozjeżdża się z tym dokumentem: popraw dokument ALBO popraw skill — nigdy nie pozwól im się cicho różnić. Lista sekcji jest odporna na ten rozjazd konstrukcyjnie (jedno źródło), ale reszta kontraktu nie.

Skrypty (`flow-config.sh`, `preflight.sh`, `render-sections.sh`, `branch-cleanup.sh`) żyją **w repo** i idą przez PR razem z kodem. Hook `flow-protected-branch-block.sh` żyje w `~/.claude/hooks/` i jest wpięty w `~/.claude/settings.json` — jako egzekutor musi działać, zanim sesja dotknie repo, więc nie może zależeć od checkoutu. Konsekwencja: świeży klon ma skrypty, ale **nie ma hooka**, dopóki nie zostanie zainstalowany globalnie.
