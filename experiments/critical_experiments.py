"""Legacy command shim for reproducible paper experiments.

The former rollout and OOD routines had inconsistent model interfaces and
reported unsupported claims. Use the validated runner explicitly:
``python -m experiments.critical_experiments --experiment synthetic`` or ``real``.
"""

from experiments.paper_experiments import main

if __name__ == "__main__":
    main()
