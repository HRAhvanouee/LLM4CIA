"""Resolve explicit change numbers before sending a request to an LLM."""

from __future__ import annotations

from collections.abc import Sequence
import re


class ChangeSelectionError(ValueError):
    """A request contains an invalid or ambiguous selection of change records."""


class ChangeSelector:
    """Parse one-based selections without confusing engineering values with IDs.

    Only numbers adjacent to change/record nouns are interpreted. The explicit
    ``change_indices`` API field remains available for arbitrary languages and
    complex wording. Actual numbers are resolved against AAS metadata by the
    repository, never against RDF iteration order.
    """

    _digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يك", "01234567890123456789یک")
    _words = {
        "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
        "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
        "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14,
        "fifteenth": 15, "sixteenth": 16, "seventeenth": 17,
        "eighteenth": 18, "nineteenth": 19, "twentieth": 20,
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "اول": 1, "اولین": 1, "یک": 1, "دوم": 2, "دومین": 2, "دو": 2,
        "سوم": 3, "سومین": 3, "سه": 3, "چهارم": 4, "چهارمین": 4,
        "چهار": 4, "پنجم": 5, "پنجمین": 5, "پنج": 5, "ششم": 6,
        "شش": 6, "هفتم": 7, "هفت": 7, "هشتم": 8, "هشت": 8,
        "نهم": 9, "نه": 9, "دهم": 10, "ده": 10,
    }
    _noun = r"(?<!\w)(?:change\s+records?|changes?|records?|modifications?|اصلاح(?:ات|های|ها)?|تغییر(?:ات|های|ها)?|رکورد(?:های|ها)?)(?![A-Za-z\u0600-\u06ff])"
    _filler = {"the", "number", "numbers", "no", "شماره", "های", "ها"}
    _joiners = {",", "،", "and", "&", "و"}
    _ranges = {"-", "–", "to", "through", "تا"}
    _fraction = r"(?:\d+)?[.٫]\d+(?:[.٫]\d+)*"

    @classmethod
    def normalize(cls, text: str) -> str:
        return re.sub(r"\s+", " ", text.translate(cls._digits).replace("\u200c", " ").lower()).strip()

    @classmethod
    def _number(cls, token: str) -> int | None:
        if token in cls._words:
            return cls._words[token]
        match = re.fullmatch(r"(\d+)(?:st|nd|rd|th)?", token)
        return int(match.group(1)) if match else None

    @classmethod
    def _tokens(cls, text: str) -> list[str]:
        # Keep decimal-looking selections intact rather than dropping their
        # punctuation and silently selecting the integer prefix (1.5 -> 1).
        return re.findall(rf"{cls._fraction}|\d+(?:st|nd|rd|th)?|[^\W\d_]+|[,،&\-–]", text, re.UNICODE)

    @classmethod
    def _read_list(cls, tokens: list[str]) -> list[int]:
        while tokens and tokens[0] in cls._filler:
            tokens = tokens[1:]
        values: list[int] = []
        position = 0
        expect_number = True
        while position < len(tokens):
            token = tokens[position]
            if re.fullmatch(cls._fraction, token):
                raise ChangeSelectionError("Change numbers must be positive, one-based integers; fractional selections are invalid.")
            number = cls._number(token)
            if expect_number:
                if number is None:
                    break
                if number < 1:
                    raise ChangeSelectionError("Change numbers must be positive and one-based.")
                values.append(number)
                expect_number = False
            elif token in cls._ranges:
                if position + 1 >= len(tokens) or cls._number(tokens[position + 1]) is None:
                    raise ChangeSelectionError("Specify both ends of the change-number range.")
                end = cls._number(tokens[position + 1])
                if end < values[-1] or end - values[-1] > 1000:
                    raise ChangeSelectionError("Use an ascending change-number range of at most 1001 records.")
                values.extend(range(values[-1] + 1, end + 1))
                position += 1
            elif token in cls._joiners:
                if position + 1 < len(tokens) and re.fullmatch(cls._fraction, tokens[position + 1]):
                    raise ChangeSelectionError("Change numbers must be positive, one-based integers; fractional selections are invalid.")
                if position + 1 < len(tokens) and cls._number(tokens[position + 1]) is None:
                    # Another clause or a repeated change noun starts here.
                    # Its numbers are handled by that noun's own match.
                    break
                expect_number = True
            else:
                break
            position += 1
        if expect_number and values:
            # A trailing conjunction may introduce prose ("changes 1 and the
            # effects on pressure"); refusing that ambiguity is safer than
            # silently interpreting only a prefix of the selection.
            raise ChangeSelectionError("Specify the selected change numbers explicitly, for example 1, 3.")
        return values

    @classmethod
    def parse(cls, request: str, explicit: Sequence[int] | None = None) -> tuple[int, ...] | None:
        if explicit is not None:
            if isinstance(explicit, (str, bytes)) or not isinstance(explicit, Sequence) or not explicit:
                raise ChangeSelectionError("change_indices must be a nonempty list of positive integers.")
            if any(type(value) is not int or value < 1 for value in explicit):
                raise ChangeSelectionError("change_indices must contain positive integers only.")
            if len(set(explicit)) != len(explicit):
                raise ChangeSelectionError("Each change number must occur only once.")
            return tuple(explicit)

        text = cls.normalize(request)
        if re.search(cls._noun, text) and re.search(r"\b(?:except|excluding|exclude|not|other than)\b|(?:بجز|به جز|غیر از|بغیر از)", text):
            raise ChangeSelectionError("For exclusions, provide the exact included numbers in change_indices.")
        selected: list[int] = []
        for noun in re.finditer(cls._noun, text, re.IGNORECASE):
            after = text[noun.end():]
            # Reject a minus sign immediately before a selected ordinal.
            if re.match(r"\s*(?:number\s*)?-\s*\d", after):
                raise ChangeSelectionError("Change numbers must be positive and one-based.")
            values = cls._read_list(cls._tokens(after))
            if not values:
                # English also puts ordinals before the noun: "the first and
                # third changes". Only consume the contiguous ordinal phrase.
                before = cls._tokens(text[:noun.start()])
                if before and re.fullmatch(cls._fraction, before[-1]):
                    raise ChangeSelectionError("Change numbers must be positive, one-based integers; fractional selections are invalid.")
                suffix: list[str] = []
                for token in reversed(before):
                    if cls._number(token) is not None or token in cls._joiners | cls._ranges | {"the"}:
                        suffix.insert(0, token)
                    else:
                        break
                if suffix:
                    values = cls._read_list(suffix)
            selected.extend(values)
        return tuple(dict.fromkeys(selected)) if selected else None
