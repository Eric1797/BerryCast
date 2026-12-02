"""Command line entry: run the display, or `--preview out.png` to render every screen to PNG files without a TV."""
import sys


def run():
    if "--preview" in sys.argv:
        from .selftest import preview
        preview(sys.argv[sys.argv.index("--preview") + 1])
        return
    from .app import main
    main()
