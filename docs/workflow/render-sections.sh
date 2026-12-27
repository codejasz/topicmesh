#!/usr/bin/env bash
# render-sections.sh — generuje ludzko czytelną listę sekcji handoffa
# z required-sections.txt (jedyne źródło).
#
# Wywoływany przez install-session-flow przy scaffoldzie flow-protocol.md
# oraz przez flow-close przy generowaniu szkieletu handoffa. Dzięki temu
# kontrakt (dokument) i walidator (grep) nie mogą się rozjechać — w oryginale
# rozjechały się na 11 vs 12 sekcji.
#
# Użycie:
#   render-sections.sh markdown [<required-sections.txt>]  # numerowana lista do §2
#   render-sections.sh skeleton [<required-sections.txt>]  # szkielet pustego handoffa
#   render-sections.sh count    [<required-sections.txt>]  # liczba sekcji
#
# Walidacja handoffa czyta required-sections.txt bezpośrednio (pętla `while read`
# + `grep -qE`) — nie ma trybu generującego tablicę bashową, bo to byłoby drugie
# miejsce z tą samą listą.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-markdown}"
SRC="${2:-$SCRIPT_DIR/required-sections.txt}"

[ -f "$SRC" ] || { printf 'render-sections: brak %s\n' "$SRC" >&2; exit 1; }

# Zdejmuje z ERE to, co jest składnią regexpa, zostawiając nagłówek do czytania.
human() {
  printf '%s' "$1" \
    | sed -e 's/^\^//' -e 's/\\\*/*/g' -e 's/\\\//\//g' -e 's/\$$//'
}

sections=()
while IFS= read -r line; do
  case "$line" in ''|\#*) continue ;; esac
  sections+=("$line")
done < "$SRC"

case "$MODE" in
  count)
    printf '%s\n' "${#sections[@]}"
    ;;
  markdown)
    n=1
    for s in "${sections[@]}"; do
      printf '%d. `%s`\n' "$n" "$(human "$s")"
      n=$((n + 1))
    done
    ;;
  skeleton)
    for s in "${sections[@]}"; do
      h="$(human "$s")"
      case "$h" in
        '# Handoff prompt')      printf '# Handoff prompt — S{n} <slug>\n\n' ;;
        '> **Master plan:**')    printf '> **Master plan:** [§S{n}](../plan.md#session-{n})\n\n' ;;
        '## '*)                  printf '%s\n\n_TODO_\n\n' "$h" ;;
        *)                       printf '%s\n\n' "$h" ;;
      esac
    done
    ;;
  *)
    printf 'render-sections: nieznany tryb: %s (markdown|skeleton|count)\n' "$MODE" >&2
    exit 1
    ;;
esac
