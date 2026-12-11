# -*- coding: utf-8 -*-
"""Recupera datos guardados por la versión 1.10.15, que usaba la carpeta plugin.video.navegante.

Copia a addon_data/plugin.video.multimedia solo lo que aún no existe allí y deja una marca para no repetirlo.
"""
import os
import shutil

import xbmcvfs

SRC_ID = "plugin.video.navegante"
DST_ID = "plugin.video.multimedia"
MARK = ".recuperado"


def run():
    try:
        base = xbmcvfs.translatePath("special://profile/addon_data/")
        src, dst = os.path.join(base, SRC_ID), os.path.join(base, DST_ID)
        if not os.path.isdir(src) or os.path.exists(os.path.join(dst, MARK)):
            return
        for root, _dirs, files in os.walk(src):
            target = os.path.join(dst, os.path.relpath(root, src))
            os.makedirs(target, exist_ok=True)
            for name in files:
                if name == ".migrado":
                    continue
                path = os.path.join(target, name)
                if not os.path.exists(path):
                    shutil.copy2(os.path.join(root, name), path)
        with open(os.path.join(dst, MARK), "w") as fh:
            fh.write("1")
    except Exception:  # nunca debe impedir que el addon arranque
        pass
