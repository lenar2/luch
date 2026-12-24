#!/usr/bin/env python3
"""Run with --install to add LUCH's selected repository reader to this paired device."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path



def clean_ref(value, fallback=None):
    v=str(value or fallback or '')
    if not v or not re.fullmatch(r'[A-Za-z0-9._/-]{1,240}',v) or '..' in v or v.startswith('/') or v.endswith('/'):
        raise ValueError('INVALID_REF')
    return v


def safe_rel(value, allow_empty=False):
    v=str(value or '')
    if allow_empty and not v: return ''
    if not v or v.startswith('/') or '\x00' in v:
        raise ValueError('INVALID_PATH')
    n=os.path.normpath(v).replace('\\','/')
    if n in ('.','..') or n.startswith('../'):
        raise ValueError('INVALID_PATH')
    return n


def paired_repository_name(value):
    if not isinstance(value,str):
        raise ValueError('INVALID_SELECTED_REPOSITORY')
    value=value.lower()
    if (not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?/[a-z0-9_.-]{1,100}',value)
        or value.split('/')[1] in ('.','..')):
        raise ValueError('INVALID_SELECTED_REPOSITORY')
    return value


def paired_repo_metadata(repository):
    # Immutable ID from the provider, independent of branch contents. Use the
    # device's existing gh login if present. Public metadata also works without gh.
    import urllib.request
    if shutil.which('gh'):
        cmd=['gh','api','--hostname','github.com','repos/'+repository,
             '--jq','{id: .id, full_name: .full_name}']
        cp=subprocess.run(cmd,capture_output=True,timeout=8,check=False)
        if cp.returncode==0:
            return json.loads(cp.stdout)
    req=urllib.request.Request('https://api.github.com/repos/'+repository,
           headers={'Accept':'application/vnd.github+json','User-Agent':'LUCH-paired-repo'})
    with urllib.request.urlopen(req,timeout=5) as reply:
        return json.loads(reply.read(131073))


def selected_git_target(repository):
    https = 'https://github.com/' + repository + '.git'
    if shutil.which('gh'):
        return ['git', '-c', 'credential.https://github.com.helper=',
                '-c', 'credential.https://github.com.helper=!gh auth git-credential'], https
    # Git's normal URL rewrites and HTTPS credential helpers continue to apply.
    # An existing SSH transport or agent selects the device's normal SSH identity.
    ssh_configured = bool(os.environ.get('SSH_AUTH_SOCK') or os.environ.get('GIT_SSH') or
                          os.environ.get('GIT_SSH_COMMAND'))
    if not ssh_configured:
        configured = subprocess.run(['git','config','--get','core.sshCommand'],
                                    capture_output=True,timeout=3,check=False)
        ssh_configured = configured.returncode == 0
    if ssh_configured:
        return ['git'], 'git@github.com:' + repository + '.git'
    return ['git'], https


def selected_git(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, env={**os.environ,'GIT_TERMINAL_PROMPT':'0'},
                          check=True, capture_output=True, timeout=12).stdout


def selected_repository(args,read=False):
    keys={'repo','repo_id','path','ref','maxBytes'} if read else {'repo','repo_id'}
    if not isinstance(args,dict) or set(args)-keys:
        raise ValueError('INVALID_SELECTED_REPOSITORY')
    r=paired_repository_name(args['repo'])
    def identity():
        row=paired_repo_metadata(r)
        name=paired_repository_name(row['full_name'])
        rid=row['id']
        if name!=r or type(rid) is not int or not 0<rid<2**63:
            raise ValueError('REPOSITORY_CHANGED')
        if 'repo_id' in args and args['repo_id']!=str(rid):
            raise ValueError('REPOSITORY_CHANGED')
        return {'repo':r,'repo_id':str(rid)}
    result=identity()
    git, endpoint = selected_git_target(r)
    if not read:
        head = selected_git([*git,'ls-remote','--exit-code',endpoint,'HEAD']).decode('ascii').split()
        if len(head)!=2 or head[1]!='HEAD' or not re.fullmatch('[a-f0-9]{40}',head[0]):
            raise ValueError('REPOSITORY_NOT_READY')
        return dict(result,ok=True)
    if args.get('repo_id')!=result['repo_id']:raise ValueError('REPOSITORY_CHANGED')
    raw_path=args['path']
    if not isinstance(raw_path,str):raise ValueError('INVALID_PATH')
    p = safe_rel(raw_path.replace('\\','/'))
    cap=args.get('maxBytes',262144)
    if type(cap) is not int or not 1<=cap<=1048576:raise ValueError('INVALID_LIMIT')
    ref = args.get('ref')
    if not ref:
        listing = selected_git([*git,'ls-remote','--symref',endpoint,'HEAD']).decode('ascii')
        matched = re.search(r'ref: refs/heads/([^\s]+)\s+HEAD', listing)
        if matched is None: raise ValueError('DEFAULT_BRANCH_NOT_FOUND')
        ref = matched.group(1)
    ref = clean_ref(ref)
    if ref.startswith('-'):raise ValueError('INVALID_REF')
    with tempfile.TemporaryDirectory(prefix='luch-gh-read-') as directory:
        selected_git(['git','init','-q'],directory)
        selected_git([*git,'fetch','-q','--depth=1',endpoint,ref],directory)
        oid = selected_git(['git','rev-parse','--verify','FETCH_HEAD:'+p],directory).decode('ascii').strip()
        if not re.fullmatch('[a-f0-9]{40}',oid) or selected_git(['git','cat-file','-t',oid],directory) != b'blob\n':
            raise ValueError('FILE_NOT_FOUND')
        if int(selected_git(['git','cat-file','-s',oid],directory))>cap:raise ValueError('FILE_TOO_LARGE')
        raw=selected_git(['git','cat-file','blob',oid],directory)
        if len(raw)>cap or identity()!=result:raise ValueError('REPOSITORY_CHANGED')
        return dict(result,ok=True,ref=ref,path=p,sha=oid,bytes=len(raw),text=raw.decode('utf-8'))


def install():
    target = Path.home() / '.local/lib/luch-github/adapter.py'
    source = Path(__file__).read_bytes()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Publish a complete file with link(2)'s no-overwrite guarantee.
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix='.luch-install-', delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(source)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.chmod(tmp.name, 0o700)
            try:
                os.link(pending, target)
            except FileExistsError:
                if target.is_symlink() or not target.is_file() or target.read_bytes()!=source:
                    raise ValueError('EXISTING_ADAPTER_PRESERVED') from None
                return {'ok': True, 'status': 'already_installed'}
        finally:
            pending.unlink(missing_ok=True)
    return {'ok': True, 'status': 'installed'}


def main(argv):
    if argv == ['--install']:
        return install()
    if len(argv) != 2 or argv[0] not in ('selected_repo_probe','selected_repo_file'):
        raise ValueError('UNSUPPORTED_ACTION')
    return selected_repository(json.loads(argv[1]),read=argv[0]=='selected_repo_file')


if __name__ == '__main__':
    try:
        output = main(sys.argv[1:])
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        errors = {'UNSUPPORTED_ACTION', 'EXISTING_ADAPTER_PRESERVED', 'INVALID_SELECTED_REPOSITORY',
                  'REPOSITORY_CHANGED', 'REPOSITORY_NOT_READY', 'INVALID_PATH', 'INVALID_LIMIT',
                  'INVALID_REF', 'DEFAULT_BRANCH_NOT_FOUND', 'FILE_NOT_FOUND', 'FILE_TOO_LARGE'}
        code = str(exc)
        print(json.dumps({'ok':False,'error':code if code in errors else 'PROVIDER_UNAVAILABLE'}))
        raise SystemExit(1)
    print(json.dumps(output, ensure_ascii=False))
