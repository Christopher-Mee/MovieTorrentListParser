# Christopher Mee
# 2026-10-19
# Reusable console prompts

import string  # String formatting
from enum import Enum, auto  # Blank input selection


class BlankMeans(Enum):
    Yes = auto()
    No = auto()
    RequireAnswer = auto()


class ConsoleInput:
    BLANK = ""
    ALL_ROWS = "all"
    ALLOW_ALL_INPUT = ("a", ALL_ROWS)

    # set in initializer
    FIRST_ROW_INDEX = 0

    def __init__(self, UPPERCASE_CSV_HEADERS=False, MATCH_TEXT_FILE_INDEX=False):
        self.UPPERCASE_CSV_HEADERS = UPPERCASE_CSV_HEADERS
        self.MATCH_TEXT_FILE_INDEX = MATCH_TEXT_FILE_INDEX
        self.FIRST_ROW_INDEX = 1 if self.MATCH_TEXT_FILE_INDEX else 0

    def formatPrompt(self, template, **values):
        # format a user prompt, uppercasing the template's static text but not the
        # interpolated values when UPPERCASE_CSV_HEADERS is set.
        if self.UPPERCASE_CSV_HEADERS:
            parts = []
            for literal, field, spec, conversion in string.Formatter().parse(template):
                parts.append(literal.upper())
                if field is not None:
                    parts.append("{" + field)
                    if conversion:
                        parts.append("!" + conversion)
                    if spec:
                        parts.append(":" + spec)
                    parts.append("}")
            template = "".join(parts)
        return template.format(**values)

    def promptYesNo(self, prompt, debugOut, onBlank=BlankMeans.RequireAnswer):
        # return True for yes, False for no, or default value for blank
        # RequireAnswer rejects blank and asks again.
        if not isinstance(onBlank, BlankMeans):
            raise TypeError("onBlank must be a BlankMeans enum value")

        answer = debugOut.autoScrollThenPrompt(prompt)
        while True:
            if answer in ("y", "n"):
                return answer == "y"

            if self.BLANK == answer:
                match onBlank:
                    case BlankMeans.Yes:
                        return True
                    case BlankMeans.No:
                        return False
                    case BlankMeans.RequireAnswer:
                        pass  # fall through to reAskSameLine

            answer = debugOut.reAskSameLine(prompt).strip().lower()

    def promptNumberInRange(
        self, prompt, debugOut, firstOption, lastOption, extraChoices=()
    ):
        # return the entered number/choice string, or "" when blank
        selectionStr = debugOut.autoScrollThenPrompt(prompt)
        while selectionStr and not (
            selectionStr in extraChoices
            or (
                selectionStr.isdecimal()
                and firstOption <= int(selectionStr) <= lastOption
            )
        ):
            selectionStr = debugOut.reAskSameLine(prompt).strip().lower()
        return selectionStr

    def promptRowSelection(self, parsedMovies, debugOut, allowAll=False):
        # return (rowIndex, firstRow), ("all", firstRowIndex),
        # or None on cancel
        firstRowIndex = self.FIRST_ROW_INDEX
        lastRow = firstRowIndex + len(parsedMovies) - 1
        rowPrompt = self.formatPrompt(
            "Row number ({firstRow}-{lastRow}, {allOption}blank to cancel): ",
            firstRow=firstRowIndex,
            lastRow=lastRow,
            allOption="A for all, " if allowAll else "",
        )

        # row index input
        debugOut.print(record=True)  # single newline, not printed on re-ask
        rowSelection = self.promptNumberInRange(
            rowPrompt,
            debugOut,
            firstRowIndex,
            lastRow,
            extraChoices=self.ALLOW_ALL_INPUT if allowAll else (),
        )

        if not rowSelection:
            return None

        rowIndex = (
            self.ALL_ROWS if rowSelection in self.ALLOW_ALL_INPUT else int(rowSelection)
        )
        return (rowIndex, firstRowIndex)

    def promptRowsSelection(self, parsedMovies, debugOut, allowAllValue=False):
        # return (rowIndexes list [], firstRowIndex), or None on cancel. accepts
        # space or comma separated row numbers and ranges, duplicates are
        # dropped. A selects all rows. Range ex. [3-5] (*inclusive).
        # allowAllValue False returns the list of all row numbers, True returns
        # ALL_ROWS constant instead. When True the caller function handles what
        # all does.
        COMMA = ","
        SPACE = " "
        DASH = "-"
        RANGE_PARTS_SIZE = 2

        firstRowIndex = self.FIRST_ROW_INDEX
        lastRow = firstRowIndex + len(parsedMovies) - 1
        rowPrompt = self.formatPrompt(
            'Row numbers ({firstRow}-{lastRow}, ex. 1 3-5, A for all, blank to cancel): ',
            firstRow=firstRowIndex,
            lastRow=lastRow,
        )

        # row indexes input
        debugOut.print(record=True)  # single newline, not printed on re-ask
        selectionStr = debugOut.autoScrollThenPrompt(rowPrompt)
        while True:
            # cancelled or selected None
            if not selectionStr:
                return None

            # selected all
            if selectionStr in self.ALLOW_ALL_INPUT:
                if allowAllValue:
                    return (self.ALL_ROWS, firstRowIndex)
                # generate list of all row numbers
                return (list(range(firstRowIndex, lastRow + 1)), firstRowIndex)

            # split selection for parsing
            rowsSelection = selectionStr.replace(COMMA, SPACE).split()

            # parse rows selection
            rowNumbers = []
            for rowSelection in rowsSelection:
                # rows range selection
                if DASH in rowSelection:
                    # split ranges
                    rangeParts = rowSelection.split(DASH)

                    # validate range properties
                    if RANGE_PARTS_SIZE != len(rangeParts) or (
                        not all(rangePart.isdecimal() for rangePart in rangeParts)
                    ):
                        break

                    # validate range endpoints, convert to int from str
                    rangeStart, rangeEnd = (int(rangePart) for rangePart in rangeParts)
                    if not (firstRowIndex <= rangeStart <= rangeEnd <= lastRow):
                        break

                    # validate range values, prevent duplicates
                    for rowNumber in range(rangeStart, rangeEnd + 1):
                        if rowNumber not in rowNumbers:
                            rowNumbers.append(rowNumber)
                # row selection
                elif rowSelection.isdecimal():
                    # convert to int from str
                    rowNumber = int(rowSelection)

                    # validate row
                    if not firstRowIndex <= rowNumber <= lastRow:
                        break

                    # prevent duplicates
                    if rowNumber not in rowNumbers:
                        rowNumbers.append(rowNumber)
                else:
                    break
            else:
                # validate at least one selection and return
                if rowNumbers:
                    return (rowNumbers, firstRowIndex)

            selectionStr = debugOut.reAskSameLine(rowPrompt)
