#!/usr/bin/env bash
# flow-config.sh — jedyny czytnik i walidator flow-config.json.
#
# Skille NIGDY nie parsują configu inline. Każde odczytanie pola idzie przez
# ten helper, żeby walidacja schematu i reguła spójności były wymuszane
# w jednym miejscu.
#
# Użycie:
#   flow-config.sh validate [<config>]        # walidacja; exit 0 = OK
#   flow-config.sh get <jq-path> [<config>]   # np. get '.tracking.plansDir'
#   flow-config.sh repos [<config>]           # TSV: name<TAB>abs-path<TAB>remote<TAB>primary
#   flow-config.sh root [<config>]            # absolutny repoRoot
#   flow-config.sh dump [<config>]            # eksport zmiennych FLOW_* do eval
#   flow-config.sh latest <plan-dir> [<config>]  # nazwa najnowszego handoffa planu
#
# Config domyślnie szukany w górę drzewa: docs/workflow/flow-config.json.
# Wynik na stdout, diagnostyka na stderr.

set -euo pipefail

die() { printf 'flow-config: %s\n' "$*" >&2; exit 1; }
warn() { printf 'flow-config: %s\n' "$*" >&2; }

command -v jq >/dev/null 2>&1 || die "brak 'jq' — zainstaluj (apt install jq / brew install jq). Skille flow-* nie parsują JSON-a bez jq."

# Natywny jq na Windowsie kończy linie CRLF. `\r` doklejony do ostatniej kolumny
# TSV (chronione branche) sprawia, że porównanie z nazwą brancha nigdy nie trafia
# — ochrona przestaje działać bez żadnego błędu. Czyścimy u producenta;
# `pipefail` zachowuje kod wyjścia jq.
jq() { command jq "$@" | tr -d '\r'; }

# --- lokalizacja configu -----------------------------------------------------

find_config() {
  local dir="$PWD"
  while [ "$dir" != "/" ]; do
    if [ -f "$dir/docs/workflow/flow-config.json" ]; then
      printf '%s\n' "$dir/docs/workflow/flow-config.json"
      return 0
    fi
    dir="$(dirname "$dir")"
  done
  return 1
}

resolve_config() {
  local given="${1:-}"
  if [ -n "$given" ]; then
    [ -f "$given" ] || die "config nie istnieje: $given"
    printf '%s\n' "$given"
  else
    find_config || die "nie znaleziono docs/workflow/flow-config.json w tym drzewie — to repo nie ma flow. Uruchom /install-session-flow."
  fi
}

# repoRoot względny rozwiązywany wobec katalogu configu (docs/workflow/ → 2 poziomy w górę).
abs_root() {
  local cfg="$1" root
  root="$(jq -r '.repoRoot' "$cfg")"
  case "$root" in
    /*) printf '%s\n' "${root%/}" ;;
    *)  ( cd "$(dirname "$cfg")/../.." && cd "$root" && pwd ) ;;
  esac
}

# --- walidacja ---------------------------------------------------------------
# Walidacja strukturalna w jq (bez zależności od walidatora JSON Schema —
# schemat pozostaje dokumentacją kontraktu i wejściem dla narzędzi zewnętrznych).

validate() {
  local cfg="$1"

  jq empty "$cfg" 2>/dev/null || die "$cfg nie jest poprawnym JSON-em"

  local errors
  errors="$(jq -r '
    def err($m): "  - " + $m;
    [
      (if .version != 1 then err("version musi być 1 (jest: \(.version // "brak"))") else empty end),
      (if (.variant | IN("lite","full") | not) then err("variant musi być \"lite\" albo \"full\"") else empty end),
      (if ((.repoRoot // "") | length) == 0 then err("repoRoot wymagany") else empty end),

      (if (.repos | type) != "array" or (.repos | length) == 0
        then err("repos[] musi mieć co najmniej 1 wpis")
        else empty end),
      (if (.repos | type) == "array" and ([.repos[]? | select((.name // "") == "" or (.path // "") == "")] | length) > 0
        then err("każdy wpis repos[] wymaga name i path")
        else empty end),
      (if (.repos | type) == "array" and ([.repos[]? | select(.primary == true)] | length) != 1
        then err("dokładnie jedno repo musi mieć primary: true (jest: \([.repos[]? | select(.primary == true)] | length))")
        else empty end),

      (if (.docs.mode | IN("in-repo","separate-repo","none") | not)
        then err("docs.mode musi być \"in-repo\", \"separate-repo\" albo \"none\"")
        else empty end),
      (if (.docs.mode | IN("in-repo","separate-repo")) and ((.docs.path // "") | length) == 0
        then err("docs.path wymagany dla docs.mode == \"\(.docs.mode)\"")
        else empty end),
      (if .docs.mode == "separate-repo" and ((.docs.remote // "") | length) == 0
        then err("docs.remote wymagany dla docs.mode == \"separate-repo\"")
        else empty end),
      (if .docs.mode != "separate-repo" and ((.docs.remote // "") | length) > 0
        then err("docs.remote ma sens tylko dla docs.mode == \"separate-repo\"")
        else empty end),

      (if (.tracking.system | IN("plans","tracker") | not)
        then err("tracking.system musi być \"plans\" albo \"tracker\"")
        else empty end),
      (if .tracking.system == "plans" and ((.tracking.plansDir // "") | length) == 0
        then err("tracking.plansDir wymagany dla tracking.system == \"plans\"")
        else empty end),
      (if .tracking.system == "tracker" and ((.tracking.trackerDir // "") | length) == 0
        then err("tracking.trackerDir wymagany dla tracking.system == \"tracker\"")
        else empty end),

      (if ((.naming.handoff // "") | length) == 0 then err("naming.handoff wymagany") else empty end),
      (if ((.naming.retro // "") | length) == 0 then err("naming.retro wymagany") else empty end),

      (if ((.git.branchPrefix // null) == null) then err("git.branchPrefix wymagany") else empty end),
      (if (.git.protectedBranches | type) != "array" then err("git.protectedBranches musi być tablicą") else empty end),
      (if (.git.requirePR | type) != "boolean" then err("git.requirePR musi być boolean") else empty end),

      (if (.preflight.checks | type) == "array"
        then ([ .preflight.checks[]?
                | select(((.cmd // null) == null and (.url // null) == null)
                      or ((.cmd // null) != null and (.url // null) != null)) ]
              | if length > 0 then err("każdy preflight.checks[] wymaga dokładnie jednego z: cmd, url") else empty end)
        else empty end),
      (if (.preflight.checks | type) == "array"
        then ([ .preflight.checks[]? | select((.blocking | type) != "boolean") ]
              | if length > 0 then err("każdy preflight.checks[] wymaga blocking: true|false") else empty end)
        else empty end),
      # Bez tego `preflight.sh` drukuje `✓ null: ...` — `jq -r` renderuje brak
      # pola jako string "null", więc błąd nie wywala się, tylko udaje etykietę.
      (if (.preflight.checks | type) == "array"
        then ([ .preflight.checks[]? | select(((.name // "") | type) != "string" or ((.name // "") | length) == 0) ]
              | if length > 0 then err("każdy preflight.checks[] wymaga niepustego name") else empty end)
        else empty end),

      # REGUŁA SPÓJNOŚCI — auto-commit docs tylko w osobnym repo docs bez PR-flow.
      # UWAGA: `//` w jq traktuje `false` jak brak wartości, więc `(.x // true)`
      # na booleanie zwraca `true` dla `false`. Porównujemy wprost do `== true`.
      (if (.autoCommitDocs == true) and ((.docs.mode != "separate-repo") or (.git.requirePR != false))
        then err("autoCommitDocs: true jest dozwolone WYŁĄCZNIE gdy docs.mode == \"separate-repo\" ORAZ git.requirePR == false (jest: docs.mode=\"\(.docs.mode)\", requirePR=\(.git.requirePR)). Auto-commit do repo z kodem obchodziłby review.")
        else empty end)
    ] | .[]
  ' "$cfg")" || {
    # Błąd jq w trakcie walidacji (np. pole złego typu: "docs": "x") dawał pustą
    # listę błędów, czyli config „poprawny”. `validate` działa w kontekście `if`,
    # gdzie `set -e` nie obowiązuje — stąd jawne sprawdzenie. Fail closed.
    printf 'flow-config: walidacja przerwana — jq zakończył się błędem (pole złego typu?) — %s\n' "$cfg" >&2
    return 1
  }

  if [ -n "$errors" ]; then
    printf 'flow-config: config nieprawidłowy — %s\n' "$cfg" >&2
    printf '%s\n' "$errors" >&2
    return 1
  fi

  # Ścieżki muszą istnieć — literówka w path jest częstsza niż błąd typu.
  local root
  root="$(abs_root "$cfg")" || die "repoRoot nie istnieje: $(jq -r '.repoRoot' "$cfg")"

  local path_errors=0
  while IFS=$'\t' read -r name path _rest; do
    [ -n "$name" ] || continue
    if [ ! -d "$root/$path/.git" ] && [ ! -f "$root/$path/.git" ]; then
      warn "repos[$name].path nie jest repozytorium git: $root/$path"
      path_errors=$((path_errors + 1))
    fi
  done < <(jq -r '.repos[] | [.name, .path] | @tsv' "$cfg")
  [ "$path_errors" -gt 0 ] && return 1

  if [ "$(jq -r '.tracking.system' "$cfg")" = "plans" ]; then
    local plans
    plans="$(jq -r '.tracking.plansDir' "$cfg")"
    [ -d "$root/$plans" ] || { warn "tracking.plansDir nie istnieje: $root/$plans"; return 1; }
  fi

  # Bez {n} w nazwie handoffa `latest` nie wyliczy kolejności sesji — zostaje
  # tylko historyczny symlink _LATEST.md. Ostrzeżenie, nie błąd: stare configi
  # z symlinkiem działają dalej.
  case "$(jq -r '.naming.handoff' "$cfg")" in
    *"{n}"*) ;;
    *) warn "naming.handoff nie zawiera {n} — 'flow-config.sh latest' działa tylko przez symlink _LATEST.md" ;;
  esac

  return 0
}

# --- najnowszy handoff -------------------------------------------------------
# Najnowszy = najwyższy numer sesji {n} w nazwie pasującej do naming.handoff
# (remis: leksykograficznie większa nazwa, czyli późniejsza data). Wyliczany,
# nie przechowywany: osobny wskaźnik (symlink) to drugie źródło prawdy, a na
# Windowsie bez Developer Mode `ln -s` po cichu robi kopię pliku. Działający
# symlink _LATEST.md, jeśli repo go ma, wygrywa — zgodność wsteczna.

latest() {
  local cfg="$1" plan_dir="${2%/}" dir pattern slug re f n best="" bestn=-1
  dir="$plan_dir/handoffs"
  [ -d "$dir" ] || die "brak katalogu handoffów: $dir"

  if [ -L "$dir/_LATEST.md" ] && [ -e "$dir/_LATEST.md" ]; then
    basename "$(readlink "$dir/_LATEST.md")"
    return 0
  fi

  pattern="$(jq -r '.naming.handoff' "$cfg")"
  case "$pattern" in *"{n}"*) ;; *) die "naming.handoff bez {n} i brak działającego _LATEST.md w $dir" ;; esac

  slug="$(basename "$plan_dir")"
  re="${pattern//./\\.}"
  re="${re//\{n\}/([0-9]+)}"
  re="${re//\{date\}/[0-9]{4\}-[0-9]{2\}-[0-9]{2\}}"
  re="${re//\{slug\}/${slug//./\\.}}"
  re="${re//\{phase\}/[0-9]*}"

  for f in "$dir"/*.md; do
    [ -e "$f" ] || continue
    f="$(basename "$f")"
    [[ "$f" =~ ^${re}$ ]] || continue
    n=$((10#${BASH_REMATCH[1]}))
    if [ "$n" -gt "$bestn" ] || { [ "$n" -eq "$bestn" ] && [[ "$f" > "$best" ]]; }; then
      best="$f"; bestn="$n"
    fi
  done

  [ -n "$best" ] || die "żaden plik w $dir nie pasuje do naming.handoff ($pattern)"
  printf '%s\n' "$best"
}

# --- eksport zmiennych -------------------------------------------------------

dump() {
  local cfg="$1" root
  root="$(abs_root "$cfg")"
  printf 'FLOW_CONFIG=%q\n' "$cfg"
  printf 'FLOW_ROOT=%q\n' "$root"
  local keys=(variant docs.mode docs.path docs.remote tracking.system tracking.plansDir
              tracking.trackerDir naming.handoff naming.retro git.branchPrefix git.requirePR
              memoryDir memoryHealthScript autoCommitDocs)
  local k var val
  for k in "${keys[@]}"; do
    var="FLOW_$(printf '%s' "$k" | tr '[:lower:].' '[:upper:]_')"
    # `// ""` NIE zadziała — zjadłoby też `false`. Rozróżniamy null/brak od wartości.
    val="$(jq -r --arg p "$k" '
      getpath($p | split(".")) as $v
      | if $v == null then "" else ($v | tostring) end' "$cfg")"
    # Ścieżki z `~` rozwijamy tu, bo skille dostają je gotowe do użycia.
    case "$k" in
      memoryDir|memoryHealthScript) val="${val/#\~/$HOME}" ;;
    esac
    printf '%s=%q\n' "$var" "$val"
  done
  # Globalna lista chronionych branchy jest tu tylko informacyjnie (raporty,
  # komunikaty). Rozstrzygające jest zawsze `flow-config.sh repos` kolumna 5,
  # która uwzględnia nadpisanie per-repo — nie porównuj branchy z tą zmienną.
  printf 'FLOW_PROTECTED_BRANCHES_GLOBAL=%q\n' "$(jq -r '(.git.protectedBranches // []) | join(" ")' "$cfg")"
}

# --- dispatch ----------------------------------------------------------------

CMD="${1:-}"
case "$CMD" in
  validate)
    CFG="$(resolve_config "${2:-}")"
    if validate "$CFG"; then
      printf 'flow-config: OK — %s\n' "$CFG"
      exit 0
    fi
    exit 1
    ;;
  get)
    [ $# -ge 2 ] || die "użycie: flow-config.sh get <jq-path> [<config>]"
    CFG="$(resolve_config "${3:-}")"
    # `// empty` zjadłoby `false` — rozróżniamy null/brak od wartości falsy.
    jq -r "(${2}) as \$v | if \$v == null then empty else \$v end" "$CFG"
    ;;
  repos)
    CFG="$(resolve_config "${2:-}")"
    ROOT="$(abs_root "$CFG")"
    # Kolumny: name, abs-path, remote, primary, protected-branches.
    #
    # ŻADNE pole nie może być puste. Bash z `IFS=$'\t' read` zapada ciąg
    # kolejnych separatorów w jeden, więc pustka w środku (repo bez `remote`)
    # przesunęłaby wszystkie następne kolumny — a `awk -F'\t'` tego NIE robi,
    # więc w podglądzie wygląda poprawnie i błąd umyka. Stąd znaczniki:
    #   "-"       = brak remote'u
    #   "(none)"  = jawnie pusta lista chronionych branchy (repo bez PR-flow,
    #               gdzie `main` jest normalnym branchem roboczym)
    # Znacznik NIE może zawierać spacji — `read` obcina wiodące i końcowe
    # spacje pola, więc " none" wróciłoby jako "none" i porównanie by nie trafiło.
    #
    # Per-repo `protectedBranches` nadpisuje globalną listę z `git`.
    jq -r --arg root "$ROOT" '
      (.git.protectedBranches // []) as $global
      | .repos[]
      | [ .name,
          ($root + "/" + .path),
          (if ((.remote // "") | length) == 0 then "-" else .remote end),
          (.primary == true | tostring),
          (if has("protectedBranches")
             then (if (.protectedBranches | length) == 0 then "(none)" else (.protectedBranches | join(",")) end)
             else (if ($global | length) == 0 then "(none)" else ($global | join(",")) end)
           end)
        ] | @tsv' "$CFG"
    ;;
  root)
    CFG="$(resolve_config "${2:-}")"
    abs_root "$CFG"
    ;;
  dump)
    CFG="$(resolve_config "${2:-}")"
    dump "$CFG"
    ;;
  latest)
    [ $# -ge 2 ] || die "użycie: flow-config.sh latest <plan-dir> [<config>]"
    CFG="$(resolve_config "${3:-}")"
    latest "$CFG" "$2"
    ;;
  ""|-h|--help|help)
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'
    ;;
  *)
    die "nieznana komenda: $CMD (validate|get|repos|root|dump|latest)"
    ;;
esac
