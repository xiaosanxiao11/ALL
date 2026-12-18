# -*- coding: utf-8 -*-
"""v0.2.0：M2 旧链退出活跃 scripts 目录，仅保留在 archive 中供历史追溯。"""
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
ARCHIVE = os.path.join(SCRIPTS, "archive", "m2")
LEGACY = (
    "生成出件数据.py",
    "校验M2.py",
    "出件M2.jsx",
    "出件M2.ps1",
    "probe_indesign_m2.jsx",
)


@pytest.mark.parametrize("name", LEGACY)
def test_m2_chain_not_in_active_scripts(name):
    assert not os.path.exists(os.path.join(SCRIPTS, name)), name


@pytest.mark.parametrize("name", LEGACY)
def test_m2_chain_is_archived(name):
    assert os.path.isfile(os.path.join(ARCHIVE, name)), name
