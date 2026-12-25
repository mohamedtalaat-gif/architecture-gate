"""The one exception of the tool: a run is refused, with a code from the closed list and the values found. MIT licence."""
from . import rules


class Refusal(Exception):
    """Raised when a whole run cannot be carried out. `code` is a key of rules.CODES, `detail` holds the values found."""

    def __init__(self, code, **detail):
        if code not in rules.CODES:
            # the list is closed: a code that is not in it is a mistake of mine in the source, and it is not reported as a refusal
            raise ValueError('not a code of the closed list: %r' % (code,))
        super().__init__(code)
        self.code = code
        self.detail = detail
