# The old estate's weekly charities job and the new capture fetch one feed
kind: finding
state: closed
use-case: -
session: charities-capture
opened: 2026-10-20
closed: 2026-11-30

The old `querynz-charities` job (weekly; running at the baseline, 17
October) reads the same OData feed outside any fetch gate. Once
`qv4-charities-capture` runs, the publisher gets two readers from us. Step
4.1 gives charities a capture of its own, so the old job is not needed by the
new estate. If the frozen site does not read the old charities tables, the
old job is outside the carve-out and can be stopped under step 1.4, with
proof. Otherwise it stays until the switch.

Closed 30 November 2026 (integrator; Arthur: "yes", to rechecking and closing): querynz-charities.timer is disabled and inactive on both boxes; no system unit or crontab line of this user names it on node2 (read live).
