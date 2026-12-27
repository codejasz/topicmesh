#!/usr/bin/env bash
# preflight.sh — gate STANU repozytorium przed otwarciem sesji.
#
# To NIE jest gate jakości kodu. Nie otwierałbyś sesji, żeby naprawić zepsuty
# build — więc niepowodzenie builda nie może blokować jej otwarcia. Blokują
# wyłącznie rzeczy, które sprawiają, że sesja nie ma od czego zacząć:
#
#   BLOKUJE (wbudowane):  brudne drzewo na chronionym branchu
#   OSTRZEGA (wbudowane): brudne drzewo na branchu roboczym, rozjazd z remote
#   Z CONFIGU:            preflight.checks[] — każde z własnym `blocking`
#
# Exit 0 = można otwierać sesję. Exit 1 = coś blokującego.
#
# Nie zawiera żadnej wiedzy o konkretnym projekcie — wszystko z flow-config.json.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HELPER="$SCRIPT_DIR/flow-config.sh"
CONFIG="${1:-}"

[ -x "$HELPER" ] || { printf 'preflight: brak wykonywalnego %s\n' "$HELPER" >&2; exit 1; }

red()    { printf '\033[31m%s\033[0m\n' "$*"; }
green()  { printf '\033[32m%s\033[0m\n' "$*"; }
yellow() { printf '\033[33m%s\033[0m\n' "$*"; }
blue()   { printf '\033[34m%s\033[0m\n' "$*"; }

blockers=0
warnings=0

# --- config ------------------------------------------------------------------

blue "=== Config ==="
if ! "$HELPER" validate ${CONFIG:+"$CONFIG"}; then
  red "  ✗ flow-config.json nieprawidłowy — napraw config przed sesją"
  exit 1
fi

eval "$("$HELPER" dump ${CONFIG:+"$CONFIG"})"
CFG="$FLOW_CONFIG"
ROOT="$FLOW_ROOT"

# Chronione branche są brane PER REPO (kolumna 5 z `flow-config.sh repos`),
# nie z globalnej listy — repo dokumentacji bez PR-flow ma `main` jako branch
# roboczy i globalna lista blokowałaby w nim każdą sesję.
is_protected() {
  local branch="$1" list="$2" p
  # "(none)" = repo bez chronionych branchy. Znacznik bez spacji, bo `read`
  # obciąłby spacje pola i porównanie nigdy by nie trafiło.
  [ "$list" = '(none)' ] && return 1
  local IFS=','
  for p in $list; do
    [ "$branch" = "$p" ] && return 0
  done
  return 1
}

# --- stan repozytoriów -------------------------------------------------------

blue "=== Stan repozytoriów ==="
# Lista repo pobrana PRZED pętlą: błąd helpera albo pusty wynik w `< <(...)`
# dawał zero iteracji, czyli „Preflight OK” bez sprawdzenia czegokolwiek.
REPOS_TSV="$("$HELPER" repos ${CONFIG:+"$CONFIG"})" || { red "  ✗ flow-config.sh repos zakończył się błędem"; exit 1; }
[ -n "$REPOS_TSV" ] || { red "  ✗ flow-config.sh repos nie zwrócił żadnego repo"; exit 1; }
while IFS=$'\t' read -r name path remote primary protected; do
  [ -n "$name" ] || continue
  protected="${protected%$'\r'}"

  if [ ! -e "$path/.git" ]; then
    red "  ✗ $name: $path nie jest repozytorium git"
    blockers=$((blockers + 1))
    continue
  fi

  git -C "$path" fetch origin --quiet 2>/dev/null || true

  branch="$(git -C "$path" branch --show-current 2>/dev/null || echo '(detached)')"
  head="$(git -C "$path" rev-parse --short HEAD 2>/dev/null || echo '?')"
  # Rozdzielone świadomie: niescommitowana zmiana ŚLEDZONEGO pliku to praca,
  # którą sesja mogłaby nadpisać. Nieśledzony plik leżący obok (prywatne
  # notatki, artefakty lokalne) nie zagraża niczemu i nie może blokować
  # otwarcia sesji — inaczej gate zamienia się w codzienną przeszkodę.
  tracked_dirty="$(git -C "$path" status --porcelain --untracked-files=no 2>/dev/null | wc -l | tr -d ' ')"
  untracked="$(git -C "$path" ls-files --others --exclude-standard 2>/dev/null | wc -l | tr -d ' ')"
  dirty=$((tracked_dirty + untracked))
  upstream="$(git -C "$path" rev-parse --abbrev-ref '@{upstream}' 2>/dev/null || echo '')"
  if [ -n "$upstream" ]; then
    behind="$(git -C "$path" rev-list --count "HEAD..$upstream" 2>/dev/null || echo '?')"
    ahead="$(git -C "$path" rev-list --count "$upstream..HEAD" 2>/dev/null || echo '?')"
  else
    behind='-'; ahead='-'
  fi

  marker=''
  [ "$primary" = "true" ] && marker=' (primary)'
  printf '  %s%s: branch=%s HEAD=%s zmienione=%s nieśledzone=%s behind=%s ahead=%s\n' \
    "$name" "$marker" "$branch" "$head" "$tracked_dirty" "$untracked" "$behind" "$ahead"

  # JEDYNY wbudowany blocker: niescommitowane zmiany ŚLEDZONYCH plików na
  # chronionym branchu. Sesja zaczynałaby się od cudzej niezapisanej pracy na
  # branchu, na którym nie wolno commitować.
  if [ "$tracked_dirty" -gt 0 ] && is_protected "$branch" "$protected"; then
    red "    ✗ $tracked_dirty niescommitowanych zmian na chronionym branchu '$branch' — scommituj lub założ branch"
    git -C "$path" status --porcelain --untracked-files=no | head -5 | sed 's/^/        /'
    blockers=$((blockers + 1))
  elif [ "$tracked_dirty" -gt 0 ]; then
    yellow "    ⚠ $tracked_dirty niescommitowanych zmian na '$branch' — dopuszczalne, ale wiedz o tym"
    warnings=$((warnings + 1))
  fi

  if [ "$untracked" -gt 0 ]; then
    yellow "    ⚠ $untracked nieśledzony(ch) plik(ów) — nie blokuje"
    warnings=$((warnings + 1))
  fi

  if [ "$behind" != '-' ] && [ "$behind" != '0' ] && [ "$behind" != '?' ]; then
    yellow "    ⚠ $behind commit(ów) za $upstream — rozważ pull"
    warnings=$((warnings + 1))
  fi
done <<< "$REPOS_TSV"

# --- checks[] z configu ------------------------------------------------------

CHECKS_COUNT="$(jq -r '(.preflight.checks // []) | length' "$CFG")"

if [ "$CHECKS_COUNT" -gt 0 ]; then
  blue "=== Sprawdzenia z configu ($CHECKS_COUNT) ==="

  for i in $(seq 0 $((CHECKS_COUNT - 1))); do
    name="$(jq -r --argjson i "$i" '.preflight.checks[$i].name' "$CFG")"
    cmd="$(jq -r --argjson i "$i" '.preflight.checks[$i].cmd // ""' "$CFG")"
    url="$(jq -r --argjson i "$i" '.preflight.checks[$i].url // ""' "$CFG")"
    expect="$(jq -r --argjson i "$i" '.preflight.checks[$i].expect // 200' "$CFG")"
    cwd="$(jq -r --argjson i "$i" '.preflight.checks[$i].cwd // ""' "$CFG")"
    timeout_s="$(jq -r --argjson i "$i" '.preflight.checks[$i].timeout // ""' "$CFG")"
    blocking="$(jq -r --argjson i "$i" '.preflight.checks[$i].blocking' "$CFG")"

    if [ -n "$url" ]; then
      # Bez -L: `-L` razem z `-w "%{http_code}"` konkatenuje kod per przeskok.
      # Brak sieci → curl zwraca "000" → warn/blocker wg `blocking`, nigdy crash.
      # `tail -1` bo przy ponawianych próbach (DNS) curl wypisuje kod wielokrotnie
      # ("000000"), co przy expect != 200 dałoby fałszywe porównanie.
      : "${timeout_s:=10}"
      code="$(curl -sS -m "$timeout_s" -o /dev/null -w '%{http_code}\n' "$url" 2>/dev/null | tail -1)"
      [ -n "$code" ] || code='000'
      if [ "$code" = "$expect" ]; then
        green "  ✓ $name: $code $url"
      elif [ "$blocking" = 'true' ]; then
        red "  ✗ $name: $code (oczekiwano $expect) $url"
        blockers=$((blockers + 1))
      else
        yellow "  ⚠ $name: $code (oczekiwano $expect) $url — nieblokujące"
        warnings=$((warnings + 1))
      fi
      continue
    fi

    : "${timeout_s:=60}"
    run_dir="$ROOT"
    [ -n "$cwd" ] && run_dir="$ROOT/$cwd"

    # `git -C`-owy odpowiednik dla dowolnej komendy: podproces w nawiasach,
    # więc CWD wywołującego shella nie jest mutowane.
    out="$( ( cd "$run_dir" && timeout "$timeout_s" bash -c "$cmd" ) 2>&1 )"
    rc=$?

    if [ "$rc" -eq 0 ]; then
      green "  ✓ $name: \`$cmd\`"
    elif [ "$blocking" = 'true' ]; then
      red "  ✗ $name: \`$cmd\` exit $rc"
      printf '%s\n' "$out" | tail -5 | sed 's/^/      /'
      blockers=$((blockers + 1))
    else
      yellow "  ⚠ $name: \`$cmd\` exit $rc — nieblokujące"
      printf '%s\n' "$out" | tail -3 | sed 's/^/      /'
      warnings=$((warnings + 1))
    fi
  done
fi

# --- podsumowanie ------------------------------------------------------------

echo
if [ "$blockers" -eq 0 ]; then
  if [ "$warnings" -gt 0 ]; then
    green "═══ Preflight OK — $warnings ostrzeżenie(a), nic blokującego ═══"
  else
    green "═══ Preflight OK ═══"
  fi
  exit 0
else
  red "═══ Preflight ZABLOKOWANY — $blockers blocker(ów), $warnings ostrzeżenie(a) ═══"
  exit 1
fi
