"""Python lexical tokens, retaining positions for reproducible completion prompts."""
import io
import re
import tokenize
from dataclasses import dataclass


@dataclass(frozen=True)
class Token:
    value: str
    identifier: bool
    offset: int


def lex(source):
    offsets = [0]
    for line in source.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    result = []
    stream = tokenize.generate_tokens(io.StringIO(source).readline)
    try:
        for item in stream:
            if item.type not in (tokenize.NAME, tokenize.OP, tokenize.NUMBER, tokenize.STRING):
                continue
            value = {tokenize.STRING: '<STR>', tokenize.NUMBER: '<NUM>'}.get(item.type, item.string)
            offset = offsets[min(item.start[0] - 1, len(offsets) - 1)] + item.start[1]
            result.append(Token(value, item.type == tokenize.NAME, offset))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # tokenize has already yielded the recoverable prefix of incomplete code.
        pass
    return result


def split_fragment(source):
    match = re.search(r'[^\W\d]\w*$', source, re.UNICODE)
    if match:
        return source[:match.start()], match.group()
    return source, ''


def character_context(tokens):
    return ' '.join(tokens) + (' ' if tokens else '')
