import os
from pathlib import Path
import subprocess
import tempfile
from stages import FLAGS

here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/'calibrate'
    subprocess.run(['c++','-std=c++17','-O3','-I',os.environ.get('SQLITE_INCLUDE','/usr/include'),
                    *FLAGS,here/'wrap.cpp',here/'calibrate.cpp','-pthread','-l:libsqlite3.so.0','-o',exe],check=True)
    subprocess.run([exe,Path(tmp)/'test.db'],check=True)
