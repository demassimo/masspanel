#!/usr/bin/env python3
"""Web worker entry; no passwords in command arguments or saved configuration."""
import os
from pathlib import Path
from config import FIELDS
from engine import install_server

if __name__ == '__main__':
    install_server({key:os.environ.get('MASSPANEL_'+key.upper(),'') for key in FIELDS},
                   Path(os.environ['MASSPANEL_INSTALL_STAGE']))
