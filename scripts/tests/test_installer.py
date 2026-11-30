"""Regression checks for the requirement to leave nginx untouched."""
from pathlib import Path
import re
import shlex
import subprocess
import unittest

INSTALLER = Path(__file__).resolve().parents[2] / 'deploy/install-vm.sh'


class InstallerTests(unittest.TestCase):
    def test_shell_syntax(self):
        subprocess.run(['bash', '-n', str(INSTALLER)], check=True)

    def test_nginx_is_only_checked_and_never_reconfigured(self):
        source = INSTALLER.read_text()
        executable = '\n'.join(line for line in source.splitlines() if not line.lstrip().startswith('#'))
        self.assertNotIn('/etc/nginx', executable)
        self.assertNotIn('deploy/nginx.conf', executable)
        self.assertNotIn('PRESERVE_NGINX', executable)
        for line in executable.splitlines():
            tokens = shlex.split(line)
            if tokens and tokens[0] == 'nginx':
                self.assertEqual(tokens, ['nginx', '-t'])
            if tokens and tokens[0] in {'apt-get', 'apt', 'systemctl', 'service'}:
                self.assertFalse(any(re.fullmatch(r'nginx(?:[.=@-].*)?', token) for token in tokens), line)

    def test_existing_origin_and_nginx_are_required_before_host_changes(self):
        source = INSTALLER.read_text()
        first_install = source.index('apt-get update')
        self.assertLess(source.index('Set SMOKE_BASE_URL'), first_install)
        self.assertLess(source.index('command -v nginx'), first_install)
        self.assertLess(source.index('\nnginx -t\n'), first_install)


if __name__ == '__main__':
    unittest.main()
