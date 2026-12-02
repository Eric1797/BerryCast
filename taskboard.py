#!/usr/bin/env python3
"""Decks launcher. The code lives in the decks/ package next to this file.

Run:      python3 taskboard.py
Preview:  python3 taskboard.py --preview out.png   (self-checks, then writes out*.png; needs no TV)
"""
from decks.cli import run

if __name__ == "__main__":
    run()
