"""Frozen entry point. AppKit dialogs and the recording panel have dedicated processes."""

import sys


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--toolbar-helper":
        from clickdoc.toolbar import run_helper

        run_helper(int(args[1]))
    elif len(args) == 2 and args[0] == "--picker-helper":
        from clickdoc.reviewer.picker import run_helper

        run_helper(args[1])
    elif args == ["--smoke-test"]:
        from smoke import smoke

        smoke()
    else:
        from clickdoc.mac_app import main as start

        start()


if __name__ == "__main__":
    main()
