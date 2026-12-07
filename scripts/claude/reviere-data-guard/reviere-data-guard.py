#!/usr/bin/env python3
"""
reviere-data-guard v1.0.0: Claude Code hook that stops and asks the owner before a session touches the
Reviere journal's data (linux_dotfiles#53, reviere#44; owner's rule of 2026-12-06).

Code and docs are free. Data is: the web repo's `data` and `Old Data` folders on any host, storage.json and
its copies, the storage and photo API, restic restores, the server's container, and the journal site in a
signed-in browser.

  PreToolUse   prints an "ask" decision for a call that touches the data; anything else passes untouched.
               A session that can't ask anyone (permission mode in NO_PROMPT_MODES) gets "deny" instead.
  PostToolUse  (run with --post) logs that an asked call ran, which means the owner approved it.

Each ask and each approval goes to syslog and to Graylog with the tool, the reason codes, the host and the
session id. The command text itself is never logged: it may hold a token.

Limits, on purpose stated here: this reads the text of a call, so it stops mistakes and honest sessions. A
command built to hide what it reads (a path put together in a variable, a script file that opens the data)
gets past it. Encryption at rest is the measure that holds against that.

Installed root-owned by install.sh, so a session can't edit it. Tests: test_reviere_data_guard.py
"""
import json
import os
import re
import socket
import subprocess
import sys

VERSION = '1.0.0'
GRAYLOG = ('192.168.5.25', '514')

# Permission modes in which nobody is shown a prompt: there the guard refuses instead of asking.
NO_PROMPT_MODES = {'bypassPermissions', 'dontAsk'}

# The web repo's root, on any host and under any home: .../projects/reviere (never .../projects/ios/reviere).
WEB_ROOT = r'(?<![\w-])projects/reviere'
DATA_DIR = r'(?:data|Old\\?[ ]Data)'

# --- paths (Read, Grep, Glob, Edit, Write) ---------------------------------------------------------------

def is_web_root(path):
    return re.search(WEB_ROOT + r'/?$', os.path.normpath(path or '')) is not None


def path_reasons(path, cwd=''):
    """Why a file or folder path is journal data: a list of reason codes, empty when it isn't."""
    if not path:
        return []
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd or '/', path)
    path = os.path.normpath(path)
    reasons = []
    if re.search(WEB_ROOT + r'/(data|Old Data)(/|$)', path):
        reasons.append('data-folder')
    if 'reviere-restore' in path:
        reasons.append('restore-folder')
    name = os.path.basename(path)
    if re.fullmatch(r'storage(-[\w.:-]+)?\.json(\.\w+)*', name) and '/tests/' not in path and '/node_modules/' not in path:
        reasons.append('storage-file')
    return reasons


def glob_reasons(pattern, cwd=''):
    """A search pattern that names the data folders (Grep's glob, Glob's pattern)."""
    if not pattern:
        return []
    if re.search(r'(^|/)(data|Old Data)(/|$)', pattern) and (is_web_root(cwd) or re.search(WEB_ROOT, pattern)):
        return ['data-folder']
    if re.search(r'storage[\w*.-]*\.json', pattern):
        return ['storage-file']
    return []


# --- shell commands (Bash) --------------------------------------------------------------------------------

def strip_text_only(cmd):
    """Takes out text that is written somewhere, not run: heredoc bodies of cat/tee, and the message of a
    gacp_* or `issue` command. A note that only mentions storage.json must not stop the work."""
    lines, out, i = cmd.split('\n'), [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = re.search(r'<<-?\s*[\'"]?(\w+)[\'"]?', line)
        if m and re.search(r'\b(cat|tee)\b[^<]*$', line[:m.start()]):
            tag = m.group(1)
            i += 1
            while i < len(lines) and lines[i].strip() != tag:
                i += 1
            if i < len(lines):
                out.append(lines[i])
        i += 1
    cmd = '\n'.join(out)
    quoted = r'(?:"(?:[^"\\]|\\.)*"|\'[^\']*\')'
    cmd = re.sub(r'((?:^|[\s;&|(])gacp_\w+\s+)' + quoted, r'\1""', cmd)
    cmd = re.sub(r'((?:^|[\s;&|(/])issue\s+(?:open|note|fixed|close)\b[^\n;&|]*?)((?:\s+(?:--\w+\s+)?' + quoted + r')+)', r'\1 ""', cmd)
    return cmd


RECURSIVE_TOOL = (r'\b(grep|egrep|fgrep)\s+(?:-\w+\s+)*(?:-\w*[rR]\w*|--recursive)|\brg\b[^;&|\n]*(--no-ignore|\s-u+\b)'
                  r'|\bfind\b|\btar\b|\brsync\b|\bscp\b|\bzip\b|\b7z\b|\bcp\s+(?:-\w+\s+)*-\w*[raR]')


def command_reasons(cmd, cwd=''):
    cmd = strip_text_only(cmd or '')
    reasons = []
    in_root = is_web_root(cwd) or re.search(r'\bcd\s+["\']?\S*' + WEB_ROOT + r'/?["\']?\s*(&&|;|\n)', cmd) is not None

    if re.search(WEB_ROOT + r'/' + DATA_DIR + r'(?![\w-])', cmd):
        reasons.append('data-folder')
    elif in_root and re.search(r'(?:^|[\s"\'=(<])(?:\./)?' + DATA_DIR + r'(?:/|["\']|\s|$)', cmd):
        reasons.append('data-folder')
    if re.search(r'storage(-[\w.:*-]+)?\.json|data/(entries|photos|backups)\b|reviere-restore', cmd):
        reasons.append('storage-file')
    if re.search(r'/api/(storage|photos)\b', cmd):
        reasons.append('storage-api')
    if re.search(r'\brestic\b[^;&|\n]*\b(restore|dump|mount|cat)\b', cmd):
        reasons.append('restic-restore')
    if (re.search(r'\bdocker\s+(exec|cp|attach|export|commit)\b[^;&|\n]*\b(reverie|reviere)\b', cmd)
            or re.search(r'\bdocker\s+run\b[^;&|\n]*(--volumes-from|-v|--volume|--mount)[^;&|\n]*(reverie|reviere)', cmd)
            or (re.search(r'\bdocker\s+compose\b[^;&|\n]*\b(exec|cp)\b', cmd) and (in_root or re.search(r'reverie|reviere', cmd)))):
        reasons.append('container')
    # A tool that walks a whole tree, pointed at the web repo's root, reads the data folders with the rest.
    if 'data-folder' not in reasons and re.search(RECURSIVE_TOOL, cmd):
        whole_root = re.search(WEB_ROOT + r'/?(?=$|[\s"\';|&)])', cmd) is not None
        here = in_root and re.search(r'(?:^|\s)(?:\.|\./|\*)(?=$|[\s;|&)])', cmd) is not None
        if whole_root or here:
            reasons.append('whole-repo')
    return reasons


# --- everything else (browser tools, web fetches, other MCP tools) ----------------------------------------

JOURNAL_SITE = r'(reviere|reverie)[\w-]*\.home\.elikesbikes\.com'


def other_reasons(tool, tool_input):
    text = json.dumps(tool_input or {}, ensure_ascii=False)
    reasons = []
    if re.search(r'/api/(storage|photos)\b', text):
        reasons.append('storage-api')
    # A browser carries the owner's sign-in, so the site itself shows the journal there.
    if re.search(r'chrome|browser|playwright|puppeteer', tool, re.I) and re.search(JOURNAL_SITE, text):
        reasons.append('journal-site')
    return reasons


def reasons_for(data):
    tool = data.get('tool_name') or ''
    tin = data.get('tool_input') or {}
    cwd = data.get('cwd') or ''
    if tool == 'Bash':
        return command_reasons(tin.get('command') or '', cwd)
    if tool in ('Read', 'Edit', 'Write', 'NotebookEdit'):
        return path_reasons(tin.get('file_path') or tin.get('notebook_path') or '', cwd)
    if tool in ('Grep', 'Glob'):
        found = path_reasons(tin.get('path') or '', cwd) if tin.get('path') else []
        for key in ('glob', 'pattern') if tool == 'Grep' else ('pattern',):
            if key == 'pattern' and tool == 'Grep':
                continue  # Grep's pattern is what to look for, not where
            found += glob_reasons(tin.get(key) or '', tin.get('path') or cwd)
        return sorted(set(found))
    return other_reasons(tool, tin)


WORDS = {
    'data-folder': "the journal's data folder",
    'restore-folder': 'a restore folder of the journal',
    'storage-file': 'the journal file (storage.json, entries, photos or backups)',
    'storage-api': 'the storage or photo API',
    'restic-restore': 'a restic restore, which can bring the journal back out of a backup',
    'container': "the journal server's container",
    'whole-repo': "the whole web repo, data folders included",
    'journal-site': 'the journal site in a signed-in browser',
}


def log(event, data, reasons):
    line = 'REVIERE_DATA_%s: tool=%s reasons=%s host=%s session=%s mode=%s' % (
        event, data.get('tool_name') or '?', ','.join(reasons), socket.gethostname().split('.')[0],
        (data.get('session_id') or '?')[:36], data.get('permission_mode') or '?')
    for extra in ([], ['-n', GRAYLOG[0], '-P', GRAYLOG[1], '--udp']):
        try:
            subprocess.run(['logger'] + extra + ['-t', 'claude-hook', '-p', 'local0.warning', line],
                           timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


def main(argv):
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    reasons = reasons_for(data)
    if not reasons:
        return 0
    if '--post' in argv:
        log('APPROVED', data, reasons)
        return 0
    cant_ask = (data.get('permission_mode') or '') in NO_PROMPT_MODES
    log('DENIED' if cant_ask else 'ASKED', data, reasons)
    what = '; '.join(WORDS.get(r, r) for r in reasons)
    reason = ('JOURNAL DATA: this touches ' + what + '. The owner approves every read of the Reviere journal by hand '
              '(rule of 2026-12-06); code and docs are free.')
    if cant_ask:
        reason += ' This session can\'t show a prompt, so it is refused: the owner runs it, or starts a session that can ask.'
    print(json.dumps({'hookSpecificOutput': {
        'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny' if cant_ask else 'ask',
        'permissionDecisionReason': reason,
    }}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
