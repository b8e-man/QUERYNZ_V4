`pytest ... | tail -3 && git commit` commits on a failing test: the pipe's exit status is tail's, so gate a commit or release on pytest's own exit code.
area: integrator workflow, bin, release
paid-for-by: 2026-12-06, integrator: a possessive-search test failed and the change was committed and released anyway (the code was right, the test's expectation wrong; fixed and re-released within minutes)

Run the tests to /dev/null (or a file) and test `$?`, or `set -o pipefail`, before chaining a commit, push or release.
