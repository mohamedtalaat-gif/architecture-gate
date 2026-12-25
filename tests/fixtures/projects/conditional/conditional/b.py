try:
    from conditional import a
except ImportError:
    a = None


def fb():
    return a
