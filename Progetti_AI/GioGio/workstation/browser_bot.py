"""Compatibility entry point. The bridge now starts without a project assignment."""
import subprocess, sys
if __name__ == '__main__':
    raise SystemExit(subprocess.call(['powershell.exe', '-NoLogo', '-NoProfile', '-File', r'C:\Users\Manuel\Documents\Interpreter-Tools\ponte.ps1', *sys.argv[1:]]))