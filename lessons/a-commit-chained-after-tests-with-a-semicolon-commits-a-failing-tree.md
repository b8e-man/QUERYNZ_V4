A commit is made only inside the test run's success branch (`rc=$?; [ $rc = 0 ] && git commit`), never after a `;`: a full run that failed was committed on 2 December because the commit followed the tests with a semicolon.
area: integrator, commits, merge gate, tests
paid-for-by: 2026-12-02, integrator-365efcb

The November companies work was tested with `pytest ... | tail; git add -A && git commit ...`. The tests failed (a real-lane
test pinned to October's file) and the commit went in regardless; it was caught before the push and amended. The pipe
also hides pytest's exit status behind `tail`'s. The shape used since: the run's output to a file, `rc=$?` straight after
it, and the commit, push and release inside `if [ $rc = 0 ]`.
