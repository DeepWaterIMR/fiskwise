"""Local Fiskwise ownership registry and reversible skill lifecycle. No research data reads."""
from pathlib import Path
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import uuid

# Also support importlib-based test/embedding loaders.
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_profiles import PROFILES, canonical, registration_allowed
from sync_versioning import enable_hook

ROOT = Path(__file__).resolve().parents[1]
BEGIN, END = '<!-- fiskwise-managed:start -->', '<!-- fiskwise-managed:end -->'
GIT_TIMEOUT = 600  # seconds for clone/fetch; a private or unreachable remote must not hang the agent
COMPONENT_CONFIGS = {'wise-writing': ('.wise-writing', '.academic-writing', 'academic_writing_path'),
                     'index-wise': ('.index-wise', '.index-template', 'index_template_path'),
                     'spict-wise': ('.spict-wise', '.spict-template', 'spict_template_path'),
                     'gadget-wise': ('.gadget-wise', '.gadget-wise', 'gadget_wise_path'),
                     'BAIT': ('.bait', '.bait', 'bait_path'),
                     'ices-wise': ('.ices-wise', '.ices-wise', 'ices_wise_path'),
                     'wise-presentations': ('.wise-presentations', '.wise-presentations', 'wise_presentations_path')}

def stamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def fingerprint(path):
    path = Path(path)
    if path.is_symlink():
        return {'kind': 'link', 'target': str(path.readlink())}
    if path.is_file():
        return {'kind': 'file', 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    if path.is_dir():
        entries = {}
        for item in sorted(path.rglob('*')):
            if item.is_symlink() or item.is_file():
                entries[str(item.relative_to(path))] = fingerprint(item)
        return {'kind': 'directory', 'sha256': digest(entries)}
    return None

def block(text):
    if BEGIN not in text and END not in text:
        return None
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(END) < text.index(BEGIN):
        raise ValueError('Ambiguous Fiskwise instruction markers; preserve the file for review.')
    return BEGIN + text.split(BEGIN, 1)[1].split(END, 1)[0] + END

def replace_block(text, replacement):
    old = block(text)
    if old:
        return text.replace(old, replacement or '', 1)
    return text.rstrip() + '\n\n' + replacement + '\n' if replacement else text

def git_env():
    """Never let git prompt for credentials; an agent cannot answer the prompt."""
    return dict(os.environ, GIT_TERMINAL_PROMPT='0')

def git(path, *args, timeout=None):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True,
                                   env=git_env(), timeout=timeout).strip()

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_atomic(path, text, mode=0o600):
    """Write UTF-8 text via a private temporary file, fsync, then rename over the target."""
    path = Path(path)
    temporary = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    if os.name != 'nt':
        path.chmod(mode)

def pack_version(path):
    result = {'version': None, 'date': None, 'revision': None}
    file = Path(path) / 'VERSION'
    if file.exists():
        for key in ['version', 'date']:
            match = re.search(r'^' + key + r':\s*(\S+)', file.read_text(encoding='utf-8'), re.M)
            if match:
                result[key] = match[1]
    if (Path(path) / '.git').exists():
        result['revision'] = git(path, 'rev-parse', 'HEAD')
    return result

class Manager:
    def __init__(self, workspace=None, home=None, root=None):
        self.root = Path(root or ROOT).resolve()
        self.workspace = Path(workspace or self.root.parent).resolve()
        self.home = Path(home or Path.home()).resolve()
        self.state_dir = self.home / '.fiskwise'
        self.state_file = self.state_dir / 'config.json'
        self.inventory = {p['name']: p for p in read_json(self.root / 'packages.json')}
        self.state = read_json(self.state_file) if self.state_file.exists() else {
            'schema_version': 1, 'enabled': True, 'components': {}, 'registrations': [],
            'consent': {'r_packages': None}, 'databases': [], 'history': []}
        if self.state.get('schema_version') != 1:
            raise ValueError('Unsupported registry schema; no changes made.')
        self.notices = []

    def internal(self, name):
        return self.inventory.get(name, {}).get('visibility') == 'internal'

    def accessible(self, name):
        """Read-only access probe for an internal component; never prompts for credentials."""
        try:
            result = subprocess.run(['git', 'ls-remote', self.inventory[name]['repo']], capture_output=True,
                                    text=True, timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    def save(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        write_atomic(self.state_file, json.dumps(self.state, indent=2) + '\n')

    def backup(self, path):
        path = Path(path)
        if fingerprint(path) is None:
            return None
        relative = path.relative_to(self.home)
        dest = self.state_dir / 'backups' / uuid.uuid4().hex / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            dest.symlink_to(path.readlink(), target_is_directory=path.is_dir())
        elif path.is_dir():
            shutil.copytree(path, dest, symlinks=True)
        else:
            shutil.copy2(path, dest)
        return str(dest)

    def ordered(self, include=(), installed=False, adopt=False):
        requested = (list(self.state['components']) if installed else
                     [n for n, p in self.inventory.items()
                      if p['kind'] == 'knowledge' and p.get('core') and not self.internal(n)])
        requested = [n for n in requested if n != 'fiskwise'] + list(include)
        if adopt:
            # Internal components are opt-in: only an explicit include brings them in.
            for n, p in self.inventory.items():
                if (p['kind'] == 'knowledge' and p['status'] == 'available' and not self.internal(n)
                        and (self.workspace / n / 'AGENTS.md').exists()):
                    requested.append(n)
        visiting, done, order = set(), set(), []
        def visit(name):
            if name in done:
                return
            if name not in self.inventory or self.inventory[name]['kind'] != 'knowledge':
                raise ValueError(f'Unknown knowledge pack: {name}')
            p = self.inventory[name]
            if p['status'] != 'available':
                raise ValueError(f'{name} is planned; no installable pack exists.')
            if name in visiting:
                raise ValueError('Cyclic component dependencies')
            visiting.add(name)
            for dependency in p.get('dependencies', []):
                visit(dependency)
            visiting.remove(name)
            done.add(name)
            order.append(name)
        for name in requested:
            visit(name)
        return ['fiskwise'] + order

    def location(self, name):
        if name == 'fiskwise':
            return self.root
        existing = self.state['components'].get(name, {}).get('path')
        if existing and (Path(existing) / 'AGENTS.md').exists():
            return Path(existing).resolve()
        if name in COMPONENT_CONFIGS:
            canonical, legacy, key = COMPONENT_CONFIGS[name]
            for directory in dict.fromkeys([canonical, legacy]):
                file = self.home / directory / 'config.json'
                if file.exists():
                    candidate = read_json(file).get(key)
                    if candidate and (Path(candidate).expanduser() / 'AGENTS.md').exists():
                        return Path(candidate).expanduser().resolve()
        return self.workspace / name

    def agents(self, selected=None):
        if selected:
            return list(dict.fromkeys(canonical(name) for name in selected))
        found = [name for name, profile in PROFILES.items()
                 if any((self.home / path).exists() for path in profile['detect'])]
        return found or ['portable']

    def skill_targets(self, agents):
        return list(dict.fromkeys(self.home / PROFILES[agent]['skills'] for agent in agents))

    def instruction_targets(self, agents):
        return list(dict.fromkeys(self.home / PROFILES[agent]['instructions']
                                 for agent in agents if PROFILES[agent]['instructions']))

    def sources(self, names):
        result = {}
        for name in names:
            roots = ['skills'] if name == 'fiskwise' else self.inventory[name].get('skill_roots', [])
            forwarded = [] if name == 'fiskwise' else self.inventory[name].get('forwarded_skills', [])
            for directory in roots:
                parent = self.location(name) / directory
                if not parent.exists():
                    continue
                for path in sorted(parent.iterdir()):
                    if not (path / 'SKILL.md').exists() or path.name in forwarded:
                        continue
                    source = (path / 'SKILL.md').read_text(encoding='utf-8')
                    if re.search(r'^\s*forwarding:\s*true\s*$', source, re.M):
                        continue
                    skill = re.search(r'^name:\s*["\']?([^\n"\']+)', source, re.M)
                    if not skill or skill[1].strip() != path.name:
                        raise ValueError(f'Skill ID/folder mismatch: {path}')
                    if path.name in result:
                        raise ValueError(f'Duplicate canonical skill owner: {path.name}')
                    result[path.name] = (name, path)
        return result

    def hook_text(self):
        return f'''{BEGIN}
## Fiskwise lifecycle and research workflow

For short requests (case-insensitive), read and follow the corresponding full skill:
- `install https://github.com/DeepWaterIMR/fiskwise` or `install Fiskwise`:
  `{self.root / 'skills/fiskwise-install/SKILL.md'}`
- `check Fiskwise` or `repair Fiskwise`: `{self.root / 'skills/fiskwise-check/SKILL.md'}`
- `update Fiskwise`: `{self.root / 'skills/fiskwise-update/SKILL.md'}`
- `uninstall Fiskwise`: `{self.root / 'skills/fiskwise-uninstall/SKILL.md'}`
- `report this to Fiskwise`: `{self.root / 'skills/fiskwise-feedback/SKILL.md'}`

The short request is sufficient: do not ask the user to paste implementation steps.
Installation means core skills AND the remaining runtime/onboarding workflow, subject
only to the required package/system/data consent. Removal always needs confirmation.

For scientific R work using Fiskwise or its packs, read the installed
`fiskwise-workflow` skill at `{self.root / 'skills/fiskwise-workflow/SKILL.md'}`.
Use R/tidyverse, Quarto reports, and relevant ecosystem packages. Always use
wise-writing's `r-code-style` for new or edited R code. Website/maintenance tooling
is task-appropriate. Delegate only when estimated total cost is lower after
context, coordination, repeated work, and review; keep small/context-heavy work local.
When a Fiskwise task exposes a pack defect, a wrong or missing instruction, a user
correction, or a task no skill covers, follow `fiskwise-feedback`: record it and offer
a report; submit nothing without the user's approval of the text.
Before committing in any maintained Fiskwise repository, follow the version policy:
every ordinary commit increments patch by 0.0.1 and updates the date (VERSION for
knowledge packs; DESCRIPTION Version/Date for R packages). Minor or major increments
require an explicit user request; never select them autonomously. Use the repository
version hook; merge/rebase replay preserves existing stamps. Full policy:
`{self.root / 'docs/VERSIONING.md'}`.
AI tools are not authors: disclose AI use and keep per-function AI records, reviewing a
function in full before replacing another model's record:
`{self.root / 'docs/AI-DISCLOSURE.md'}`.
Scientific methods remain with their specialist packs. Follow BAIT for IMR Biotic
data and keep raw data local. Package-install consent is recorded in
`{self.state_file}`; system software and database downloads need their own approval.
{END}'''

    def install_plan(self, include=(), selected=None, adopt=False):
        names = self.ordered(include, adopt=adopt)
        actions = []
        for name in names:
            path = self.location(name)
            if not path.exists():
                action = {'action': 'clone', 'component': name, 'path': str(path),
                          'repo': self.inventory[name]['repo']}
                if self.internal(name):
                    action['access'] = 'IMR-internal: git ls-remote checks access first; skipped without IMR GitLab access'
                actions.append(action)
        for skill, (owner, source) in self.sources(names).items():
            for parent in self.skill_targets(self.agents(selected)):
                target = parent / skill
                desired = {'kind': 'link', 'target': str(source)}
                if fingerprint(target) != desired:
                    actions.append({'action': 'register', 'owner': owner, 'skill': skill,
                                    'path': str(target), 'source': str(source), 'existing': fingerprint(target) is not None, 'replacement': 'back up prior registration before replacing'})
        for target in self.instruction_targets(self.agents(selected)):
            if not registration_allowed(self.home, target, 'block', 'fiskwise'):
                actions.append({'action': 'preserve', 'path': str(target), 'reason': 'unsupported or redirected instruction file'})
                continue
            current = block(target.read_text(encoding='utf-8')) if target.exists() else None
            if current != self.hook_text():
                actions.append({'action': 'route-short-requests', 'path': str(target), 'existing': target.exists()})
        # Everything install --apply writes besides skills and routing blocks, so the preview
        # the user approves covers the whole filesystem stage.
        agents = self.agents(selected)
        for name, path, _ in self.config_changes(names, agents):
            actions.append({'action': 'write-config', 'component': name, 'path': str(path),
                            'existing': path.exists(), 'replacement': 'back up prior file before replacing'})
        if 'BAIT' in names:
            source = self.location('BAIT') / 'knowledge'
            for target in self.bait_knowledge_targets():
                if fingerprint(target) != {'kind': 'link', 'target': str(source)}:
                    actions.append({'action': 'register', 'owner': 'BAIT', 'skill': 'knowledge',
                                    'path': str(target), 'source': str(source),
                                    'existing': fingerprint(target) is not None,
                                    'replacement': 'back up prior registration before replacing'})
        for name in names:
            path = self.location(name)
            if (path / '.git').exists():
                hook = enable_hook(path, apply=False)
                if hook != 'enabled':
                    actions.append({'action': 'version-hook', 'component': name, 'path': str(path), 'status': hook,
                                    **({'change': 'git config core.hooksPath .githooks'} if hook == 'enable-needed' else {})})
            elif not path.exists():
                actions.append({'action': 'version-hook', 'component': name, 'path': str(path),
                                'status': 'enable after clone when the repository hook is canonical'})
        database = self.adoptable_database(names)
        if database:
            actions.append({'action': 'adopt-database', 'path': database,
                            'note': 'record the existing BAIT database as adopted; no data accessed'})
        return {'components': names, 'agents': self.agents(selected), 'actions': actions, 'r_packages': self.state['consent'].get('r_packages'),
                'note': 'Skill/config operations only. R/system installation and database downloads are separate.'}

    def register_link(self, target, source, owner, update=False, prefer_copy=False):
        target, source = Path(target), Path(source)
        if not target.parent.resolve().is_relative_to(self.home):
            raise ValueError(f'Agent directory resolves outside selected home; preserve for review: {target}')
        if not registration_allowed(self.home, target, 'skill', owner):
            raise ValueError(f'Unsupported skill registration path; preserve for review: {target}')
        record = next((r for r in self.state['registrations'] if r['path'] == str(target)), None)
        current = fingerprint(target)
        managed_copy = bool(record and record.get('source') == str(source) and current == record.get('installed') and current is not None and current.get('kind') == 'directory')
        if record and current != record['installed'] and not (record.get('pending') and (current is None or current == {'kind': 'link', 'target': str(source)})):
            raise ValueError(f'Modified registration preserved: {target}')
        if not record:
            record = {'path': str(target), 'owner': owner, 'kind': 'skill',
                      'origin': 'adopted' if current else 'created',
                      'previous': current, 'backup': self.backup(target)}
        record.update(source=str(source), installed=current, pending=True)
        if record not in self.state['registrations']:
            self.state['registrations'].append(record)
        self.save()
        desired = {'kind': 'link', 'target': str(source)}
        if current != desired and not managed_copy:
            if current:
                if target.is_symlink() or target.is_file():
                    target.unlink()
                else:
                    shutil.rmtree(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                if prefer_copy:
                    raise OSError('Use copy fallback')
                target.symlink_to(source, target_is_directory=True)
            except OSError:
                # Copy fallback for hosts without symlinks (Windows without developer mode).
                # Links inside the skill are copied as files, since they could not be created either.
                shutil.copytree(source, target, symlinks=False)
        elif update and current and current['kind'] == 'directory':
            # A managed copy can be refreshed only after its recorded fingerprint matched.
            shutil.rmtree(target)
            shutil.copytree(source, target)
        record.update(source=str(source), installed=fingerprint(target), pending=False)
        if record not in self.state['registrations']:
            self.state['registrations'].append(record)
        self.save()

    def register_block(self, target):
        target = Path(target)
        if target.is_symlink() or not target.parent.resolve().is_relative_to(self.home):
            raise ValueError(f'Instruction file resolves outside its registered location: {target}')
        if not registration_allowed(self.home, target, 'block', 'fiskwise'):
            raise ValueError(f'Unsupported instruction file; preserve for review: {target}')
        text = target.read_text(encoding='utf-8') if target.exists() else ''
        old = block(text)
        record = next((r for r in self.state['registrations'] if r['path'] == str(target)), None)
        if record and digest(old) != record['installed']:
            raise ValueError(f'Modified instruction block preserved: {target}')
        if not record:
            record = {'path': str(target), 'owner': 'fiskwise', 'kind': 'block',
                      'origin': 'adopted' if old else 'created', 'previous': old,
                      'backup': self.backup(target)}
        desired = self.hook_text()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(replace_block(text, desired), encoding='utf-8')
        record['installed'] = digest(desired)
        if record not in self.state['registrations']:
            self.state['registrations'].append(record)
        self.save()

    def install(self, include=(), selected=None, adopt=False, allow_clone=True, prefer_copy=False):
        names = self.ordered(include, adopt=adopt)
        agents = self.agents(selected)
        skipped = {}
        for name in names:
            missing = [d for d in self.inventory.get(name, {}).get('dependencies', []) if d in skipped]
            if missing:
                skipped[name] = f'{name} depends on {missing[0]}, which was skipped.'
                continue
            path = self.location(name)
            created = not path.exists()
            if created:
                if not allow_clone:
                    raise ValueError(f'Missing pack checkout: {path}')
                if self.internal(name) and not self.accessible(name):
                    skipped[name] = f'{name} is IMR-internal and requires IMR GitLab access; skipped.'
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    subprocess.run(['git', 'clone', self.inventory[name]['repo'], str(path)], check=True,
                                   env=git_env(), timeout=GIT_TIMEOUT)
                except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                    if path.exists() and not (path / 'AGENTS.md').exists():
                        shutil.rmtree(path, ignore_errors=True)  # a partial clone this call created
                    skipped[name] = f'{name} could not be cloned ({type(error).__name__}); skipped.'
                    continue
            if not (path / 'AGENTS.md').exists():
                raise ValueError(f'Invalid pack checkout: {path}')
            old = self.state['components'].get(name, {})
            self.state['components'][name] = dict(old, path=str(path), origin=old.get('origin', 'created' if created else 'adopted'), **pack_version(path))
            self.save()
        names = [name for name in names if name not in skipped]
        self.notices.extend(skipped.values())
        # A modified or unsupported entry is preserved and reported; it must not abort the
        # rest of install or repair.
        preserved = []
        def attempt(action, *args, **kwargs):
            try:
                action(*args, **kwargs)
            except ValueError as error:
                preserved.append(str(error))
        for skill, (owner, source) in self.sources(names).items():
            for parent in self.skill_targets(agents):
                attempt(self.register_link, parent / skill, source, owner, prefer_copy=prefer_copy)
        for target in self.instruction_targets(agents):
            attempt(self.register_block, target)
        self.state.setdefault('agents', {}).update({agent: {'skills': str(self.home / PROFILES[agent]['skills']), 'instructions': str(self.home / PROFILES[agent]['instructions']) if PROFILES[agent]['instructions'] else None, 'prefer_copy': prefer_copy} for agent in agents})
        self.component_configs(names, agents)
        database = self.adoptable_database(names)
        if database:
            self.state['databases'].append({'path': database, 'origin': 'adopted', 'state': 'unverified', 'note': 'Pre-existing config; no data accessed.'})
        if 'BAIT' in names:
            for target in self.bait_knowledge_targets():
                attempt(self.register_link, target, self.location('BAIT') / 'knowledge', 'BAIT', prefer_copy=prefer_copy)
        for name in names:
            path = self.location(name)
            if (path / '.git').exists():
                self.state['components'][name]['version_hook'] = enable_hook(path, apply=True)
        self.notices.extend(preserved)
        self.state['enabled'] = True
        self.state['history'].append({'operation': 'install', 'at': stamp(), 'components': names,
                                      **({'skipped': skipped} if skipped else {}),
                                      **({'preserved': preserved} if preserved else {})})
        self.save()
        return self.state

    def config_changes(self, names, agents):
        """Component config files (~/.<pack>/config.json) that install would write, with content."""
        changes = []
        for name in names:
            if name not in COMPONENT_CONFIGS:
                continue
            canonical, legacy, key = COMPONENT_CONFIGS[name]
            merged = {}
            for directory in dict.fromkeys([legacy, canonical]):
                path = self.home / directory / 'config.json'
                if path.exists():
                    merged.update(read_json(path))
            merged.update({key: str(self.location(name)), 'skills_synced_to': list(dict.fromkeys(merged.get('skills_synced_to', []) + ['~/' + target.relative_to(self.home).as_posix() for target in self.skill_targets(agents)]))})
            content = json.dumps(merged, indent=2) + '\n'
            for directory in dict.fromkeys([canonical, legacy]):
                path = self.home / directory / 'config.json'
                if not path.exists() or path.read_text(encoding='utf-8') != content:
                    changes.append((name, path, content))
        return changes

    def component_configs(self, names, agents):
        for _, path, content in self.config_changes(names, agents):
            prior = fingerprint(path)
            backup = self.backup(path)
            self.state.setdefault('config_resources', []).append({'path': str(path), 'origin': 'adopted' if prior else 'created', 'previous': prior, 'backup': backup, 'installed': {'kind': 'file', 'sha256': hashlib.sha256(content.encode()).hexdigest()}, 'uninstall': 'retained component configuration'})
            path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(path, content)

    def bait_knowledge_targets(self):
        return [self.home / directory / 'knowledge' for directory in ['.claude', '.agents', '.codex']]

    def adoptable_database(self, names):
        bait_config = self.home / '.bait/config.json'
        if 'BAIT' not in names or not bait_config.exists():
            return None
        database = read_json(bait_config).get('bes_db_path')
        if database and not any(d['path'] == database for d in self.state['databases']):
            return database
        return None

    def set_consent(self, allowed):
        self.state['consent']['r_packages'] = allowed
        self.state['consent']['recorded_at'] = stamp()
        self.save()

    def incoming(self, path, upstream):
        """Commits and hook/skill files an update would bring in, for the user to review first."""
        commits = git(path, 'log', '--oneline', '--no-decorate', f'HEAD..{upstream}')
        files = git(path, 'diff', '--name-only', f'HEAD...{upstream}')
        sensitive = [f for f in files.splitlines() if f.startswith(('.githooks/', 'scripts/')) or '/SKILL.md' in f or f.startswith('skills/')]
        return {'commits': commits.splitlines(), 'hook_skill_script_changes': sensitive}

    def update(self, apply=False, fetch=False):
        """Preview (default), preview with --fetch to list incoming commits, or apply."""
        if not self.state.get('enabled', True):
            # After uninstall, components and agent profiles stay in the audit registry; an
            # update must not quietly re-register them. Install again to re-enable.
            return [{'status': 'disabled', 'note': 'Fiskwise is uninstalled; run install to register it again. Nothing changed.'}]
        results = []
        # Components no longer in packages.json (renamed, retired, planned again) are reported,
        # not allowed to abort the whole update.
        unknown = {name for name in self.state['components']
                   if name != 'fiskwise' and (name not in self.inventory
                                              or self.inventory[name].get('kind') != 'knowledge'
                                              or self.inventory[name].get('status') != 'available')}
        for name in sorted(unknown):
            results.append({'component': name, 'status': 'unknown-component-skipped',
                            'note': 'Not an available pack in packages.json; checkout and registrations left unchanged.'})
        # An internal component whose checkout is absent is skipped silently.
        absent = {name for name, p in self.state['components'].items()
                  if self.internal(name) and not Path(p['path']).exists()}
        known = [n for n in self.state['components'] if n not in unknown and n != 'fiskwise']
        for name in self.ordered(include=known):
            if name not in self.state['components'] or name in absent:
                continue
            p = self.state['components'][name]
            path = Path(p['path'])
            item = {'component': name, 'path': str(path), 'status': 'unavailable'}
            results.append(item)
            if not (path / '.git').exists():
                continue
            if git(path, 'status', '--porcelain'):
                item['status'] = 'local-changes-preserved'
                continue
            branch = subprocess.run(['git', '-C', str(path), 'symbolic-ref', '-q', '--short', 'HEAD'], capture_output=True, text=True)
            if p.get('pinned') or branch.returncode != 0:
                item['status'] = 'pinned-preserved'
                continue
            if not apply and not fetch:
                item['status'] = 'eligible; run the preview with --fetch to list incoming commits'
                continue
            try:
                # Refresh the configured upstream, preserving the current branch/ref.
                git(path, 'fetch', '--quiet', timeout=GIT_TIMEOUT)
                upstream = git(path, 'rev-parse', '--abbrev-ref', '@{upstream}')
                ahead, behind = map(int, git(path, 'rev-list', '--left-right', '--count', f'HEAD...{upstream}').split())
                if ahead:
                    item['status'] = 'ahead-or-diverged-preserved'
                    continue
                if behind:
                    item.update(self.incoming(path, upstream))
                if not apply:
                    item['status'] = f'{behind} incoming commit(s); review before --apply' if behind else 'current'
                    continue
                if behind:
                    git(path, 'merge', '--ff-only', upstream)
                item['status'] = 'updated' if behind else 'current'
                p.update(pack_version(path))
                p['version_hook'] = enable_hook(path, apply=True)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                item['status'] = 'remote-check-unavailable'
        if apply:
            # Reconcile desired skills, including skills introduced since installation.
            owners = [n for n in self.state['components'] if n not in unknown]
            sources = self.sources(owners)
            parents = {parent: self.state['agents'][agent].get('prefer_copy', False)
                       for agent in self.state.get('agents', {}) if agent in PROFILES
                       for parent in self.skill_targets([agent])}
            # Older registries may lack agent profiles. Recover only known skill roots.
            for reg in self.state['registrations']:
                target = Path(reg['path'])
                if reg['kind'] == 'skill' and target.parent.name == 'skills' and registration_allowed(self.home, target, 'skill', reg['owner']):
                    parents.setdefault(target.parent, reg.get('installed', {}).get('kind') == 'directory')
            desired = set()
            for skill, (owner, source) in sources.items():
                for parent, prefer_copy in parents.items():
                    target = parent / skill
                    desired.add(str(target))
                    existing = next((r for r in self.state['registrations'] if r['path'] == str(target)), None)
                    # Updates must not adopt unrelated files that appeared after setup.
                    if not existing and fingerprint(target) is not None:
                        results.append({'status': 'unmanaged-registration-preserved', 'path': str(target)})
                        continue
                    try:
                        self.register_link(target, source, owner, update=True, prefer_copy=prefer_copy)
                    except ValueError as error:
                        results.append({'status': 'modified-registration-preserved', 'detail': str(error)})
            for reg in list(self.state['registrations']):
                if reg['kind'] != 'skill' or reg['path'] in desired or reg['owner'] in absent | unknown:
                    continue
                target = Path(reg['path'])
                # Legacy BAIT auxiliary copies must refresh too. Keep retired skills
                # recorded for reversible uninstall, and make retirement visible.
                if reg['owner'] == 'BAIT' and target.name == 'knowledge' and target.parent.name != 'skills':
                    source = self.location('BAIT') / 'knowledge'
                    if source.is_dir():
                        try:
                            self.register_link(target, source, 'BAIT', update=True)
                        except ValueError as error:
                            results.append({'status': 'modified-registration-preserved', 'detail': str(error)})
                else:
                    results.append({'status': 'retired-registration-retained', 'path': reg['path'],
                                    'note': 'Review or uninstall this retired skill; it is no longer supplied by the pack.'})
            for reg in [r for r in list(self.state['registrations']) if r['kind'] == 'block']:
                try:
                    self.register_block(reg['path'])
                except ValueError as error:
                    results.append({'status': 'modified-instructions-preserved', 'detail': str(error)})
            self.state['history'].append({'operation': 'update', 'at': stamp(), 'results': results})
            self.save()
        return results

    def removal_plan(self, include_adopted=False):
        items, preserved = [], []
        for reg in self.state['registrations']:
            path = Path(reg['path'])
            # Only exact recorded entries inside supported user agent locations are eligible.
            allowed = registration_allowed(self.home, path, reg['kind'], reg['owner'])
            previous = reg.get('backup')
            if allowed and reg['kind'] != 'block' and reg.get('previous'):
                backup = Path(previous) if previous else None
                if not backup or not backup.absolute().is_relative_to(self.state_dir / 'backups') or fingerprint(backup) != reg['previous']:
                    preserved.append({'path': str(path), 'reason': 'prior registration backup missing or changed'})
                    continue
            if not allowed:
                preserved.append({'path': str(path), 'reason': 'outside registered agent roots'})
                continue
            current = digest(block(path.read_text(encoding='utf-8'))) if reg['kind'] == 'block' and path.exists() else fingerprint(path)
            if current != reg['installed']:
                preserved.append({'path': str(path), 'reason': 'modified or missing'})
            elif reg['origin'] == 'adopted' and not include_adopted:
                preserved.append({'path': str(path), 'reason': 'pre-existing/adopted'})
            else:
                items.append(dict(reg))
        plan = {'remove': items, 'preserve': preserved, 'database': 'retained; separate confirmation required', 'retained': ['component configs and their backups', 'repositories and version-hook configuration', 'R, Quarto, R packages, research projects', 'registry audit trail']}
        plan['confirmation'] = digest(plan)[:16]
        return plan

    def uninstall(self, confirmation, include_adopted=False):
        plan = self.removal_plan(include_adopted)
        if not confirmation or confirmation != plan['confirmation']:
            raise ValueError('No matching confirmation. Show the current preview and obtain user approval first.')
        for reg in plan['remove']:
            path = Path(reg['path'])
            if reg['kind'] == 'block':
                path.write_text(replace_block(path.read_text(encoding='utf-8'), reg['previous']), encoding='utf-8')
            else:
                self.backup(path)
                if path.is_symlink() or path.is_file():
                    path.unlink()
                else:
                    shutil.rmtree(path)
                previous = reg.get('backup')
                if previous and (Path(previous).exists() or Path(previous).is_symlink()):
                    backup = Path(previous)
                    if backup.is_symlink():
                        path.symlink_to(backup.readlink(), target_is_directory=True)
                    elif backup.is_dir():
                        shutil.copytree(backup, path, symlinks=True)
                    else:
                        shutil.copy2(backup, path)
            self.state['registrations'].remove(reg)
            self.save()
        self.state['enabled'] = False
        self.state['history'].append({'operation': 'uninstall', 'at': stamp(), 'removed': [r['path'] for r in plan['remove']]})
        self.save()
        return plan

    def database_begin(self, path):
        original = Path(path).expanduser()
        if not original.is_absolute() or original.is_symlink():
            raise ValueError('Creation needs an absolute non-symlink path.')
        path = original.resolve()
        if path.exists() or path == path.parent or path.suffix != '.duckdb':
            raise ValueError('Creation provenance requires an absent, explicit .duckdb file path.')
        token = uuid.uuid4().hex
        self.state['databases'].append({'path': str(path), 'origin': 'fiskwise', 'state': 'pending',
                                        'absent_before': True, 'token': token, 'started_at': stamp()})
        self.save()
        return token

    def database_complete(self, token, verified=False):
        record = next((d for d in self.state['databases'] if d.get('token') == token and d['state'] == 'pending'), None)
        if not record or not verified or not Path(record['path']).is_file():
            raise ValueError('Require the original creation token, completed file, and successful BAIT verification.')
        info = Path(record['path']).stat()
        record.update(state='verified', verified_at=stamp(), device=info.st_dev, inode=info.st_ino)
        self.save()

    def database_plan(self, path):
        original = Path(path).expanduser()
        if original.is_symlink():
            raise ValueError('Symlink database paths are preserved.')
        path = original.resolve()
        record = next((d for d in self.state['databases'] if d['path'] == str(path)), None)
        if not record or record.get('origin') != 'fiskwise' or not record.get('absent_before') or record.get('state') != 'verified':
            raise ValueError('Database is pre-existing, unverified, or has unknown provenance; retain it.')
        if not path.is_file() or path.is_symlink():
            raise ValueError('Database missing or replaced by a symlink; preserve for review.')
        stat = path.stat()
        if (record.get('device'), record.get('inode')) != (stat.st_dev, stat.st_ino):
            raise ValueError('Database identity changed since verified creation; preserve for BAIT review.')
        plan = {'path': str(path), 'size_bytes': stat.st_size, 'mtime_ns': stat.st_mtime_ns,
                'device': stat.st_dev, 'inode': stat.st_ino, 'method': 'recoverable removal'}
        plan['confirmation'] = digest(plan)[:16]
        return plan

    @staticmethod
    def database_closed(path):
        if Path(str(path) + '.wal').exists():
            return False
        if os.name == 'nt':
            code = '$f=[IO.File]::Open($env:FISKWISE_DB_TARGET,"Open","Read","None");$f.Dispose()'
            result = subprocess.run(['powershell', '-NoProfile', '-Command', code], env=dict(os.environ, FISKWISE_DB_TARGET=str(path)), capture_output=True)
            return result.returncode == 0
        lsof = shutil.which('lsof')
        if not lsof:
            return False  # Cannot prove closure; do not guess.
        result = subprocess.run([lsof, '-t', '--', str(path)], capture_output=True, text=True)
        return result.returncode == 1 and not result.stdout.strip()

    def database_remove(self, path, confirmation, quarantine=None):
        plan = self.database_plan(path)
        if confirmation != plan['confirmation']:
            raise ValueError('Separate current database confirmation is required.')
        path = Path(plan['path'])
        if not self.database_closed(path):
            raise ValueError('Database may be open, has a WAL, or closure cannot be verified; no removal.')
        if quarantine:
            destination = Path(quarantine).expanduser().resolve()
            destination.mkdir(parents=True, exist_ok=True)
            if destination.stat().st_dev != path.stat().st_dev:
                raise ValueError('Quarantine must be on the same filesystem.')
        elif sys.platform == 'darwin':
            destination = self.home / '.Trash'
            destination.mkdir(exist_ok=True)
            if destination.stat().st_dev != path.stat().st_dev:
                # os.replace cannot move across filesystems, and a copy would not be a recoverable move.
                raise ValueError('The database is on another volume than ~/.Trash; offer an explicitly selected quarantine folder on the same volume.')
        elif os.name == 'nt':
            code = 'Add-Type -AssemblyName Microsoft.VisualBasic;[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile($env:FISKWISE_DB_TARGET,"OnlyErrorDialogs","SendToRecycleBin")'
            subprocess.run(['powershell', '-NoProfile', '-Command', code], env=dict(os.environ, FISKWISE_DB_TARGET=str(path)), check=True)
            destination = None
        else:
            raise ValueError('OS Trash is unavailable here; offer an explicitly selected same-filesystem quarantine.')
        if destination:
            target = destination / (path.name + '.' + uuid.uuid4().hex[:8])
            os.replace(path, target)
            result = str(target)
        else:
            result = 'Windows Recycle Bin'
        record = next(d for d in self.state['databases'] if d['path'] == str(path))
        record.update(state='removed', removal_destination=result, removed_at=stamp())
        self.save()
        return {'removed': str(path), 'recoverable_at': result, 'associated_files': 'retained; not implicitly selected'}
