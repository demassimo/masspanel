import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'backend'))
sys.path.insert(0, str(ROOT/'installer'))
from host_runtime import php_runtime
from platforms import platform_for


class RuntimeTests(unittest.TestCase):
    def test_runtime_matches_platform_catalog(self):
        for distro, version in [('ubuntu','22.04'),('ubuntu','24.04'),('debian','12'),('debian','13')]:
            info = {'ID':distro, 'VERSION_ID':version}
            planned = platform_for(info, 'x86_64')['runtime']
            actual = php_runtime(info)
            self.assertEqual(planned['php_service'], actual['service'])
            self.assertEqual(planned['php_pool_dir'], actual['pool_dir'])
            self.assertTrue(actual['socket'].endswith(actual['service']+'.sock'))

    def test_unknown_layout_is_rejected_without_derivative_guessing(self):
        for info in [{'ID':'linuxmint','VERSION_ID':'22.3','ID_LIKE':'ubuntu'},
                     {'ID':'debian','VERSION_ID':'14'}, {'ID':'rocky','VERSION_ID':'9'}]:
            with self.assertRaises(RuntimeError): php_runtime(info)


class InventoryTests(unittest.TestCase):
    def test_inventory_ignores_removed_package_and_retains_exact_source_version(self):
        import subprocess
        from unittest.mock import patch
        spec=importlib.util.spec_from_file_location('runtime_inventory',ROOT/'deploy/write-runtime-lock.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        def query(args,**kwargs):
            value='installed\t3.14.237-1+60.1\tgromox\t3.14.237-1+60.1' if args[-1]=='gromox' else 'config-files\t1\told\t1'
            return subprocess.CompletedProcess(args,0,stdout=value)
        with patch.object(module.subprocess,'run',side_effect=query):
            binaries,sources=module.inventory()
        self.assertEqual(binaries,{'gromox':'3.14.237-1+60.1'})
        self.assertEqual(sources['gromox']['version'],binaries['gromox'])
