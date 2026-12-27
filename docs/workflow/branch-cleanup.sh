#!/usr/bin/env bash
# branch-cleanup.sh — raportuje (i opcjonalnie usuwa) branche już zmergowane.
#
# Powód: preflight raportuje `behind`/`ahead`, ale nic w flow nie zamykało cyklu
# życia brancha. Efekt widoczny w innym projekcie: branch zmergowany i zostawiony
# na 5 miesięcy, bo krok „usuń po merge" był tylko zapisem w dokumentacji.
#
# DOMYŚLNIE NIC NIE USUWA. Bez `--apply` to czysty raport. Usuwanie branchy przy
# zamykaniu sesji, bez pytania, byłoby gorsze niż problem, który rozwiązuje —
# `--apply` jest świadomą decyzją człowieka, nie domyślnym zachowaniem skilla.
#
# Użycie:
#   branch-cleanup.sh [--apply] [--remote] [<config>]
#     (bez flag)  raport: co jest zmergowane i kwalifikuje się do usunięcia
#     --apply     faktycznie usuwa lokalne branche (git branch -d, nigdy -D)
#     --remote    obejmuje też branche na remote (wymaga gh/git push)
#
# Bezpieczniki:
#   - NIGDY nie usuwa brancha chronionego (kolumna 5 z `flow-config.sh repos`)
#   - NIGDY nie usuwa brancha aktualnie wypisanego (HEAD)
#   - używa `git branch -d` (odmawia przy niezmergowanym), nigdy `-D`
#   - branch bez remote-tracking traktuje jako niepewny i pomija w --apply
#   - remote: tylko po udanym `fetch`, „zmergowany” liczony względem
#     `origin/<baza>`, usuwanie z `--force-with-lease` na sprawdzony SHA
#     (branch, który dostał nowe commity po fetchu, nie zostanie skasowany)
#
# Exit 0 zawsze, gdy nic nie wybuchło — to raport, nie gate.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HELPER="$SCRIPT_DIR/flow-config.sh"

APPLY=0
DO_REMOTE=0
CONFIG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --apply)  APPLY=1 ;;
    --remote) DO_REMOTE=1 ;;
    -h|--help) sed -n '2,28p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) CONFIG="$1" ;;
  esac
  shift
done

[ -x "$HELPER" ] || { printf 'branch-cleanup: brak wykonywalnego %s\n' "$HELPER" >&2; exit 1; }

red()    { printf '\033[31m%s\033[0m\n' "$*"; }
green()  { printf '\033[32m%s\033[0m\n' "$*"; }
yellow() { printf '\033[33m%s\033[0m\n' "$*"; }
blue()   { printf '\033[34m%s\033[0m\n' "$*"; }

"$HELPER" validate ${CONFIG:+"$CONFIG"} >/dev/null || {
  red "branch-cleanup: config nieprawidłowy — napraw przed cleanupem"; exit 1; }

is_protected() {
  local branch="$1" list="$2" p
  [ "$list" = '(none)' ] && return 1
  local IFS=','
  for p in $list; do
    [ "$branch" = "$p" ] && return 0
  done
  return 1
}

# Branch bazowy = pierwszy chroniony z listy repo. To on definiuje „zmergowany".
base_branch() {
  local list="$1"
  [ "$list" = '(none)' ] && { printf 'main\n'; return; }
  printf '%s\n' "${list%%,*}"
}

total_candidates=0
total_deleted=0

blue "=== Cleanup branchy ==="
[ "$APPLY" -eq 1 ] || yellow "  tryb raportu — nic nie zostanie usunięte (użyj --apply, żeby usunąć)"

REPOS_TSV="$("$HELPER" repos ${CONFIG:+"$CONFIG"})" || { red "branch-cleanup: flow-config.sh repos zakończył się błędem"; exit 1; }
[ -n "$REPOS_TSV" ] || { red "branch-cleanup: flow-config.sh repos nie zwrócił żadnego repo"; exit 1; }

while IFS=$'\t' read -r name path remote _primary protected; do
  [ -n "$name" ] || continue
  protected="${protected%$'\r'}"
  [ -e "$path/.git" ] || { red "  ✗ $name: $path nie jest repozytorium git"; continue; }

  # Nieudany fetch = nieaktualne refs/remotes/*. Lokalne `branch -d` jest nadal
  # bezpieczne (git sam odmówi przy niezmergowanym), usuwanie na remote — nie.
  fetch_ok=1
  git -C "$path" fetch origin --quiet --prune 2>/dev/null || fetch_ok=0

  current="$(git -C "$path" branch --show-current 2>/dev/null || echo '')"
  base="$(base_branch "$protected")"

  # Baza musi istnieć lokalnie albo na remote — inaczej „zmergowany" nie ma sensu.
  # Zawsze PEŁNE nazwy refów: krótkie `origin/main` przegrywa z lokalnym branchem
  # albo tagiem `origin/main` (refs/heads i refs/tags mają pierwszeństwo przed
  # refs/remotes), a od tej bazy zależy, co zostanie usunięte.
  base_ref=""
  if git -C "$path" show-ref --verify --quiet "refs/heads/$base"; then
    base_ref="refs/heads/$base"
  elif git -C "$path" show-ref --verify --quiet "refs/remotes/origin/$base"; then
    base_ref="refs/remotes/origin/$base"
  else
    yellow "  ⚠ $name: brak brancha bazowego '$base' — pomijam"
    continue
  fi

  printf '  %s (baza: %s, HEAD: %s)\n' "$name" "${base_ref#refs/}" "${current:-detached}"

  # --- lokalne zmergowane ----------------------------------------------------
  while IFS= read -r b; do
    b="${b#refs/heads/}"
    [ -n "$b" ] || continue
    [ "$b" = "$base" ] && continue
    is_protected "$b" "$protected" && continue

    total_candidates=$((total_candidates + 1))

    if [ "$b" = "$current" ]; then
      yellow "    ⚠ $b — zmergowany, ale to aktualny HEAD; przełącz się, żeby usunąć"
      continue
    fi

    if [ "$APPLY" -eq 1 ]; then
      if ! git -C "$path" rev-parse --abbrev-ref --verify --quiet "$b@{upstream}" >/dev/null 2>&1; then
        yellow "    ⚠ $b — brak remote-tracking, pomijam (usuń ręcznie, jeśli na pewno zbędny)"
        continue
      fi
      # `-d`, nie `-D`: jeśli git uzna branch za niezmergowany, ma odmówić.
      if out="$(git -C "$path" branch -d "$b" 2>&1)"; then
        green "    ✓ usunięty lokalnie: $b"
        total_deleted=$((total_deleted + 1))
      else
        red "    ✗ nie usunięto $b: $(printf '%s' "$out" | tail -1)"
      fi
    else
      green "    → do usunięcia lokalnie: $b"
    fi
  done < <(git -C "$path" branch --merged "$base_ref" --format='%(refname)' 2>/dev/null)

  # --- remote zmergowane -----------------------------------------------------
  [ "$DO_REMOTE" -eq 1 ] || continue
  [ "$remote" != '-' ] || { yellow "    ⚠ brak remote'u w configu — pomijam część remote"; continue; }
  [ "$fetch_ok" -eq 1 ] || { yellow "    ⚠ fetch nieudany — pomijam część remote (stan origin/* nieaktualny)"; continue; }
  git -C "$path" show-ref --verify --quiet "refs/remotes/origin/$base" \
    || { yellow "    ⚠ brak origin/$base — pomijam część remote"; continue; }

  remote_base="refs/remotes/origin/$base"
  while read -r sha ref; do
    case "$ref" in refs/remotes/origin/*) ;; *) continue ;; esac
    rb="${ref#refs/remotes/origin/}"
    [ -n "$rb" ] || continue
    [ "$rb" = "$base" ] && continue
    [ "$rb" = "HEAD" ] && continue
    is_protected "$rb" "$protected" && continue

    if [ "$APPLY" -eq 1 ]; then
      # SHA pochodzi z TEGO SAMEGO wywołania `--merged` (bez osobnego rev-parse,
      # który mógłby zobaczyć ref po równoległym fetchu) i jest sprawdzany
      # ponownie tuż przed pushem. Lease na ten SHA: jeśli ktoś dopchnął commit,
      # push odmówi zamiast skasować niezmergowaną pracę.
      git -C "$path" merge-base --is-ancestor "$sha" "$remote_base" 2>/dev/null \
        || { yellow "    ⚠ origin/$rb — nie jest już zmergowany z origin/$base, pomijam"; continue; }
      if out="$(git -C "$path" push --force-with-lease="refs/heads/$rb:$sha" origin ":refs/heads/$rb" 2>&1)"; then
        green "    ✓ usunięty na remote: origin/$rb"
      else
        red "    ✗ nie usunięto origin/$rb: $(printf '%s' "$out" | tail -1)"
      fi
    else
      green "    → do usunięcia na remote: origin/$rb"
    fi
  done < <(git -C "$path" branch -r --merged "$remote_base" --format='%(objectname) %(refname)' 2>/dev/null)

done <<< "$REPOS_TSV"

echo
if [ "$total_candidates" -eq 0 ]; then
  green "═══ Brak zmergowanych branchy do sprzątnięcia ═══"
elif [ "$APPLY" -eq 1 ]; then
  green "═══ Usunięto $total_deleted z $total_candidates kandydatów ═══"
else
  yellow "═══ $total_candidates kandydat(ów) — uruchom z --apply, żeby usunąć ═══"
fi
exit 0
