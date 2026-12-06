"""Reject changed downloads and exercise real Ed25519 signatures without host changes."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

ROOT=Path(__file__).resolve().parents[1]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result
loader=module('download_test','installer/download.py')
signer=module('signer_test','tools/build-update-release.py')
updater=module('signed_updater_test','updater/masspanel-updater.py')

class ArtifactTests(unittest.TestCase):
    def exercise(self,content,digest,limit):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);catalog=root/'catalog.json';target=root/'artifact'
            catalog.write_text(json.dumps({'fixture':{'url':'https://example.test/artifact','sha256':digest,'max_bytes':limit,'version':'1'}}))
            with patch.object(loader,'CATALOG',catalog),patch.object(loader.urllib.request,'build_opener') as opener:
                opener.return_value.open.return_value=io.BytesIO(content)
                if hashlib.sha256(content).hexdigest()!=digest or len(content)>limit:
                    with self.assertRaises(ValueError):loader.download('fixture',target)
                    self.assertFalse(target.exists())
                else:
                    self.assertEqual(loader.download('fixture',target),'1');self.assertEqual(target.read_bytes(),content)
    def test_verified_artifact(self):self.exercise(b'valid',hashlib.sha256(b'valid').hexdigest(),10)
    def test_tampered_artifact_removed(self):self.exercise(b'changed',hashlib.sha256(b'valid').hexdigest(),10)
    def test_oversized_artifact_removed(self):self.exercise(b'changed',hashlib.sha256(b'changed').hexdigest(),2)
    def test_insecure_redirect_refused(self):
        with self.assertRaises(ValueError):loader.HTTPSRedirect().redirect_request(None,None,302,'',{},'http://example.test/a')
    def test_bundled_adminneo_is_verified_without_network(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(loader.urllib.request,'build_opener') as opener:
            target=Path(directory)/'adminneo.zip'
            self.assertEqual(loader.download('adminneo',target),'5.7.0')
            opener.return_value.open.assert_not_called()
            catalog=json.loads(loader.CATALOG.read_text())
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(),catalog['adminneo']['sha256'])

    def test_existing_target_and_symlink_not_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'original';target.write_text('keep')
            link=Path(directory)/'link';link.symlink_to(target)
            for destination in (target,link):
                with self.assertRaises(FileExistsError):loader.download('filebrowser',destination)
            self.assertEqual(target.read_text(),'keep')

class SignedReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.package=self.root/'package';self.package.mkdir();files={}
        for name in ('setup.sh','backend/app.py','backend/helper.py','frontend/dist/index.html','installer/engine.py','installer/platforms.json','deploy/install.sh','VERSION','LICENSE'):
            path=self.package/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text('2026.12.06.1-beta' if name=='VERSION' else 'fixture')
            files[name]=hashlib.sha256(path.read_bytes()).hexdigest()
        (self.package/'release-manifest.json').write_text(json.dumps({'schema':1,'files':files,'source_commit':'a'*40}))
        key=Ed25519PrivateKey.generate();self.key=self.root/'private.pem'
        self.key.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));self.key.chmod(0o600)
        self.public=self.root/'public.pem';self.public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    def build(self):return signer.build(self.package,self.key,'https://updates.example.test/releases','beta',self.root/'out')
    def test_real_signature_accepted_and_tampering_rejected(self):
        result=self.build();manifest=json.loads(Path(result['manifest']).read_text())
        with patch.object(updater,'PUBLIC_KEY',self.public):
            version,artifact=updater.verify_manifest(manifest)
            self.assertEqual(version,'2026.12.06.1-beta')
            self.assertEqual(artifact['sha256'],hashlib.sha256(Path(result['artifact']).read_bytes()).hexdigest())
            manifest['version']='2026.12.07.1-beta'
            with self.assertRaises(RuntimeError):updater.verify_manifest(manifest)
        self.assertFalse(result['published'])
    def test_modified_source_is_not_signed(self):
        (self.package/'backend/app.py').write_text('tampered')
        with self.assertRaises(ValueError):self.build()
    def test_key_cannot_be_public_or_inside_package(self):
        self.key.chmod(0o644)
        with self.assertRaises(ValueError):self.build()
        self.key.chmod(0o600);new=self.package/'private.pem';self.key.rename(new);self.key=new
        with self.assertRaises(ValueError):self.build()
    def test_beta_cannot_be_labelled_stable(self):
        with self.assertRaises(ValueError): signer.build(self.package,self.key,'https://updates.example.test/releases','stable',self.root/'out')

    def test_existing_output_not_overwritten(self):
        result=self.build();content=Path(result['manifest']).read_bytes()
        with self.assertRaises(ValueError):self.build()
        self.assertEqual(Path(result['manifest']).read_bytes(),content)
