# Makes `lunar_lab` importable for the tests in tests/ (pytest puts this file's folder on sys.path).
import matplotlib

matplotlib.use("Agg")  # no plot windows during tests
