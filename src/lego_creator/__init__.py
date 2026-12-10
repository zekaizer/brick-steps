import os

# One BLAS thread, set before any module loads numpy and with it OpenBLAS - the matrices are small, and BLAS
# threads waiting for cores that other processes hold made one null space take 37 s instead of 3 (ADR 0008).
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
