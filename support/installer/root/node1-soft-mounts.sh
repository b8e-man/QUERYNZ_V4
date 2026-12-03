#!/usr/bin/env bash
# node1's mounts of node2's disk become SOFT, so a dead node2 fails node1's readers instead of hanging them
# (failover plan tranche 6, docs/research/failover-plan-2026-12-03.md; ruling 192, 4 December 2026).
#
# Run by Arthur, on node1, as root, AFTER the integrator has stopped node1's user services that hold the mounts
# (runbook step R1, docs/research/failover-drill-2026-12-04.md):
#
#     ssh -t node1 sudo bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh
#
# What it changes:
#   1. /etc/fstab: every nfs line whose source is node2 (10.0.0.2:) gains `soft,timeo=150,retrans=2` at the front of
#      its options (a `hard` dropped). NFS's default is hard: a reader waits for ever for a server that is gone.
#      Soft with these numbers gives up after about a minute and a half (15 s, 30 s, 45 s over TCP) with an I/O
#      error. Nothing else in the file moves. The file before is kept at /etc/fstab.qv4-before-soft-mounts.
#   2. The alarm's channel file is copied, unread, from the old folder (node2's disk) into node1's own credential
#      folder, /home/user/.querynz/alert-channel.env (owner user, mode 600), when node1 has none. support.alarm reads
#      that copy first, so node2's death no longer takes away the alarm that should report it.
#   3. systemd re-reads fstab; each mount is unmounted (never lazily) and mounted again by its automount on first
#      use, now soft. A mount still busy is named and left as it was; run the script again once it is idle.
#
# Undo:   ssh -t node1 sudo bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh --undo
#         (puts the kept fstab back and remounts; the channel copy stays: remove it by hand if wanted)
# Check:  ssh node1 bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh --check
#         (no root needed; exit 0 when every node2 mount is soft in fstab and as mounted, and the channel copy is
#         there). The checks board shows the same as the boxes check's `node1/mounts` item.
set -euo pipefail

FSTAB=/etc/fstab
KEPT=/etc/fstab.qv4-before-soft-mounts
OPTS="soft,timeo=150,retrans=2"
OTHER="10.0.0.2:"
OWN_CHANNEL=/home/user/.querynz/alert-channel.env
OLD_CHANNEL="/mnt/qv4-old-live/ops/config/alert-channel.env"

targets() {   # the mount points of node2's nfs lines in a file
    awk -v o="$OTHER" '$0 !~ /^[[:space:]]*#/ && index($1, o) == 1 && $3 ~ /^nfs/ {gsub(/\\040/, " ", $2); print $2}' "${1:-$FSTAB}"
}

rewrite() {   # the fstab text with node2's nfs lines made soft; every other line as it was
    awk -v o="$OTHER" -v add="$OPTS" '
        $0 !~ /^[[:space:]]*#/ && index($1, o) == 1 && $3 ~ /^nfs/ && ("," $4 ",") !~ /,soft,/ {
            n = split($4, a, ","); out = add
            for (i = 1; i <= n; i++) if (a[i] != "hard") out = out "," a[i]
            $4 = out
        }
        { print }' "$1"
}

check() {
    local bad=0 t line mounted
    while IFS= read -r t; do
        line=$(awk -v t="$t" '{x = $2; gsub(/\\040/, " ", x)} x == t && $3 ~ /^nfs/ {print $4}' "$FSTAB")
        if [[ ",$line," != *",soft,"* ]]; then echo "HARD in fstab:  $t"; bad=1; continue; fi
        mounted=$(findmnt -n -t nfs,nfs4 -o OPTIONS --mountpoint "$t" 2>/dev/null | head -1 || true)
        if [[ -z "$mounted" ]]; then echo "soft (fstab; not mounted now, its automount mounts it soft): $t"
        elif [[ ",$mounted," == *",soft,"* ]]; then echo "soft:           $t"
        else echo "HARD as mounted (run the script again when idle): $t"; bad=1; fi
    done < <(targets)
    if [[ -f "$OWN_CHANNEL" ]]; then echo "alarm channel:  node1's own copy present"; else echo "alarm channel:  node1 has no own copy"; bad=1; fi
    return $bad
}

remount() {
    systemctl daemon-reload
    local t
    while IFS= read -r t; do
        if findmnt -n -t nfs,nfs4 --mountpoint "$t" >/dev/null 2>&1; then
            if umount "$t" 2>/dev/null; then echo "unmounted:      $t"; else echo "BUSY, left as it was: $t (run again once idle)"; fi
        fi
        timeout 60 ls "$t" >/dev/null 2>&1 || echo "did not mount again within 60 s: $t"
    done < <(targets)
}

case "${1:-apply}" in
    --check) check; exit $? ;;
    --print-new) rewrite "${2:?a file}"; exit 0 ;;    # for the tests: the rewrite of a given file; nothing changed
    --undo)
        [[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
        [[ -f "$KEPT" ]] || { echo "no $KEPT: nothing to undo"; exit 1; }
        cp -p "$KEPT" "$FSTAB"
        echo "fstab put back from $KEPT"
        remount
        exit 0 ;;
    apply) ;;
    *) echo "usage: $0 [--check|--undo|--print-new FILE]"; exit 2 ;;
esac

[[ $EUID -eq 0 ]] || { echo "run with sudo"; exit 1; }
[[ "$(hostname -s)" == node1 ]] || { echo "this is $(hostname -s); the script is for node1"; exit 1; }

[[ -f "$KEPT" ]] || cp -p "$FSTAB" "$KEPT"
tmp=$(mktemp)
rewrite "$FSTAB" > "$tmp"
if ! findmnt --verify --tab-file "$tmp" >/dev/null 2>&1; then
    echo "the new fstab does not verify; nothing changed"; findmnt --verify --tab-file "$tmp" || true; rm -f "$tmp"; exit 1
fi
install -m 644 -o root -g root "$tmp" "$FSTAB"
rm -f "$tmp"
echo "fstab: $(targets | wc -l) node2 mount(s) now say $OPTS (kept: $KEPT)"

if [[ ! -f "$OWN_CHANNEL" ]]; then
    if [[ -f "$OLD_CHANNEL" ]]; then
        install -m 600 -o user -g user "$OLD_CHANNEL" "$OWN_CHANNEL"
        echo "alarm channel copied into node1's own credential folder (not printed)"
    else
        echo "no alarm channel file in the old folder: none copied"
    fi
fi

remount
echo "--- check"
check
