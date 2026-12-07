#!/usr/bin/env python3
"""Tests for reviere-data-guard.py. Run: python3 -W error test_reviere_data_guard.py"""
import importlib.util
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('guard', os.path.join(HERE, 'reviere-data-guard.py'))
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
guard.log = lambda *a, **k: None   # no syslog lines from tests

WEB = '/home/ecloaiza/devops/projects/reviere'
IOS = '/home/ecloaiza/devops/projects/ios/reviere'


def bash(cmd, cwd=IOS):
    return guard.reasons_for({'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': cwd})


def tool(name, cwd=IOS, **tin):
    return guard.reasons_for({'tool_name': name, 'tool_input': tin, 'cwd': cwd})


class Paths(unittest.TestCase):
    def test_data_files_ask(self):
        for p in (WEB + '/data/storage.json', WEB + '/data', WEB + '/data/entries/2026-12-01.md',
                  WEB + '/Old Data/x.json', WEB + '/data/devices.json', WEB + '/data/photos/a.jpg',
                  '/Users/someone/devops/projects/reviere/data/backups/storage-2026-11-13T04-59-04-334Z-auto.json',
                  '/tmp/reviere-restore/home/storage.json', '/tmp/copy/storage.json', '/tmp/x/storage.json.bak'):
            self.assertTrue(tool('Read', file_path=p), p)
        self.assertTrue(tool('Read', cwd=WEB, file_path='data/storage.json'))
        self.assertTrue(tool('Read', file_path=WEB + '/server/../data/storage.json'))
        self.assertTrue(tool('Edit', file_path=WEB + '/data/storage.json', old_string='a', new_string='b'))

    def test_code_and_docs_are_free(self):
        for p in (WEB + '/server/server.js', WEB + '/server/devices.js', WEB + '/README.md', WEB + '/tests/data.test.js',
                  WEB + '/tests/fixtures/storage.json', WEB + '/journal-data.jsx', WEB + '/public/data.js',
                  IOS + '/reviere/Storage/AppStore.swift', IOS + '/reviere/Models/data.swift',
                  '/home/ecloaiza/devops/projects/mcc/data/storage.json'[:-12] + 'x.json', WEB + '/.env'):
            self.assertEqual(tool('Read', file_path=p), [], p)
        self.assertEqual(tool('Read', file_path=IOS + '/data/notes.md'), [], 'the iOS repo has no journal data folder')

    def test_searches(self):
        self.assertTrue(tool('Grep', pattern='password', path=WEB + '/data'))
        self.assertTrue(tool('Grep', pattern='x', path=WEB, glob='data/**'))
        self.assertTrue(tool('Grep', pattern='x', glob='**/storage*.json'))
        self.assertTrue(tool('Glob', pattern='data/entries/*.md', path=WEB))
        self.assertTrue(tool('Glob', cwd=WEB, pattern='Old Data/**'))
        self.assertTrue(tool('Glob', pattern=WEB + '/data/*'))
        self.assertEqual(tool('Grep', pattern='storage.json', path=WEB + '/server'), [], 'looking for the word in code')
        self.assertEqual(tool('Grep', pattern='data', path=WEB), [], 'a code search of the repo (the tool skips ignored folders)')
        self.assertEqual(tool('Glob', pattern='**/*.swift', path=IOS), [])
        self.assertEqual(tool('Glob', pattern='data/*.csv', path='/home/ecloaiza/devops/projects/garmin'), [])


class Commands(unittest.TestCase):
    def test_reads_of_the_data_ask(self):
        for c in ('cat ~/devops/projects/reviere/data/storage.json',
                  'ssh hailmary "jq length /home/ecloaiza/devops/projects/reviere/data/storage.json"',
                  'ls -la ~/devops/projects/reviere/data',
                  'ls "/home/ecloaiza/devops/projects/reviere/Old Data"',
                  'ls ~/devops/projects/reviere/Old\\ Data',
                  'ssh hailmary \'cd ~/devops/projects/reviere && ls data\'',
                  'cd /home/ecloaiza/devops/projects/reviere && wc -c data/devices.json',
                  'python3 -c "import json;print(json.load(open(\'storage.json\')))"',
                  'head /tmp/x/storage-2026-11-13T04-59-04-334Z-auto.json',
                  'ls data/entries | wc -l',
                  'curl -s https://reviere.home.elikesbikes.com/api/storage/reverie:all-entries',
                  'curl -s -H "Authorization: Bearer $T" http://127.0.0.1:3000/api/photos/abc',
                  'docker exec restic restic restore latest --target /tmp/r --include /home/ecloaiza/devops/projects',
                  'ssh hailmary "docker exec restic restic dump latest /x"',
                  'docker exec reverie cat /app/data/devices.json',
                  'ssh hailmary docker cp reverie:/app/data /tmp/d',
                  'docker run --rm --volumes-from reverie alpine ls /app',
                  'tar czf /tmp/r.tgz ~/devops/projects/reviere',
                  'rsync -a /home/ecloaiza/devops/projects/reviere/ rocky:/tmp/r/',
                  'grep -rn "secret" ~/devops/projects/reviere',
                  'find /home/ecloaiza/devops/projects/reviere -name "*.json"'):
            self.assertTrue(bash(c), c)
        self.assertTrue(bash('ls data', cwd=WEB))
        self.assertTrue(bash('du -sh "Old Data"', cwd=WEB))
        self.assertTrue(bash('grep -rn TODO .', cwd=WEB))
        self.assertTrue(bash('docker compose exec app sh', cwd=WEB))
        self.assertTrue(bash('chmod -R go-rwx data "Old Data"', cwd=WEB), 'a change to the folders asks too')

    def test_code_work_is_free(self):
        for c, cwd in (('npx vitest run', WEB), ('npm run build', WEB), ('git status -sb', WEB),
                       ('grep -rn "signInOf" server/ tests/', WEB), ('cat server/server.js | head -40', WEB),
                       ('rg -n "DATA_DIR" server', WEB), ('ls -la .env', WEB), ('sed -n 1,40p server/devices.js', WEB),
                       ('cat /home/ecloaiza/devops/projects/reviere/server/devices.js', IOS),
                       ('curl -s -o /dev/null -w "%{http_code}" https://reviere.home.elikesbikes.com/', IOS),
                       ('curl -s https://reviere.home.elikesbikes.com/api/devices/self', IOS),
                       ('ssh hailmary "docker inspect reverie --format {{.Config.Labels}}"', IOS),
                       ('ssh hailmary docker logs --tail 20 reverie', IOS),
                       ('xcodebuild test -project reviere.xcodeproj -scheme reviere', IOS),
                       ('grep -rn "storage" reviere/Storage', IOS),
                       ('rsync -a --delete ./ kipp:devops/projects/ios/scratch/reviere-build/', IOS),
                       ('find . -name "*.swift" | wc -l', IOS),
                       ('docker exec restic restic snapshots', IOS),
                       ('ls ~/devops/projects/mcc/data', IOS), ('curl --data @body.json https://example.com/x', WEB),
                       ('tar czf /tmp/a.tgz ~/devops/projects/reviere-notes', IOS)):
            self.assertEqual(bash(c, cwd), [], c)

    def test_text_that_only_mentions_the_data_is_free(self):
        self.assertEqual(bash('gacp_branch_done "3.8.1: storage.json is never read by a test; data/entries too"', WEB), [])
        self.assertEqual(bash('~/scripts/gitlab/issue note reviere 45 "chmod on data/storage.json and Old Data"'), [])
        self.assertEqual(bash("cat > notes.md <<'EOF'\nthe file is data/storage.json\ncurl /api/storage\nEOF"), [])
        self.assertTrue(bash("python3 - <<'EOF'\nprint(open('storage.json').read())\nEOF"), 'a script that is run is checked')
        self.assertTrue(bash('gacp_branch_done "x" && cat data/storage.json', WEB))


class Others(unittest.TestCase):
    def test_browser_and_fetch(self):
        self.assertTrue(tool('mcp__claude-in-chrome__navigate', url='https://reviere.home.elikesbikes.com/', tabId=1))
        self.assertTrue(tool('mcp__claude-in-chrome__javascript_tool', text="fetch('/api/storage/reverie:all-entries')"))
        self.assertTrue(tool('WebFetch', url='https://reviere.home.elikesbikes.com/api/storage/x', prompt='p'))
        self.assertEqual(tool('WebFetch', url='https://reviere.home.elikesbikes.com/', prompt='p'), [], 'no sign-in travels with it')
        self.assertEqual(tool('mcp__claude-in-chrome__navigate', url='https://gitlab.home.elikesbikes.com/ecloaiza/reviere', tabId=1), [])
        self.assertEqual(tool('mcp__claude_ai_Gmail__search_threads', query='reviere'), [])


class Decisions(unittest.TestCase):
    def run_main(self, payload, argv=()):
        out = io.StringIO()
        old = sys.stdin
        sys.stdin = io.StringIO(json.dumps(payload) if not isinstance(payload, str) else payload)
        try:
            with redirect_stdout(out):
                code = guard.main(list(argv))
        finally:
            sys.stdin = old
        return code, out.getvalue()

    def test_ask_deny_and_silence(self):
        call = {'tool_name': 'Read', 'tool_input': {'file_path': WEB + '/data/storage.json'}, 'cwd': IOS,
                'session_id': 's', 'permission_mode': 'default'}
        code, out = self.run_main(call)
        d = json.loads(out)['hookSpecificOutput']
        self.assertEqual((code, d['hookEventName'], d['permissionDecision']), (0, 'PreToolUse', 'ask'))
        self.assertIn('JOURNAL DATA', d['permissionDecisionReason'])
        for mode in ('auto', 'acceptEdits', 'plan'):
            _, out = self.run_main(dict(call, permission_mode=mode))
            self.assertEqual(json.loads(out)['hookSpecificOutput']['permissionDecision'], 'ask', mode)
        for mode in guard.NO_PROMPT_MODES:
            _, out = self.run_main(dict(call, permission_mode=mode))
            self.assertEqual(json.loads(out)['hookSpecificOutput']['permissionDecision'], 'deny', mode)
        self.assertEqual(self.run_main(dict(call, tool_input={'file_path': WEB + '/README.md'})), (0, ''))
        self.assertEqual(self.run_main(call, ['--post']), (0, ''), 'after the call it only logs')
        self.assertEqual(self.run_main('not json'), (0, ''))
        self.assertEqual(self.run_main({}), (0, ''))

    def test_the_log_line_has_no_command_text(self):
        seen = []
        real = guard.subprocess.run
        guard.subprocess.run = lambda args, **k: seen.append(args)
        try:
            guard.__dict__['log'] = spec.loader.exec_module  # placeholder, replaced below
            fresh = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(fresh)
            fresh.subprocess.run = lambda args, **k: seen.append(args)
            fresh.log('ASKED', {'tool_name': 'Bash', 'tool_input': {'command': 'cat storage.json SECRETWORD'},
                                'session_id': 'sess', 'permission_mode': 'auto'}, ['storage-file'])
        finally:
            guard.subprocess.run = real
            guard.log = lambda *a, **k: None
        self.assertEqual(len(seen), 2, 'syslog and Graylog')
        for args in seen:
            self.assertIn('REVIERE_DATA_ASKED: tool=Bash reasons=storage-file', args[-1])
            self.assertNotIn('SECRETWORD', args[-1])


if __name__ == '__main__':
    unittest.main()
