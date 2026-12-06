"""The app's modules (modules-v1, 6 Dec 2026): reading, intake, payments, photos, rooms.

Each subpackage describes one module in its __init__ (MODULE: its label and its switches) and, from modules-v2 on,
holds that module's own code. registry.py decides every switch's value (Admin > Modules, then backend/.env, then the
default) and writes it where the code reads it.
"""
