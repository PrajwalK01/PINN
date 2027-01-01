"""Legacy command shim for the current paper experiment runner.

Choose an experiment explicitly:
``python -m experiments.final_phases --experiment synthetic`` or ``real``.
"""

from experiments.paper_experiments import main

if __name__ == "__main__":
    main()
