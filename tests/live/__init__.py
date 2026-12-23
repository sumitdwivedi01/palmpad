"""Checks PalmPad against the real system: python -m tests.live

A window covers the screen and writes down what arrives while checks.py moves fingers
and types. Each system has its own window (window_*.py), because only native ones see
every detail; the checks are the same everywhere.

It moves the real pointer, so leave the laptop alone while it runs (about 30 seconds).
"""
