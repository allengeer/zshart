[[ -o interactive ]] || return 0
typeset -g _za_root=${${(%):-%x}:A:h}
typeset -g _za_py=${GPU_PYTHON:-"$HOME/Library/Application Support/GPU Pipeline/venv/bin/python"}
if [[ ${ZSHART_CAPTURE:-0} == 1 ]]; then
  coproc "$_za_py" "$_za_root/helper.py" capture "$ZSH_VERSION" "${ZSHART_MODEL:-v3}"
  exec {za_in}<&p {za_out}>&p
  command_not_found_handler() {
    local reply
    print -ru $za_out -- "${*:2}" || return 127
    IFS= read -r -u $za_in reply || return 127
    print -r -- "$reply"
  }
  return 0
fi
# Reinstall functions on source, including over 0.1.0, without replacing
# the session channel, history or disable state.
# The provider worker uses GPU_PYTHON separately. Avoid PATH or cwd lookup.
typeset -g _za_runtime
for _za_runtime in /opt/homebrew/bin/python3 /usr/local/bin/python3 "$_za_py" /usr/bin/python3; do
  if [[ $_za_runtime == /* && -x $_za_runtime ]]; then
    _za_py=$_za_runtime
    break
  fi
done
autoload -Uz add-zsh-hook
typeset -ga _za_privacy
typeset -gi _za_disabled=${_za_disabled:-0}
if [[ -z ${_za_fd-} ]]; then
  typeset -ga _za_grants=() _za_history=()
  typeset -g _za_pending='' _za_dir
  _za_dir=$(mktemp -d "${TMPDIR:-/tmp}/zshart.XXXXXXXX") || return 1
  mkfifo -m 600 "$_za_dir/grants" || return 1
  exec {_za_fd}<>"$_za_dir/grants" || return 1
  command rm -f "$_za_dir/grants"
  command rmdir "$_za_dir"
fi
# Settings writes replace the inode. Recheck only on changes, including
# changes made from a different shell, and discard any in-flight history.
zmodload -F zsh/stat b:zstat || return 1
typeset -gi _za_persistent=${_za_persistent:-0}
typeset -g _za_revision=${_za_revision-}
_za_sync() {
  emulate -L zsh
  local file="$HOME/.config/zshart/config.json" revision=absent
  local -A meta
  local kind epoch marker
  for kind in privacy grants; do
    marker="$HOME/.config/zshart/$kind.epoch"
    epoch=none
    if [[ -f $marker && ! -L $marker ]]; then
      epoch=$(<"$marker")
    fi
    if [[ $kind == privacy && $epoch != ${_za_privacy_epoch-} ]]; then
      typeset -g _za_privacy_epoch=$epoch
      _za_privacy=()
    elif [[ $kind == grants && $epoch != ${_za_grants_epoch-} ]]; then
      typeset -g _za_grants_epoch=$epoch
      _za_grants=()
    fi
  done
  if [[ -e $file || -L $file ]]; then
    zstat -L -H meta "$file" 2>/dev/null || { _za_revision=; _za_persistent=1; _za_history=(); _za_pending=''; return 0; }
    revision="$meta[device]:$meta[inode]:$meta[mtime]:$meta[size]"
  fi
  if [[ $revision != $_za_revision ]]; then
    _za_revision=$revision
    _za_history=()
    _za_pending=''
    _za_persistent=0
    if [[ $revision != absent ]]; then
      local -i rc=0
      "$_za_py" -I "$_za_root/helper.py" config active "$_za_fd" || rc=$?
      (( rc == 0 )) || _za_persistent=1
      # An unreadable file may be repaired without changing its inode.
      (( rc <= 1 )) || _za_revision=
    fi
  fi
  return 0
}
_za_before() {
  _za_sync
  _za_pending=''
  (( _za_disabled || _za_persistent )) || _za_pending=$1
  return 0
}
_za_after() {
  emulate -L zsh
  _za_sync
  local key
  while IFS= read -r -t 0 -u $_za_fd key; do
    [[ $key =~ '^privacy:[A-Za-z_][A-Za-z0-9_]{0,254}$' ]] && _za_privacy+=("${key#privacy:}")
    [[ $key == disable ]] && _za_disabled=1
    [[ $key =~ '^[a-f0-9]{64}$' ]] && _za_grants+=("$key")
  done
  if [[ $_za_disabled == 0 && $_za_persistent == 0 && $_za_pending != zshart-config* && -n $_za_pending && ${ZSHART_HISTORY_DEPTH:-5} != 0 ]]; then
    _za_history+=("$_za_pending")
    (( ${#_za_history} > 50 )) && _za_history=("${(@)_za_history[-50,-1]}")
  fi
  _za_pending=''
  return 0
}
add-zsh-hook preexec _za_before
add-zsh-hook precmd _za_after
zshart-grants() {
  emulate -L zsh
  case $1 in
    list)
      print -rl -- 'session' "${_za_grants[@]}" 'permanent'
      "$_za_py" -I "$_za_root/helper.py" list ;;
    revoke-all)
      "$_za_py" -I "$_za_root/helper.py" clear-grants || return $?
      _za_grants=() ;;
    revoke)
      [[ $2 =~ '^[a-f0-9]{64}$' ]] || return 1
      _za_grants=("${(@)_za_grants:#$2}")
      "$_za_py" -I "$_za_root/helper.py" revoke "$2" ;;
    *) print -u2 'usage: zshart-grants list | revoke HASH | revoke-all'; return 1 ;;
  esac
}
zshart-config() {
  emulate -L zsh
  (( $# )) || set -- status
  case $1 in
    status) if (( _za_disabled )); then print 'Disabled for this session'; return 0; fi ;;
    doctor) "$_za_py" -I "$_za_root/helper.py" doctor; return $? ;;
    privacy)
      if [[ $# == 2 && $2 == revoke-all ]]; then
        "$_za_py" -I "$_za_root/helper.py" clear-privacy || return $?
        _za_privacy=()
        return 0
      fi
      if [[ $# == 1 || ( $# == 2 && $2 == list ) ]]; then
        local name
        for name in "${_za_privacy[@]}"; do print -r -- "$name session"; done
        "$_za_py" -I "$_za_root/helper.py" privacy list
        return $?
      fi
      if [[ $# != 3 || ! $2 =~ '^[A-Za-z_][A-Za-z0-9_]{0,254}$' || ! $3 =~ '^(once|session|hour|day|permanent|revoke)$' ]]; then
        print -u2 'usage: zshart-config privacy NAME once|session|hour|day|permanent|revoke'
        return 1
      fi
      "$_za_py" -I "$_za_root/helper.py" privacy "$2" "$3" || return $?
      _za_privacy=("${(@)_za_privacy:#$2}")
      [[ $3 == session ]] && _za_privacy+=("$2")
      return 0 ;;
    suggestions)
      [[ $# == 2 && ( $2 == on || $2 == off ) ]] || { print -u2 'usage: zshart-config suggestions on|off'; return 1; }
      "$_za_py" -I "$_za_root/helper.py" config suggestions "$_za_fd" "$2"
      return $? ;;
    setup|disable|enable|reset) ;;
    *) print -u2 'usage: zshart-config status | setup | enable | disable | reset | privacy | suggestions on|off'; return 1 ;;
  esac
  "$_za_py" -I "$_za_root/helper.py" config "$1" "$_za_fd" || return $?
  [[ $1 == reset ]] && _za_privacy=()
  if [[ $1 == enable || $1 == reset ]]; then
    _za_disabled=0
    _za_history=()
  fi
  return 0
}
command_not_found_handler() {
  emulate -L zsh
  _za_sync
  (( _za_disabled || _za_persistent )) && return 127
  [[ -t 0 && -t 1 && -t 2 ]] || return 127
  # Zsh parses the reserved word time before invoking this handler.
  # Restore it only for a missing 'in' command in a time question.
  if [[ $1 == in && $# -ge 2 && $_za_pending =~ '^[[:space:]]*time[[:space:]]+in[[:space:]]+' ]]; then
    set -- time "$@"
  fi
  printf '%s\0' "${(j: :)_za_grants}" "privacy:${(j: :)_za_privacy}" "${_za_history[@]}" |
    ZDOTDIR="${ZDOTDIR:-$HOME}" "$_za_py" -I "$_za_root/helper.py" run-scoped "$ZSH_VERSION" "${ZSHART_HISTORY_DEPTH:-5}" "$_za_fd" "$@"
}

# Keep who flags, operands, pipes and existing definitions native.
if (( ! $+functions[who] && ! $+aliases[who] )); then
  function who {
    _za_sync
    local phrase="$*"
    local query='^(logged in last[?]?|last (edited|modified|changed) .+)$'
    if [[ -t 0 && -t 1 && -t 2 && ${(L)phrase} =~ $query && ! -e $1 && ! -L $1 ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      command_not_found_handler who "$@"
    else
      command who "$@"
    fi
  }
fi

# Zsh resolves "where" before command_not_found_handler. Only intercept
# location questions at the interactive prompt. Preserve custom definitions.
if (( ! $+functions[where] && ! $+aliases[where] )); then
  function where {
    _za_sync
    if [[ $# -ge 2 && ( $1 == is || $1 == are ) && -t 0 && -t 1 && -t 2 ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      command_not_found_handler where "$@"
    else
      builtin where "$@"
    fi
  }
fi
# Only an explicit volume request can change the interactive shell's cwd.
_za_volume() {
  emulate -L zsh
  [[ -t 0 && -t 1 && -t 2 ]] || return 2
  local phrase="$*" target arg
  local pattern='^(go to (the )?.+ volume|(find|search for) (the )?.+ volume and go there)$'
  [[ ${(L)phrase} == "go into "?* || ${(L)phrase} =~ $pattern ]] || return 2
  _za_sync
  (( _za_disabled || _za_persistent )) && return 2
  if [[ ${(L)phrase} != "go into "* ]]; then
    for arg in "${@:2}"; do
      [[ -e $arg || -L $arg ]] && return 2
    done
  fi
  target=$("$_za_py" -I "$_za_root/helper.py" volume "$phrase") || return 127
  [[ -d $target && ! -L $target ]] || return 127
  [[ ( $target == /Volumes/* && ${target:h} == /Volumes ) ||
     ( $target == ./* && ${target:h} == . && ${target:t} != (.|..) ) ]] || return 127
  builtin cd -- "$target" || return 127
}

if (( ! $+functions[go] && ! $+aliases[go] )); then
  function go {
    local rc=0
    _za_volume go "$@" || rc=$?
    (( rc == 2 )) || return $rc
    command go "$@"
  }
fi
if (( ! $+functions[search] && ! $+aliases[search] )); then
  function search {
    local rc=0
    _za_volume search "$@" || rc=$?
    (( rc == 2 )) || return $rc
    command search "$@"
  }
fi
zshart-ask() {
  (( $# )) || { print -u2 'usage: zshart-ask prompt'; return 1; }
  local rc=0
  _za_volume "$@" || rc=$?
  (( rc == 2 )) || return $rc
  command_not_found_handler "$@"
}

# Leave normal utility syntax, pipelines and custom definitions alone.
# Refresh our own wrapper when sourcing over a previous installation.
if (( ! $+aliases[what] )) && { (( ! $+functions[what] )) ||
    [[ ${functions_source[what]-} == */zshart.zsh && ${functions[what]} == *'command_not_found_handler what '* ]]; }; then
  function what {
    _za_sync
    local question='^(ports does [a-z0-9_][a-z0-9_.-]* listen on|processes use port [0-9]{1,5}|(time is it|year is it) in (china|beijing|shanghai|tokyo|london|chicago|sydney|utc|[a-z_]+(/[a-z_+-]+){1,2}))$'
    local phrase="$*"
    if [[ -t 0 && -t 1 && -t 2 && $1 == user && $2 == last && ( $3 == edited || $3 == modified || $3 == changed ) && $# -ge 4 && ! -e user && ! -L user ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      command_not_found_handler what "$@"
      return $?
    fi
    if [[ -t 0 && -t 1 && -t 2 && ( ${(L)phrase} =~ $question ||
          ( $# == 3 && ${(L)1} == time && ( ${(L)2} == is || ${(L)2} == id ) && ${(L)3} == it ) ) ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      local operand
      for operand in "$@"; do
        if [[ -e $operand || -L $operand ]]; then
          command what "$@"
          return $?
        fi
      done
      command_not_found_handler what "$@"
      return $?
    fi
    if [[ $# -ge 2 && ( $1 == is || $1 == are ) && -t 0 && -t 1 && -t 2 ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      command_not_found_handler what "$@"
    else
      command what "$@"
    fi
  }
fi
if (( ! $+functions[find] && ! $+aliases[find] )); then
  function find {
    local rc=0
    _za_volume find "$@" || rc=$?
    (( rc == 2 )) || return $rc
    _za_sync
    if [[ $# -ge 3 && ( $1 == files || $1 == directories || $1 == folders ) &&
          ( $2 == with || $2 == containing || $2 == named || $2 == matching ) &&
          -t 0 && -t 1 && -t 2 && ! -e $1 && ! -L $1 ]] &&
        (( ! _za_disabled && ! _za_persistent )); then
      command_not_found_handler find "$@"
    else
      command find "$@"
    fi
  }
fi

if (( ! $+functions[zshart-plan] && ! $+aliases[zshart-plan] )); then
  function zshart-plan {
    command_not_found_handler zshart-plan "$@"
  }
fi

if (( ! $+functions[zshart-edit] && ! $+aliases[zshart-edit] )); then
  function zshart-edit {
    command_not_found_handler zshart-edit "$@"
  }
fi

# Opt in with bindkey '^X^A' zshart-preview. Never replace accept-line or
# turn the input buffer into shell source, even for a failed submission.
_za_preview_widget() {
  emulate -L zsh
  _za_sync
  if (( _za_disabled || _za_persistent )); then
    zle -M 'Zshart is disabled'
    return 0
  fi
  if [[ $BUFFER != *[![:space:]]* || $BUFFER == *[[:cntrl:]]* || -n $PREBUFFER ]]; then
    zle -M 'Zshart preview needs a single line'
    return 0
  fi
  local -x ZSHART_PREVIEW=1
  local -i rc=0
  zle -I
  # ZLE normally redirects widget stdin away from the terminal.
  zshart-ask "$BUFFER" </dev/tty || rc=$?
  if (( rc == 0 )); then
    BUFFER=''
    CURSOR=0
  fi
  zle reset-prompt
  return 0
}
if [[ -z ${widgets[zshart-preview]-} ]]; then
  zle -N zshart-preview _za_preview_widget
fi
