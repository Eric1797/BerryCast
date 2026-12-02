"""Decks: a task board, weather, network and aircraft screens and a photo slideshow for an old TV, drawn straight
to the Linux framebuffer by a Raspberry Pi 2B, with a phone/desktop web UI and HDMI-CEC TV control.

Layers, lowest first (a module only imports from the ones above it in this list):
    config, gfx                          settings and drawing basics
    tasks, photos, weather, ...          data: what to show
    board, screens, cast, frames         drawing: how it looks
    cec, standby, tvschedule             TV and power
    web, app                             the web server and the display loop
"""
