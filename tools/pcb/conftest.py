"""pytest collection guard for tools/pcb/ (WQ-058 Tools Test Triage).

tools/pcb/ holds the KiCad routing toolchain: command-line scripts run with an
explicit model and plan (see TOOLCHAIN.md), not pytest modules.  One of them,
corridor_route/smd_ban_test.py (114ad04 / ce47d93), matches pytest's default
``*_test.py`` pattern, so ``pytest tools/`` imported it: it needs ``shapely``
(absent from both tools interpreters) and calls ``argparse.parse_args()`` at
import time, so the collection failed on either interpreter and aborted the
run without ``--continue-on-collection-errors``.

Nothing under tools/pcb/ is a pytest test, so the whole tree is excluded from
collection.  The scripts still run directly, as TOOLCHAIN.md describes.
"""

collect_ignore_glob = ["*"]
