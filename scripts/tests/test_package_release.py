from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from package_release import write_archive


class PackageReleaseTests(unittest.TestCase):
    def test_same_size_html_changes_get_different_cache_validators(self):
        with tempfile.TemporaryDirectory() as directory:
            validators = []
            for index, html in enumerate([b'<html>old</html>', b'<html>new</html>']):
                output = Path(directory) / f'{index}.tar.gz'
                write_archive(output, {'flask_app/frontend/dist/index.html': html}, 1796000000 + index)
                with tarfile.open(output) as archive:
                    info = archive.getmember('flask_app/frontend/dist/index.html')
                    validators.append(f'{info.mtime:x}-{info.size:x}')
                    self.assertEqual(archive.extractfile(info).read(), html)
            self.assertNotEqual(validators[0], validators[1])

    def test_same_commit_and_content_produce_identical_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            contents = {'deploy/install-vm.sh': b'#!/bin/bash\n', 'flask_app/frontend/dist/index.html': b'<html></html>'}
            a, b = Path(directory) / 'a.tar.gz', Path(directory) / 'b.tar.gz'
            write_archive(a, contents, 1796000000)
            write_archive(b, contents, 1796000000)
            self.assertEqual(a.read_bytes(), b.read_bytes())


if __name__ == '__main__':
    unittest.main()
