"""Set absent thread limits and reject an explicitly incompatible launch before numerical imports."""
import os


THREAD_LIMITS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS",
                 "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "GOTO_NUM_THREADS")


def configure():
    for name in THREAD_LIMITS:
        if os.environ.setdefault(name, "1") != "1":
            raise RuntimeError(f"{name} must be 1 for v11")
