# -*- coding: utf-8 -*-
"""Actualizaciones externas desactivadas: Multimedia funciona de forma autónoma."""
import hashlib

def check_repo(force=False):
    return False

def check_addon_updates(verbose=False, force=False):
    return False

def check_addon_version():
    # No consultar repositorios externos del proyecto de origen.
    return True

def get_last_chrome_list():
    return False

def put_proxies_list():
    return False

def check_zip_hash(localfilename):
    md5 = hashlib.md5()
    with open(localfilename, "rb") as fh:
        for chunk in iter(lambda: fh.read(4096), b""):
            md5.update(chunk)
    return md5.hexdigest()

def erase_cookies():
    return False
