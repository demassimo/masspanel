"""Report repository gaps. Candidate inventory is not installation certification."""
import json
from pathlib import Path
import platform
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'installer'))
from platforms import platform_for,read_os_release

profile=platform_for(read_os_release(),platform.machine())
missing=[]
for package in profile['packages']:
    if profile['family']=='deb':
        result=subprocess.run(['apt-cache','policy',package],capture_output=True,text=True,check=True)
        available='Candidate:' in result.stdout and 'Candidate: (none)' not in result.stdout
    else:
        result=subprocess.run(['dnf','-q','list','--available',package],capture_output=True,text=True)
        installed=subprocess.run(['rpm','-q',package],capture_output=True,text=True)
        available=result.returncode==0 or installed.returncode==0
    if not available: missing.append(package)
print(json.dumps({'platform':profile['label'],'repository_packages_missing':missing,
                  'scope':'Distribution repositories only; no external repository enabled and no hosting services installed.'}))
if profile['installation']=='beta' and missing:sys.exit(1)
