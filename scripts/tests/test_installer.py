"""Regression checks for the requirement to leave nginx untouched."""
from pathlib import Path
import re
import shlex
import subprocess
import unittest
from packaging.requirements import Requirement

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
        first_install = source.index('install -d ')
        self.assertLess(source.index('Set SMOKE_BASE_URL'), first_install)
        self.assertLess(source.index('command -v nginx'), first_install)
        self.assertLess(source.index('\nnginx -t\n'), first_install)
        self.assertLess(source.index('systemctl is-active --quiet eab-credit'), first_install)
        self.assertLess(source.index('Insufficient free disk space'), first_install)

    def test_update_preserves_service_configuration_and_system_packages(self):
        source = INSTALLER.read_text()
        for forbidden in ['/etc/systemd/system', 'systemctl daemon-reload', 'systemctl enable', 'apt-get', 'useradd', 'groupadd']:
            self.assertNotIn(forbidden, source)
        pip_installs = [line for line in source.splitlines() if '-m pip install' in line]
        self.assertEqual(len(pip_installs), 2)
        self.assertTrue(all('--no-cache-dir' in line for line in pip_installs))

    def test_linux_installs_cpu_xgboost_only(self):
        requirements = INSTALLER.parents[1] / 'flask_app/requirements.txt'
        selected = {}
        for line in requirements.read_text().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            requirement = Requirement(line)
            if requirement.marker is None or requirement.marker.evaluate({'platform_system': 'Linux'}):
                selected[requirement.name] = requirement
        self.assertIn('xgboost-cpu', selected)
        self.assertNotIn('xgboost', selected)
        self.assertEqual(str(selected['xgboost-cpu'].specifier), '==3.4.1')

    def test_package_staging_uses_the_release_disk_instead_of_tmpfs(self):
        source = INSTALLER.read_text()
        self.assertIn('df -Pk "$install_root"', source)
        self.assertNotIn('df -Pk /tmp', source)
        self.assertNotIn('"$install_root" /tmp', source)
        self.assertIn('pip_tmp="$release_dir/.pip-tmp"', source)
        for line in source.splitlines():
            if '-m pip install' in line or '-m venv' in line:
                self.assertTrue(line.strip().startswith('TMPDIR="$pip_tmp"'), line)


if __name__ == '__main__':
    unittest.main()
