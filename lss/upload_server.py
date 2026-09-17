#!/usr/bin/env python3
"""Compatibility launcher. Real service: /usr/local/nginx/html/apps/gateway.py"""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parents[1] / 'apps' / 'gateway.py'), run_name='__main__')
