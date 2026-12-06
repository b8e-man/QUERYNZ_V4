import sys

import os

argv = sys.argv[1:]
# --mode=resend|extend and --extend-locks=0|1 set the copy's MODE and EXTEND_LOCKS for this run (read at import), so the
# job's command carries the setting and the code's defaults stay what the tests pin (backup rework, 6 December 2026)
for a in [a for a in argv if a.startswith(("--mode=", "--extend-locks="))]:
    k, v = a.split("=", 1)
    os.environ["QV4_OFFSITE_MODE" if k == "--mode" else "QV4_OFFSITE_EXTEND_LOCKS"] = v
    argv.remove(a)
if argv[:1] == ["copy"]:
    from support.offsite.copy import run_job
    sys.exit(run_job(argv[1:]))
if argv[:1] == ["plan"]:
    from support.offsite.copy import plan
    sys.exit(plan())
if argv[:1] == ["trim"]:
    from support.offsite.copy import trim_report
    sys.exit(trim_report())
if argv[:1] == ["restore"]:
    from support.offsite.restore import main as restore_main
    sys.exit(restore_main(argv[1:]))
print("usage: python -m support.offsite copy [--full] [--local] | plan | trim | restore [--source local] [--keep]")
sys.exit(2)
