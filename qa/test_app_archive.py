import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import app_archive


class ArchiveTests(unittest.TestCase):
    def archive(self, root, members):
        path = root/'source.tar.gz'
        with tarfile.open(path,'w:gz') as output:
            for name, kind, data in members:
                info = tarfile.TarInfo(name);info.type=kind;info.mode=0o4777
                if kind == tarfile.REGTYPE:
                    info.size=len(data);output.addfile(info,io.BytesIO(data))
                else:
                    info.linkname='/etc/passwd';output.addfile(info)
        return path

    def test_valid_package_strips_one_root_and_drops_archive_permissions(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);dest=root/'out';dest.mkdir()
            archive=self.archive(root,[('app/dir/index.php',tarfile.REGTYPE,b'hello')])
            app_archive.extract(archive,dest,'app')
            self.assertEqual((dest/'dir/index.php').read_bytes(),b'hello')
            self.assertFalse((dest/'dir/index.php').stat().st_mode & 0o7111)

    def test_bad_inventory_is_rejected_before_writes(self):
        for name,kind in [('../escape',tarfile.REGTYPE),('/abs',tarfile.REGTYPE),
                          ('app/../../escape',tarfile.REGTYPE),('app/link',tarfile.SYMTYPE),
                          ('app/hard',tarfile.LNKTYPE),('app/device',tarfile.CHRTYPE),
                          ('wrong/file',tarfile.REGTYPE)]:
            with self.subTest(name=name,kind=kind), tempfile.TemporaryDirectory() as folder:
                root=Path(folder);dest=root/'out';dest.mkdir()
                archive=self.archive(root,[('app/safe',tarfile.REGTYPE,b'ok'),(name,kind,b'evil')])
                with self.assertRaises(ValueError):app_archive.extract(archive,dest,'app')
                self.assertEqual(list(dest.iterdir()),[])

    def test_existing_symlink_and_files_are_never_followed_or_overwritten(self):
        for symlink in (True,False):
            with tempfile.TemporaryDirectory() as folder:
                root=Path(folder);dest=root/'out';dest.mkdir();outside=root/'outside';outside.mkdir()
                if symlink:(dest/'dir').symlink_to(outside,target_is_directory=True)
                else:(dest/'dir').mkdir();(dest/'dir/file').write_text('original')
                archive=self.archive(root,[('dir/file',tarfile.REGTYPE,b'evil')])
                with self.assertRaises(OSError):app_archive.extract(archive,dest)
                self.assertEqual(list(outside.iterdir()),[])
                if not symlink:self.assertEqual((dest/'dir/file').read_text(),'original')

    def test_expansion_limit_and_duplicate_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);dest=root/'out';dest.mkdir()
            archive=self.archive(root,[('file',tarfile.REGTYPE,b'12345')])
            with patch.object(app_archive,'MAX_EXPANDED_BYTES',4),self.assertRaises(ValueError):
                app_archive.extract(archive,dest)
            archive=self.archive(root,[('file',tarfile.REGTYPE,b'x'),('./file',tarfile.REGTYPE,b'y')])
            with self.assertRaises(ValueError):app_archive.extract(archive,dest)
            self.assertEqual(list(dest.iterdir()),[])

    def test_internal_symlinks_become_regular_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);dest=root/'out';dest.mkdir();archive=root/'source.tar'
            with tarfile.open(archive,'w') as output:
                data=tarfile.TarInfo('app/notice');data.size=3;output.addfile(data,io.BytesIO(b'GPL'))
                link=tarfile.TarInfo('app/dist/license');link.type=tarfile.SYMTYPE;link.linkname='../notice';output.addfile(link)
            app_archive.extract(archive,dest,'app')
            self.assertEqual((dest/'dist/license').read_bytes(),b'GPL')
            self.assertFalse((dest/'dist/license').is_symlink())
