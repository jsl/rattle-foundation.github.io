#!/bin/sh
# Installs Rattle for the current user. No root, no sudo, no telemetry.
#
#   curl -fsSL https://rattle-foundation.github.io/install.sh | sh
#   curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- --help
#
# What it does: it reads which release is current from SITE/release.json, downloads that
# archive from the project's GitHub release, compares its sha256 with release.json and with
# the release's SHA256SUMS, and only then unpacks it into ~/.rattle/versions/TAG (through a
# temporary folder and a rename). ~/.rattle/current points at the active version.
#
# Variables for tests and mirrors: RATTLE_HOME (default ~/.rattle), RATTLE_SITE (the site
# that holds release.json), RATTLE_DOWNLOAD_BASE (the folder that holds one folder per tag).
#
# The whole script is one function that is called in the last line, so a download that is cut
# short runs nothing.

SITE_DEFAULT="https://rattle-foundation.github.io"
REPO_DEFAULT="https://github.com/rattle-foundation/rattle"
MARKER="# added by the Rattle installer"
OURS=".rattle-installer"

say() { printf '%s\n' "$*"; }
err() { printf 'error: %s\n' "$*" >&2; }
die() { err "$*"; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

usage() {
    cat <<'EOF'
Installs Rattle for your user, with no root. It keeps every version it installed.

  curl -fsSL https://rattle-foundation.github.io/install.sh | sh -s -- [OPTIONS]

Options:
  --version TAG      Install this release (for example v0.1.0-preview.1). A version
                     that is already installed is switched to, without a download.
  --no-modify-path   Leave your shell's startup files alone and print the line to add.
  --uninstall        Remove what this installer put in ~/.rattle, and its lines in
                     your startup files.
  -h, --help         This text.

Without options it installs the current release. Run it again later to update: the old
version stays, and the last line says how to go back.

Needs Linux on x86-64 with AVX2, Python 3.11 or newer, curl or wget, and tar.
Files go to ~/.rattle (set RATTLE_HOME to use another folder).
EOF
}

fetch_text() { # URL
    if have curl; then curl -fsSL --retry 2 "$1" 2>/dev/null
    else wget -qO- "$1" 2>/dev/null; fi
}

fetch_file() { # URL DESTINATION
    if have curl; then
        if [ -t 2 ]; then curl -fL --retry 3 -# -o "$2" "$1"
        else curl -fsSL --retry 3 -o "$2" "$1"; fi
    else
        wget -q -O "$2" "$1"
    fi
}

sha256_of() { # FILE
    if have sha256sum; then sha256sum "$1" | cut -d' ' -f1
    elif have shasum; then shasum -a 256 "$1" | cut -d' ' -f1
    elif have openssl; then openssl dgst -sha256 "$1" | sed 's/^.*= //'
    else return 1; fi
}

json_get() { # KEY, reads $RELEASE_JSON (one "key": value per line)
    printf '%s\n' "$RELEASE_JSON" | tr -d '\r' |
        sed -n 's/^[[:space:]]*"'"$1"'":[[:space:]]*"\{0,1\}\([^",]*\)"\{0,1\},\{0,1\}[[:space:]]*$/\1/p' |
        head -n 1
}

sums_get() { # FILE, reads $SUMS (the text of SHA256SUMS)
    printf '%s\n' "$SUMS" | tr -d '\r' | awk -v f="$1" '{ n = $2; sub(/^\*/, "", n); if (n == f) { print $1; exit } }'
}

human() { # BYTES -> "643 MB"
    awk -v b="$1" 'BEGIN { if (b >= 1e9) printf "%.1f GB", b / 1e9; else printf "%d MB", (b + 999999) / 1e6 }'
}

# matches REGEX VALUE: the whole value, on one line, fits the extended regex. Everything that comes from
# the network or the environment passes this before it is used, and none of it is ever run as code.
matches() {
    case $2 in *'
'*|"") return 1 ;; esac
    printf '%s\n' "$2" | grep -Eq "^($1)\$"
}

python_ok() {
    have python3 && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null
}

cleanup() {
    [ -n "${TMP:-}" ] && [ -d "$TMP" ] && rm -rf "$TMP"
    # A run that stopped before it installed anything leaves no folders behind.
    if [ -n "${BASE:-}" ]; then rmdir "$BASE" 2>/dev/null; fi
    # shellcheck disable=SC2012 # only the names are counted
    if [ -n "${RH:-}" ] && [ -f "$RH/$OURS" ] && [ "$(ls -A "$RH" 2>/dev/null)" = "$OURS" ]; then
        rm -f "$RH/$OURS"
        rmdir "$RH" 2>/dev/null
    fi
    return 0
}

# shellcheck disable=SC2016 # the $HOME is meant to reach the startup file as it is
env_line() { # prints the line that goes into the startup files
    if [ "$RH" = "$HOME/.rattle" ]; then
        printf '. "$HOME/.rattle/env"  %s\n' "$MARKER"
    else
        printf '. "%s/env"  %s\n' "$(printf '%s' "$RH" | sed 's/[\\"$`]/\\&/g')" "$MARKER"
    fi
}

profile_files() { # the startup files to change, one per line
    printf '%s\n' "$HOME/.profile"
    [ -f "$HOME/.bashrc" ] && printf '%s\n' "$HOME/.bashrc"
    [ -f "$HOME/.bash_profile" ] && printf '%s\n' "$HOME/.bash_profile"
    if [ -f "$HOME/.zshenv" ] || case ${SHELL:-} in */zsh) true ;; *) false ;; esac; then
        printf '%s\n' "$HOME/.zshenv"
    fi
    return 0
}

# shellcheck disable=SC2016 # the $PATH is meant to reach the env file as it is
write_env_file() {
    esc=$(printf '%s' "$RH" | sed 's/[\\"$`]/\\&/g')
    {
        printf '# The folder of the active Rattle, put on PATH once.\n'
        printf 'case ":${PATH}:" in\n'
        printf '    *":%s/current:"*) ;;\n' "$esc"
        printf '    *) export PATH="%s/current:$PATH" ;;\n' "$esc"
        printf 'esac\n'
    } >"$RH/env"
}

add_to_profiles() {
    line=$(env_line)
    changed=""
    list=$(profile_files)
    oldifs=$IFS
    IFS='
'
    for f in $list; do
        if [ -f "$f" ] && grep -F -q "$MARKER" "$f"; then continue; fi
        if printf '\n%s\n' "$line" >>"$f" 2>/dev/null; then
            changed="$changed
  $f"
        else
            err "could not write to $f"
        fi
    done
    IFS=$oldifs
    CHANGED_FILES=$changed
}

remove_from_profiles() {
    profile_files | while IFS= read -r f; do
        [ -f "$f" ] || continue
        grep -F -q "$MARKER" "$f" || continue
        t=$(mktemp "${TMPDIR:-/tmp}/rattle-profile.XXXXXX") || continue
        grep -F -v "$MARKER" "$f" >"$t"
        cat "$t" >"$f"
        rm -f "$t"
        say "  removed its line from $f"
    done
}

do_uninstall() {
    case $RH in ""|/) die "refusing to remove from '$RH'" ;; esac
    if [ ! -f "$RH/$OURS" ]; then
        if [ -e "$RH" ]; then
            say "$RH has no $OURS file, so it was not made by this installer, and nothing was removed."
            say "If Rattle is in there and you want it gone, delete by hand: $RH/versions, $RH/current and $RH/env,"
            say "and the lines that end in '$MARKER' in your startup files."
        else
            say "Nothing to remove: $RH does not exist."
        fi
        return 0
    fi
    # Only what is ours: a version folder holds cargo-rattle, and a leftover of a run that was cut short is .tmp-*.
    if [ -d "$RH/versions" ]; then
        for d in "$RH/versions"/* "$RH/versions"/.tmp-*; do
            [ -d "$d" ] || continue
            case $d in */.tmp-*) rm -rf "$d" ;; *) if [ -e "$d/cargo-rattle" ]; then rm -rf "$d"; fi ;; esac
        done
        rmdir "$RH/versions" 2>/dev/null
    fi
    [ -L "$RH/current" ] && rm -f "$RH/current"
    rm -f "$RH/env" "$RH/$OURS"
    rmdir "$RH" 2>/dev/null
    say "Removed the Rattle versions in $RH."
    remove_from_profiles
    if [ -d "$RH" ]; then
        # shellcheck disable=SC2012 # only shown to the reader
        say "Left in $RH, because this installer did not make it: $(ls -A "$RH" | tr '\n' ' ')"
    fi
    say "Open a new terminal so that PATH forgets it."
}

check_system() {
    os=$(uname -s 2>/dev/null)
    arch=$(uname -m 2>/dev/null)
    case $os in
        Linux) ;;
        Darwin)
            say "Rattle has no download for the Mac yet, so nothing was installed."
            say "What works there today: the proof checker AnTT, on Apple silicon: $SITE/install/"
            say "The Mac port is issue 192: $REPO_DEFAULT/issues/192"
            exit 1 ;;
        MINGW*|MSYS*|CYGWIN*)
            say "This is a Windows shell. Open PowerShell and run:"
            say "  irm $SITE/install.ps1 | iex"
            exit 1 ;;
        *)
            say "Rattle runs on Linux (x86-64) and Windows (x86-64). This system is $os $arch, so nothing was installed."
            exit 1 ;;
    esac
    case $arch in
        x86_64|amd64) ;;
        *)
            say "Rattle for Linux needs an x86-64 processor. This one is $arch, so nothing was installed."
            say "What works there today: the proof checker AnTT, built from source."
            exit 1 ;;
    esac
    if [ -r /proc/cpuinfo ] && ! grep -qw avx2 /proc/cpuinfo; then
        say "This processor has no AVX2, which Rattle needs, so nothing was installed."
        exit 1
    fi
}

main() {
    set -u
    SITE=${RATTLE_SITE:-$SITE_DEFAULT}
    version="" uninstall=0 modify_path=1
    while [ $# -gt 0 ]; do
        case $1 in
            --version) [ $# -ge 2 ] || die "--version needs a name, for example --version v0.1.0-preview.1"
                       version=$2; shift 2 ;;
            --version=*) version=${1#--version=}; shift ;;
            --uninstall) uninstall=1; shift ;;
            --no-modify-path) modify_path=0; shift ;;
            -h|--help) usage; return 0 ;;
            *) die "unknown option $1 (try --help)" ;;
        esac
    done

    [ -n "${HOME:-}" ] || [ -n "${RATTLE_HOME:-}" ] || die "HOME is not set"
    RH=${RATTLE_HOME:-$HOME/.rattle}
    case $RH in /*) ;; *) die "RATTLE_HOME must be an absolute path" ;; esac
    case $RH in *'
'*) die "RATTLE_HOME must not hold a line break" ;; esac

    if [ "$uninstall" = 1 ]; then
        say "Removing the Rattle versions in $RH and the lines this installer added to your startup files."
        do_uninstall; return 0
    fi
    if [ "$modify_path" = 1 ]; then
        say "Installing Rattle: downloading from github.com/rattle-foundation/rattle, unpacking into $RH, and adding one line to your shell's startup files. No root."
    else
        say "Installing Rattle: downloading from github.com/rattle-foundation/rattle and unpacking into $RH. Your startup files stay as they are. No root."
    fi

    check_system

    case $version in
        "") ;;
        *[!A-Za-z0-9._-]*|.*|-*) die "'$version' is not a release name" ;;
        v*) ;;
        *) version=v$version ;;
    esac

    have curl || have wget || die "this needs curl or wget, and neither is installed"
    have tar || die "this needs tar, and it is not installed"
    sha256_of /dev/null >/dev/null 2>&1 || die "this needs sha256sum, shasum or openssl, and none is installed"
    if ! python_ok; then
        if have python3; then
            die "Rattle needs Python 3.11 or newer, and this python3 is $(python3 -V 2>&1 | sed 's/^Python //'). Nothing was installed."
        else
            die "Rattle needs Python 3.11 or newer, and python3 is not installed. Nothing was installed."
        fi
    fi

    # Which release.
    if [ -n "$version" ]; then
        RELEASE_JSON=$(fetch_text "$SITE/releases/$version.json") || RELEASE_JSON=""
        [ -n "$RELEASE_JSON" ] || RELEASE_JSON=$(fetch_text "$SITE/release.json") || RELEASE_JSON=""
        [ "$(json_get tag)" = "$version" ] || RELEASE_JSON=""
    else
        RELEASE_JSON=$(fetch_text "$SITE/release.json") || RELEASE_JSON=""
        [ -n "$RELEASE_JSON" ] || die "could not read $SITE/release.json. Are you online?"
    fi
    if [ -n "$RELEASE_JSON" ]; then
        tag=$(json_get tag); name=$(json_get name)
        file=$(json_get linux_file); want=$(json_get linux_sha256)
        bytes=$(json_get linux_bytes); unpacked=$(json_get linux_unpacked_bytes)
        repo=$(json_get repo); sums_name=$(json_get sums_file)
        [ -n "$tag" ] && [ -n "$file" ] && [ -n "$want" ] && [ -n "$bytes" ] || die "release.json on the site is not complete"
        matches 'v?[A-Za-z0-9][A-Za-z0-9._-]{0,63}' "$tag" || die "release.json: the tag is not a release name"
        matches '[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}' "$name" || die "release.json: the name has odd characters"
        matches 'rattle-x86_64-linux\.tar\.(gz|xz)' "$file" || die "release.json: the archive name is not one that Rattle publishes"
        matches '[0-9a-f]{64}' "$want" || die "release.json: the checksum is not 64 hex digits"
        matches '[0-9]{1,12}' "$bytes" || die "release.json: the size is not a number"
        [ -z "$unpacked" ] || matches '[0-9]{1,13}' "$unpacked" || die "release.json: the unpacked size is not a number"
        [ -z "$repo" ] || matches 'https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+' "$repo" || die "release.json: the repository is not on github.com"
        [ -z "$sums_name" ] || [ "$sums_name" = SHA256SUMS ] || die "release.json: the checksum file is not SHA256SUMS"
    else
        tag=$version name=$version file="" want="" bytes="" unpacked=""
        repo=""; sums_name=SHA256SUMS
    fi
    : "${repo:=$REPO_DEFAULT}" "${sums_name:=SHA256SUMS}"
    dl=${RATTLE_DOWNLOAD_BASE:-$repo/releases/download}

    base=$RH/versions
    old=""
    if [ -L "$RH/current" ]; then old=$(readlink "$RH/current" 2>/dev/null | sed 's|.*/||'); fi

    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM
    BASE=$base
    mkdir -p "$base" 2>/dev/null || die "cannot create $base"
    if [ ! -f "$RH/$OURS" ]; then
        printf '%s\n' "Made by the Rattle installer ($SITE_DEFAULT/install.sh). Uninstall removes only the versions in here." >"$RH/$OURS" ||
            die "cannot write in $RH"
    fi

    if [ -d "$base/$tag" ]; then
        say "Rattle $name ($tag) is already installed."
    else
        # Leftovers of a run that was killed.
        for d in "$base"/.tmp-*; do
            [ -d "$d" ] || continue
            p=${d##*.tmp-}
            matches '[0-9]{1,9}' "$p" || continue
            kill -0 "$p" 2>/dev/null || rm -rf "$d"
        done

        # The checksums of the release.
        SUMS=$(fetch_text "$dl/$tag/$sums_name") || SUMS=""
        [ -n "$SUMS" ] || die "could not read $dl/$tag/$sums_name. Is $tag a release of this project?"
        if [ -z "$file" ]; then
            for f in rattle-x86_64-linux.tar.xz rattle-x86_64-linux.tar.gz; do
                if [ -n "$(sums_get "$f")" ]; then file=$f; break; fi
            done
            [ -n "$file" ] || die "$tag has no Linux archive"
            say "The site has no record of $tag, so only its SHA256SUMS can check the download."
        fi
        sums_hash=$(sums_get "$file")
        [ -n "$sums_hash" ] || die "SHA256SUMS of $tag does not list $file"
        matches '[0-9a-f]{64}' "$sums_hash" || die "SHA256SUMS of $tag holds no checksum for $file"
        if [ -n "$want" ] && [ "$want" != "$sums_hash" ]; then
            err "the checksum of $file differs between the site and the release:"
            err "  site:    $want"
            err "  release: $sums_hash"
            die "Nothing was downloaded."
        fi
        [ -n "$want" ] || want=$sums_hash

        case $file in
            *.tar.xz)
                if have xz; then
                    unpack=xz
                elif python3 -c 'import lzma' 2>/dev/null; then
                    unpack=python
                    say "xz is not installed, so Python will unpack the archive. That takes longer; the package xz (or xz-utils) is quicker."
                else
                    die "this release is a .tar.xz and neither xz nor Python's lzma is available. Install xz (package xz or xz-utils) and run this again."
                fi ;;
            *.tar.gz|*.tgz) unpack=gzip; have gzip || die "gzip is not installed" ;;
            *) die "do not know how to unpack $file" ;;
        esac

        # Disk: the archive and what it unpacks to are on disk together for a moment.
        if [ -n "$bytes" ]; then
            need=$(( (${unpacked:-0} + bytes) / 1024 + 1 ))
            free=$(df -Pk "$base" 2>/dev/null | awk 'NR == 2 { print $4 }')
            if [ -n "$free" ] && [ "$free" -lt "$need" ]; then
                die "not enough free disk in $base: $(human $((need * 1024))) are needed (download and unpacked), $(human $((free * 1024))) are free. Nothing was installed."
            fi
        fi

        TMP=$base/.tmp-$$
        rm -rf "$TMP"
        mkdir "$TMP" || die "cannot create $TMP"

        say "Downloading Rattle $name ($tag), $(human "${bytes:-0}")"
        fetch_file "$dl/$tag/$file" "$TMP/$file" || die "the download failed. Nothing was installed."

        got=$(sha256_of "$TMP/$file")
        if [ "$got" != "$want" ] || [ "$got" != "$sums_hash" ]; then
            err "the checksum of the download is wrong, so nothing was unpacked."
            err "  downloaded: $got"
            err "  expected:   $want"
            die "Nothing was installed."
        fi
        say "Checksum ok."

        say "Unpacking"
        mkdir "$TMP/x"
        if [ "$unpack" = python ]; then
            (cd "$TMP/x" && python3 -c 'import sys, tarfile
t = tarfile.open(sys.argv[1])
t.extractall(".", **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))' "$TMP/$file")
        else
            (cd "$TMP/x" && "$unpack" -dc "$TMP/$file" | tar xf -)
        fi
        # shellcheck disable=SC2181 # the two branches above end in the status that matters
        if [ $? -ne 0 ]; then
            die "the archive could not be unpacked. Nothing was installed."
        fi
        rm -f "$TMP/$file"
        top=$TMP/x
        set -- "$TMP"/x/*
        if [ $# = 1 ] && [ -d "$1" ]; then top=$1; fi
        [ -e "$top/cargo-rattle" ] || die "the archive does not hold cargo-rattle. Nothing was installed."
        mv "$top" "$base/$tag" || die "could not move the new version into place. Nothing was installed."
        say "Installed in $base/$tag"
    fi

    trap - EXIT
    cleanup
    ln -sfn "$base/$tag" "$RH/current" || die "could not point $RH/current at $tag"
    write_env_file

    CHANGED_FILES=""
    if [ "$modify_path" = 1 ]; then
        add_to_profiles
    fi

    echo
    if [ "$modify_path" = 1 ]; then
        if [ -n "$CHANGED_FILES" ]; then
            say "Added this line, so that new terminals find Rattle, to:$CHANGED_FILES"
            say "  $(env_line | sed "s/  $MARKER\$//")"
        else
            say "Your startup files already put Rattle on PATH."
        fi
        say "Open a new terminal, or run in this one:  . \"$RH/env\""
    else
        say "To put Rattle on PATH, add this line to your shell's startup file:"
        say "  . \"$RH/env\""
    fi
    case ${SHELL:-} in */fish) say "For fish: fish_add_path \"$RH/current\"" ;; esac
    say "Then try:  cargo-rattle new hello && cd hello && cargo-rattle run"
    if [ -n "$old" ] && [ "$old" != "$tag" ]; then
        echo
        say "Kept $old. To go back:  curl -fsSL $SITE/install.sh | sh -s -- --version $old"
    fi
    say "To remove everything:  curl -fsSL $SITE/install.sh | sh -s -- --uninstall"
    return 0
}

main "$@"
