"""The hash of the rules and the bytes that are hashed. A report and a baseline hold no date, no machine and no absolute path. MIT licence."""
import hashlib
import json

from . import rules


def canonical(obj):
    """The object as bytes that are the same for the same content: sorted keys, no spaces, ASCII."""
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def rules_description():
    """Everything that decides what a report or a baseline holds apart from the input and the parameters."""
    return {
        'quantity': rules.QUANTITY, 'code_facts': rules.CODE_FACTS, 'baseline_format': rules.BASELINE_FORMAT,
        'report_format': rules.REPORT_FORMAT, 'defaults': rules.DEFAULTS, 'module_scope_kinds': list(rules.MODULE_SCOPE_KINDS),
        'deferred_kinds': list(rules.DEFERRED_KINDS), 'limits': rules.LIMITS, 'verdicts': list(rules.VERDICTS),
        'checks': list(rules.CHECKS), 'changes': list(rules.CHANGES), 'unresolved_imports': list(rules.UNRESOLVED_IMPORTS),
        'not_checked': rules.NOT_CHECKED, 'codes': rules.CODES,
    }


def rules_sha256():
    return hashlib.sha256(canonical(rules_description())).hexdigest()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def count(n, word, many=None):
    """The number and the word in the form that goes with it: '1 file', '2 files', '2 cycles' (the plural is given when it is not word + s)."""
    return '%d %s' % (n, word if n == 1 else many or word + 's')


def key(text):
    """The order of everything that is listed: the UTF-8 bytes of the text, the same on every machine. A name that is not text is escaped to bytes."""
    return text.encode('utf-8', 'surrogateescape')
