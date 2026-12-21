"""Điểm vào của file `.exe` (PyInstaller cần một script ngoài package để import tuyệt đối `tutor_desktop`)."""

import sys

from tutor_desktop.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
