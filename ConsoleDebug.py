# Christopher Mee
# 2026-09-28
# Windows console debug helper class.
# Prints debug info to the console and allows clearing it when done. Also
# scrolls the console window back up, when user typed command is out of view.
# Known issues: Not designed for debugging in the middle of script output. Only
# at the beginning.
import ctypes
import msvcrt
from ctypes import wintypes


class COORD(ctypes.Structure):
    _fields_ = [
        ("X", wintypes.SHORT),
        ("Y", wintypes.SHORT),
    ]


class SMALL_RECT(ctypes.Structure):
    _fields_ = [
        ("Left", wintypes.SHORT),
        ("Top", wintypes.SHORT),
        ("Right", wintypes.SHORT),
        ("Bottom", wintypes.SHORT),
    ]


class CONSOLE_SCREEN_BUFFER_INFO(ctypes.Structure):
    _fields_ = [
        ("dwSize", COORD),
        ("dwCursorPosition", COORD),
        ("wAttributes", wintypes.WORD),
        ("srWindow", SMALL_RECT),
        ("dwMaximumWindowSize", COORD),
    ]


class ConsoleDebug:
    STD_OUTPUT_HANDLE = -11

    def __init__(self):
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        # Declare the Win32 signatures. Without argtypes, ctypes passes the
        # Python str " " to FillConsoleOutputCharacterW as a char* pointer,
        # so the console gets filled with the low 16 bits of that pointer
        # (a garbage character) instead of a space.
        self.kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
        self.kernel32.GetStdHandle.restype = wintypes.HANDLE

        self.kernel32.GetConsoleScreenBufferInfo.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(CONSOLE_SCREEN_BUFFER_INFO),
        ]
        self.kernel32.GetConsoleScreenBufferInfo.restype = wintypes.BOOL

        self.kernel32.FillConsoleOutputCharacterW.argtypes = [
            wintypes.HANDLE,
            wintypes.WCHAR,
            wintypes.DWORD,
            COORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.kernel32.FillConsoleOutputCharacterW.restype = wintypes.BOOL

        self.kernel32.FillConsoleOutputAttribute.argtypes = [
            wintypes.HANDLE,
            wintypes.WORD,
            wintypes.DWORD,
            COORD,
            ctypes.POINTER(wintypes.DWORD),
        ]
        self.kernel32.FillConsoleOutputAttribute.restype = wintypes.BOOL

        self.kernel32.SetConsoleCursorPosition.argtypes = [
            wintypes.HANDLE,
            COORD,
        ]
        self.kernel32.SetConsoleCursorPosition.restype = wintypes.BOOL

        self.kernel32.SetConsoleWindowInfo.argtypes = [
            wintypes.HANDLE,
            wintypes.BOOL,
            ctypes.POINTER(SMALL_RECT),
        ]
        self.kernel32.SetConsoleWindowInfo.restype = wintypes.BOOL

        self.handle = self.kernel32.GetStdHandle(self.STD_OUTPUT_HANDLE)
        # Viewport top when the helper was created. Restoring this (rather
        # than forcing the command line to the top) keeps the window exactly
        # where the user had it.
        self._initial_top = self._get_info().srWindow.Top
        self._start = None
        self._end = None
        self._recorded = []

        # buffered row where the prompt currently being answered began, and that prompt's
        # text. A prompt and its answer can wrap over several lines, so
        # reAskSameLine needs the start row, not just the row above the cursor.
        self._prompt_start_y = None
        self._last_prompt = None

    def _get_info(self):
        info = CONSOLE_SCREEN_BUFFER_INFO()

        if not self.kernel32.GetConsoleScreenBufferInfo(
            self.handle, ctypes.byref(info)
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        return info

    def print(self, *args, **kwargs):
        if self._start is None:
            self._start = self._get_info().dwCursorPosition

        print(*args, **kwargs)

        self._end = self._get_info().dwCursorPosition

    def ask(self, prompt=""):
        if self._start is None:
            self._start = self._get_info().dwCursorPosition

        self._prompt_start_y = self._get_info().dwCursorPosition.Y
        self._last_prompt = prompt
        answer = input(prompt)
        self._recordAnswer(prompt, answer)

        # input() echoes the typed text and leaves the cursor on the line
        # below after Enter. Track it so clear() wipes the prompt line and
        # that extra line instead of leaving a hanging row behind.
        self._end = self._get_info().dwCursorPosition

        return answer.strip().lower() == "y"

    def restoreViewport(self):
        # put the viewport back exactly where it was when the helper was
        # created, so the command line stays where the user left it instead
        # of jumping to the top
        info = self._get_info()

        if info.srWindow.Top == self._initial_top:
            return

        wnd = info.srWindow
        new_wnd = SMALL_RECT(
            wnd.Left,
            self._initial_top,
            wnd.Right,
            self._initial_top + (wnd.Bottom - wnd.Top),
        )
        self.kernel32.SetConsoleWindowInfo(
            self.handle,
            True,
            ctypes.byref(new_wnd),
        )

    def _readAnswer(self, prompt=""):
        # Shared reader behind autoScrollThenAsk/autoScrollThenChoose: if
        # the last printed output scrolled out of view, print the prompt
        # normally, then restore the original viewport so every row can be
        # screened top-to-bottom. input() writes nothing more, so the viewport
        # stays put until the first echo'd keystroke pulls it back down --
        # exactly when the user starts answering. Falls back to ask()-style
        # prompting when nothing scrolled.
        prompt_start_y = self._get_info().dwCursorPosition.Y
        if (
            self._start is not None
            and self._end is not None
            and self._start.Y < self._get_info().srWindow.Top
        ):
            self.print(prompt, end="")
            self.restoreViewport()

            result = input()
        else:
            if self._start is None:
                self._start = self._get_info().dwCursorPosition

            result = input(prompt)

        # input() echoes the typed text and leaves the cursor on the line
        # below after Enter. Track it so clear() wipes the prompt line and
        # that extra line instead of leaving a hanging row behind.
        self._end = self._get_info().dwCursorPosition
        self._prompt_start_y = prompt_start_y
        self._last_prompt = prompt
        self._recordAnswer(prompt, result)

        return result.strip().lower()

    def autoScrollThenAsk(self, prompt=""):
        return self._readAnswer(prompt) == "y"

    def autoScrollThenChoose(self, prompt=""):
        # Like autoScrollThenAsk, but returns the raw choice string so
        # callers can offer more than Y/N.
        return self._readAnswer(prompt)

    def waitForAnyKey(self, prompt="Press any key to continue . . ."):
        """Wait for any keypress (like the Windows pause command), extending
        the tracked region so a following clear() wipes everything up to
        and including this line."""
        print(prompt, end="", flush=True)
        msvcrt.getwch()
        print()
        self._end = self._get_info().dwCursorPosition

    def _wipeLines(self, start_y, end_y):
        """Wipe lines start_y to end_y-1 with spaces."""
        info = self._get_info()
        written = wintypes.DWORD()
        for line_y in range(start_y, end_y):
            line_start = COORD(0, line_y)
            self.kernel32.SetConsoleCursorPosition(self.handle, line_start)
            self.kernel32.FillConsoleOutputCharacterW(
                self.handle,
                " ",
                info.dwSize.X,
                line_start,
                ctypes.byref(written),
            )
            self.kernel32.FillConsoleOutputAttribute(
                self.handle,
                info.wAttributes,
                info.dwSize.X,
                line_start,
                ctypes.byref(written),
            )

    def reAskSameLine(self, prompt):
        """Re-display `prompt` on its original line after bad input and read
        again. Expects the cursor to be on the line just below the prompt
        (where a bare input() left it) and the prompt to have started at
        column 0 of its line. When the prompt and its answer wrapped over
        several lines, wipes every line they occupied, back to the row the
        prompt started on, instead of only the last wrapped line."""
        info = self._get_info()
        cursor_y = info.dwCursorPosition.Y

        # use the tracked prompt start only when this is the same prompt
        # that was just read; a prompt printed by a bare input() elsewhere
        # was never tracked, so fall back to the single line above the
        # cursor, as before
        if (
            self._last_prompt == prompt
            and self._prompt_start_y is not None
            and self._prompt_start_y < cursor_y
        ):
            prompt_start_y = self._prompt_start_y
        else:
            prompt_start_y = cursor_y - 1

        # back to the prompt's first line and wipe every line it occupied
        self._wipeLines(prompt_start_y, cursor_y)

        # reprint the prompt at its original start and read fresh
        self.kernel32.SetConsoleCursorPosition(self.handle, COORD(0, prompt_start_y))
        print(prompt.lstrip("\r\n"), end="", flush=True)
        self._prompt_start_y = prompt_start_y
        self._last_prompt = prompt
        # re-ask is the guard against a bad replay: drop the old prompt+answer
        # record now, before reading, so a bad answer can never survive into
        # replay, even if the new record below fails to replace it
        if self._recorded and self._recorded[-1].startswith(prompt):
            self._recorded.pop()
        result = input()
        self._end = self._get_info().dwCursorPosition
        self._recordAnswer(prompt, result)

        return result.strip().lower()

    def erasePrompt(self):
        """Erase the last prompt that was read, and nothing else. Wipes
        every line the prompt and its answer occupied, back to the row the
        prompt started on, then leaves the cursor at that row, so the next
        output starts where the prompt was. The table above the prompt is left
        untouched, and the viewport is not moved. Used after the user has
        answered a prompt, so a later clear() does not have to wipe that prompt
        line as well."""
        if self._prompt_start_y is None:
            return

        info = self._get_info()
        cursor_y = info.dwCursorPosition.Y
        prompt_start_y = self._prompt_start_y
        if prompt_start_y >= cursor_y:
            return

        self._wipeLines(prompt_start_y, cursor_y)

        self.kernel32.SetConsoleCursorPosition(self.handle, COORD(0, prompt_start_y))
        self._end = self._get_info().dwCursorPosition
        self._prompt_start_y = None
        self._last_prompt = None

    def _recordAnswer(self, prompt, result):
        # Record prompt + raw answer + newline, exactly as displayed: prompt as
        # passed (leading \n and trailing space included), answer as typed (not
        # stripped/lowered), then the newline from Enter. A re-ask of the same
        # prompt replaces the previous record for that prompt, so replay shows
        # only the final answer, not the invalid one.
        text = f"{prompt}{result}\n"
        if self._recorded and self._recorded[-1].startswith(prompt):
            self._recorded[-1] = text
        else:
            self._recorded.append(text)

    def record(self, text):
        """Manually record `text` to be replayed later. Nothing is
        recorded automatically: only what the caller records here
        is held, so the caller always knows what the record holds."""
        self._recorded.append(text)

    def replay(self):
        """Print everything recorded, in the order it was recorded."""
        for text in self._recorded:
            self.print(text, end="")

    def clearRecord(self):
        """Deep clear of the record only. Call when the screen is
        finished, so the next screen starts with an empty record."""
        self._recorded = []

    def clear(self):
        if self._start is None or self._end is None:
            return

        info = self._get_info()
        width = info.dwSize.X
        written = wintypes.DWORD()

        # the cursor may be past _end: plain print() output after the last
        # tracked print/input moves it without updating _end, so wipe up
        # to wherever the cursor actually is now
        end_y = max(self._end.Y, info.dwCursorPosition.Y)

        for y in range(self._start.Y, end_y + 1):
            position = COORD(0, y)

            self.kernel32.FillConsoleOutputCharacterW(
                self.handle,
                " ",
                width,
                position,
                ctypes.byref(written),
            )

            self.kernel32.FillConsoleOutputAttribute(
                self.handle,
                info.wAttributes,
                width,
                position,
                ctypes.byref(written),
            )

        self.kernel32.SetConsoleCursorPosition(
            self.handle,
            self._start,
        )

        # Put the viewport back where it was before the debug output scrolled
        # it away, so the command line stays where the user left it.
        self.restoreViewport()

        self._start = None
        self._end = None
