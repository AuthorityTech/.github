import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / '.github/workflows/editorial-merge-paths.yml').read_text()
CONFIRM = textwrap.dedent(SOURCE.split('      - name: Confirm the merge is on the default branch\n', 1)[1]
                          .split('        run: |\n', 1)[1].split('\n\n      - name:', 1)[0])
# What GitHub answered the compare API under load (machinerelations.ai run 46688199820).
GH = '#!/bin/sh\necho "gh: Server Error: Sorry, this diff is temporarily unavailable due to heavy server load. (HTTP 500)" >&2\nexit 1\n'


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


class ConfirmOnDefaultBranch(unittest.TestCase):
    def run_confirm(self, after_on_main):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            origin = tmp / 'origin'
            origin.mkdir()
            git(origin, 'init', '-q', '-b', 'main')
            git(origin, 'config', 'uploadpack.allowAnySHA1InWant', 'true')
            git(origin, 'commit', '-q', '--allow-empty', '-m', 'one')
            before = git(origin, 'rev-parse', 'HEAD')
            if after_on_main:
                git(origin, 'commit', '-q', '--allow-empty', '-m', 'merge')
                after = git(origin, 'rev-parse', 'HEAD')
                git(origin, 'commit', '-q', '--allow-empty', '-m', 'a later merge')
            else:
                git(origin, 'checkout', '-q', '-b', 'side')
                git(origin, 'commit', '-q', '--allow-empty', '-m', 'unmerged')
                after = git(origin, 'rev-parse', 'HEAD')
                git(origin, 'checkout', '-q', 'main')
            # As actions/checkout leaves it: shallow at the merge commit, origin remembered.
            work = tmp / 'work'
            work.mkdir()
            git(work, 'init', '-q')
            git(work, 'remote', 'add', 'origin', origin.as_uri())
            git(work, 'fetch', '-q', '--depth=1', 'origin', after)
            git(work, 'checkout', '-q', after)
            bin_ = tmp / 'bin'
            bin_.mkdir()
            (bin_ / 'gh').write_text(GH)
            (bin_ / 'gh').chmod(0o755)
            env = {**os.environ, 'PATH': f'{bin_}:{os.environ["PATH"]}', 'BASE': 'main', 'BEFORE': before,
                   'AFTER': after, 'GH_TOKEN': 'x', 'GITHUB_REPOSITORY': 'o/r'}
            return subprocess.run(['bash', '-c', CONFIRM], cwd=work, env=env, capture_output=True, text=True)

    def test_a_merge_on_main_passes_while_githubs_diff_service_is_down(self):
        r = self.run_confirm(after_on_main=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_commit_off_main_is_refused(self):
        r = self.run_confirm(after_on_main=False)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('is not on main', r.stdout)


if __name__ == '__main__':
    unittest.main()
