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

    def formatRowsSelection(self, rowsSelection):
        """
        compress consecutive runs of 3 or more into ranges:
        [1, 3, 4, 5] -> "1, 3-5"

        a run of 2 stays as two numbers:
        [1, 2, 4] -> "1, 2, 4"
        """
        MINIMUM_RANGE_SIZE = 3

        if not rowsSelection:
            return ""

        sortedRowsSelection = sorted(set(rowsSelection))

        rangeStart = rangeEnd = sortedRowsSelection[0]
        rowRanges = []
        for rowSelection in sortedRowsSelection[1:]:
            # check for consecutive selection
            if rowSelection == rangeEnd + 1:
                rangeEnd = rowSelection
            else:  # append, no more consecutive selections found
                rowRanges.append((rangeStart, rangeEnd))
                rangeStart = rangeEnd = rowSelection
        # append, no more selections to check
        rowRanges.append((rangeStart, rangeEnd))

        rowsSelectionParts = []
        for rangeStart, rangeEnd in rowRanges:
            if rangeEnd - rangeStart + 1 >= MINIMUM_RANGE_SIZE:  # range selection
                rowsSelectionParts.append(f"{rangeStart}-{rangeEnd}")
            elif rangeStart == rangeEnd:  # single selection
                rowsSelectionParts.append(str(rangeStart))
            else:  # range selection, but less than minimum range
                rowsSelectionParts.append(str(rangeStart))
                rowsSelectionParts.append(str(rangeEnd))

        return ", ".join(rowsSelectionParts)

    def promptRowsSelection(
        self, parsedMovies, debugOut, allowAllValue=False, allowedRows=None
    ):
        # return (rowIndexes list [], firstRowIndex), or None on cancel. accepts
        # space or comma separated row numbers and ranges, duplicates are
        # dropped. A selects all rows. Range ex. [3-5] (*inclusive).
        # allowAllValue False returns the list of all row numbers, True returns
        # ALL_ROWS constant instead. When True the caller function handles what
        # all does.
        # allowedRows restricts the selection to a specific set of rows only: a
        # single selection outside the set rejects the whole multi-selection and
        # then re-asks, a range keeps only the allowed rows inside itself, and
        # 'A' or allValue only returns the allowed set of rows.
        COMMA = ","
        SPACE = " "
        DASH = "-"
        RANGE_PARTS_SIZE = 2

        firstRowIndex = self.FIRST_ROW_INDEX
        lastRow = firstRowIndex + len(parsedMovies) - 1

        # return when the allowed rows selection set is empty []
        if allowedRows is not None and not allowedRows:
            return None

        if allowedRows is None:
            rowPrompt = self.formatPrompt(
                "Row numbers ({firstRow}-{lastRow}, ex. 1 3-5, A for all, blank to cancel): ",
                firstRow=firstRowIndex,
                lastRow=lastRow,
            )
        else:
            rowPrompt = self.formatPrompt(
                "Row numbers ({allowedRows}, A for all, blank to cancel): ",
                allowedRows=self.formatRowsSelection(allowedRows),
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
                # generate list of all row numbers or only a list of all the allowed row numbers.
                if allowedRows is None:
                    return (list(range(firstRowIndex, lastRow + 1)), firstRowIndex)
                return (list(allowedRows), firstRowIndex)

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

                    # validate range values. When the selection is restricted, a
                    # range keeps only the allowed rows from the whole range.
                    rangeAllowedRowNumbers = [
                        rowNumber
                        for rowNumber in range(rangeStart, rangeEnd + 1)
                        if allowedRows is None or rowNumber in allowedRows
                    ]

                    # invalid range with no allowed rows inside it is rejected and re-asked
                    if not rangeAllowedRowNumbers:
                        break

                    # prevent duplicates
                    for rowNumber in rangeAllowedRowNumbers:
                        if rowNumber not in rowNumbers:
                            rowNumbers.append(rowNumber)
                # row selection
                elif rowSelection.isdecimal():
                    # convert to int from str
                    rowNumber = int(rowSelection)

                    # validate row number is inside valid range
                    if not firstRowIndex <= rowNumber <= lastRow:
                        break
                    # validate row number is inside valid restricted range
                    if allowedRows is not None and rowNumber not in allowedRows:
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
