import sys
import site
import sysconfig

print(f"sys.prefix: {sys.prefix}")
print(f"site.getsitepackages: {site.getsitepackages() if hasattr(site, 'getsitepackages') else 'Not available'}")
print(f"sysconfig purelib: {sysconfig.get_paths()['purelib']}")
print(f"sysconfig platlib: {sysconfig.get_paths()['platlib']}")
