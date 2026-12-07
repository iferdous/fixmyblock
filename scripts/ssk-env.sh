#!/bin/sh
# Source this file before setting up or running project tools on a Mac.

fixmyblock_ssk=/Volumes/SSK
if [ "$(df -P "$fixmyblock_ssk" 2>/dev/null | awk 'NR == 2 { print $NF }')" != "$fixmyblock_ssk" ] ||
    [ ! -d "$fixmyblock_ssk/FixMyBlock/repo/.git" ]; then
    printf '%s\n' 'Mount the FixMyBlock SSK at /Volumes/SSK before running project tools.' >&2
    unset fixmyblock_ssk
    return 1
fi

FIXMYBLOCK_ROOT="$fixmyblock_ssk/FixMyBlock"
unset fixmyblock_ssk
mkdir -p "$FIXMYBLOCK_ROOT/tmp" "$FIXMYBLOCK_ROOT/cache" || return 1

export FIXMYBLOCK_ROOT
export TMPDIR="$FIXMYBLOCK_ROOT/tmp"
export XDG_CACHE_HOME="$FIXMYBLOCK_ROOT/cache"
export PIP_CACHE_DIR="$XDG_CACHE_HOME/pip"
export RUFF_CACHE_DIR="$XDG_CACHE_HOME/ruff"
export npm_config_cache="$XDG_CACHE_HOME/npm"
export UV_CACHE_DIR="$XDG_CACHE_HOME/uv"
export UV_PYTHON_INSTALL_DIR="$XDG_CACHE_HOME/python"
export HF_HOME="$XDG_CACHE_HOME/huggingface"
export HF_HUB_CACHE="$HF_HOME/hub"
export TORCH_HOME="$XDG_CACHE_HOME/torch"
