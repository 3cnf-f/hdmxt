# bash completion for hdmxt. Source it, or copy to /etc/bash_completion.d/hdmxt.
#
#   source scripts/hdmxt.bash
#
# Session and window names are queried live from hdmxtd; there is no cache.
_hdmxt() {
  local cur prev session cmd ci i
  cur=${COMP_WORDS[COMP_CWORD]}
  prev=${COMP_WORDS[COMP_CWORD-1]}
  session=""
  for ((i = 1; i < COMP_CWORD; i++)); do
    case ${COMP_WORDS[i]} in
      -s | --session) session=${COMP_WORDS[i + 1]} ;;
    esac
  done

  if [[ $prev == -s || $prev == --session ]]; then
    mapfile -t COMPREPLY < <(compgen -W "$(hdmxt complete sessions 2>/dev/null)" -- "$cur")
    return
  fi

  ci=1
  [[ ${COMP_WORDS[1]} == -s || ${COMP_WORDS[1]} == --session ]] && ci=3

  if ((COMP_CWORD <= ci)); then
    mapfile -t COMPREPLY < <(compgen -W "$(hdmxt complete commands 2>/dev/null)" -- "$cur")
    return
  fi

  cmd=${COMP_WORDS[ci]}

  if [[ $prev == --window || $prev == -w ]]; then
    mapfile -t COMPREPLY < <(compgen -W "$(hdmxt ${session:+--session "$session"} complete windows 2>/dev/null)" -- "$cur")
    return
  fi

  if [[ $cur == -* ]]; then
    case $cmd in
      file) mapfile -t COMPREPLY < <(compgen -W "--type --title --window" -- "$cur") ;;
      pick) mapfile -t COMPREPLY < <(compgen -W "--prompt --req --timeout --window" -- "$cur") ;;
      wait) mapfile -t COMPREPLY < <(compgen -W "--req --timeout" -- "$cur") ;;
      move-overlay) mapfile -t COMPREPLY < <(compgen -W "--px --window" -- "$cur") ;;
      *) mapfile -t COMPREPLY < <(compgen -W "--window" -- "$cur") ;;
    esac
    return
  fi

  case $cmd in
    move-overlay)
      if ((COMP_CWORD == ci + 1)); then
        mapfile -t COMPREPLY < <(compgen -W "left right up down" -- "$cur")
      else
        mapfile -t COMPREPLY < <(compgen -W "$(hdmxt ${session:+--session "$session"} complete windows 2>/dev/null)" -- "$cur")
      fi
      ;;
    file) mapfile -t COMPREPLY < <(compgen -f -- "$cur") ;;
    *-overlay)
      mapfile -t COMPREPLY < <(compgen -W "$(hdmxt ${session:+--session "$session"} complete windows 2>/dev/null)" -- "$cur")
      ;;
  esac
}

complete -F _hdmxt hdmxt
