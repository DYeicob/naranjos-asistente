# SPDX-License-Identifier: GPL-3.0-or-later
import asistente


def test_package_has_version():
    assert isinstance(asistente.__version__, str)
