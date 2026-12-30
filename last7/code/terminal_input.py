"""Optional readline editing with private, in-process command history."""
import sys
from contextlib import contextmanager


@contextmanager
def editor(enabled, commands):
    if not enabled:
        yield None
        return
    try:
        import readline
    except ImportError:
        yield None
        return
    old_completer = readline.get_completer()
    old_delimiters = readline.get_completer_delims()
    # LAST7 is a dedicated CLI: its history starts empty and has no backing file.
    readline.set_auto_history(False)
    readline.set_completer_delims("\t\n")
    binding = "bind ^I rl_complete" if "libedit" in (readline.__doc__ or "") else "tab: complete"
    readline.parse_and_bind(binding)

    choices = ("/connect codex", "/connect claude", "/switch codex", "/switch claude",
               "/context on", "/context off", "/memory on", "/memory off", "/observe on", "/observe off", "/resume native", "/resume workspace",
               "/handoff share", "/handoff cancel", "/checkpoint list", "/model default")

    def complete(text, index):
        options = choices if " " in text else commands
        matches = [command for command in options if text.startswith("/") and command.startswith(text)]
        return matches[index] if index < len(matches) else None

    readline.set_completer(complete)

    def read(prompt, *, command_history=False):
        try:
            line = input(prompt)
        except EOFError:
            return None
        # History is limited to LAST7 commands. Free-form prompts and multiline
        # bodies may contain source or secrets and are excluded.
        parts = line.split(maxsplit=1)
        if command_history and parts and parts[0] in commands:
            readline.add_history(line if line in choices else parts[0])
            if readline.get_current_history_length() > 100:
                readline.remove_history_item(0)
        return line

    try:
        yield read
    finally:
        readline.clear_history()
        readline.set_completer(old_completer)
        readline.set_completer_delims(old_delimiters)
        readline.set_auto_history(True)


def can_edit(stdin, stdout):
    return stdin is sys.stdin and stdout is sys.stdout
