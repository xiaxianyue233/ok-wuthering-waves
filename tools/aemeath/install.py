"""Deploy the v3.8.9 Aemeath changes into a closed Windows OK-WW installation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from shutil import copy2
import subprocess
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

from rotations import (apply_aemeath_guide, confirm_workshop_handoffs, ensure_qingxiao_opener_airborne,
                       finish_mornye_workshop_handoffs,
                       hand_off_mornye_without_full_concerto,
                       keep_qingxiao_echo_relay_moving, optimize_aemeath_heavy,
                       optimize_aemeath_lib2_cast, optimize_aemeath_lib2_icon,
                       optimize_aemeath_lib2_readiness, optimize_aemeath_team, optimize_attack_switch,
                       optimize_axis_handoffs, optimize_combo_handoffs,
                       optimize_hiyuki_team, optimize_index_switch, optimize_named_switch,
                       optimize_script, optimize_switches, recover_aemeath_mornye_handoff,
                       recover_mornye_airborne_handoff,
                       recover_qingxiao_held_entry, recover_qingxiao_opener_heavy,
                       recover_qingxiao_opening_z2, stabilize_aemeath_lib2_highlight,
                       optimize_yangyang_resource_windows, preserve_yangyang_yanlan_window,
                       retain_yangyang_liuxiang_drain,
                       use_builtin_on_qingxiao_failure)


TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
BACKEND_PREFIX = 'ok/device/interaction_methods/'
TITLE = "'gui_title': 'Aemeath 助手'"


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def normalized_hash(data):
    return sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def read_snapshot(local_source):
    snapshot = load_json(TOOLS / 'workshop-snapshot.json')
    base = f'https://raw.githubusercontent.com/GodRaymond233/xjtu-ww/{snapshot["commit"]}/workshop_bundle/'

    def load(item):
        name, expected = item
        if local_source is not None:
            data = (local_source / name).read_bytes()
        else:
            request = Request(base + quote(name), headers={'User-Agent': 'Aemeath-Workshop-Setup'})
            with urlopen(request, timeout=20) as response:
                data = response.read(2_000_000)
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'Workshop file SHA-256 mismatch: {name}')
        return name, data

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(load, snapshot['files'].items()))


def patch_archive(name, content):
    with ZipFile(BytesIO(content)) as source:
        metadata = {item.filename: item for item in source.infolist()}
        files = {name: source.read(item) for name, item in metadata.items()}
    edits = {}
    for filename, data in files.items():
        if not filename.endswith('.py'):
            continue
        original = data.decode('utf-8-sig').replace('\r\n', '\n')
        previous = optimize_script(name, filename, original)
        previous_switches = optimize_index_switch(optimize_switches(previous))
        previous_handoffs = optimize_named_switch(name, optimize_hiyuki_team(name, filename, previous_switches))
        previous_attacks = optimize_attack_switch(previous_handoffs)
        previous_alm = optimize_aemeath_team(name, filename, previous_attacks)
        previous_heavy = optimize_aemeath_heavy(name, filename, previous_alm)
        previous_icon = optimize_aemeath_lib2_icon(name, filename, previous_heavy)
        previous_cast = optimize_aemeath_lib2_cast(name, filename, previous_icon)
        previous_ready = optimize_aemeath_lib2_readiness(name, filename, previous_cast)
        previous_guide = apply_aemeath_guide(name, filename, previous_ready)
        previous_highlight = stabilize_aemeath_lib2_highlight(name, filename, previous_guide)
        previous_axis = optimize_axis_handoffs(name, previous_highlight)
        previous_combo = optimize_combo_handoffs(name, filename, previous_axis)
        previous_airborne = ensure_qingxiao_opener_airborne(name, filename, previous_combo)
        previous_recovery = use_builtin_on_qingxiao_failure(name, filename, previous_airborne)
        previous_opener = recover_qingxiao_opener_heavy(name, filename, previous_recovery)
        previous_entry = recover_qingxiao_held_entry(name, filename, previous_opener)
        previous_mornye = recover_mornye_airborne_handoff(name, filename, previous_entry)
        previous_relay = keep_qingxiao_echo_relay_moving(name, filename, previous_mornye)
        previous_concerto = hand_off_mornye_without_full_concerto(name, filename, previous_relay)
        previous_workshop = confirm_workshop_handoffs(name, filename, previous_concerto)
        previous_resources = optimize_yangyang_resource_windows(name, filename, previous_workshop)
        previous_drain = retain_yangyang_liuxiang_drain(name, filename, previous_resources)
        previous_yanlan = preserve_yangyang_yanlan_window(name, filename, previous_drain)
        previous_alm_handoff = recover_aemeath_mornye_handoff(name, filename, previous_yanlan)
        previous_mornye_review = finish_mornye_workshop_handoffs(name, filename, previous_alm_handoff)
        patched = recover_qingxiao_opening_z2(name, filename, previous_mornye_review)
        if patched != original:
            compile(patched, filename, 'exec')
            edits[filename] = ({original, previous, previous_switches, previous_handoffs,
                                previous_attacks, previous_alm, previous_heavy,
                                previous_icon, previous_cast, previous_ready, previous_guide,
                                previous_highlight, previous_axis, previous_combo, previous_airborne,
                                previous_recovery, previous_opener, previous_entry, previous_mornye,
                                previous_relay, previous_concerto, previous_workshop, previous_resources,
                                previous_drain, previous_yanlan, previous_alm_handoff,
                                previous_mornye_review}, patched)
    if not edits:
        return content, edits
    for filename, (_, patched) in edits.items():
        files[filename] = patched.encode('utf-8')
    buffer = BytesIO()
    with ZipFile(buffer, 'w', compression=ZIP_DEFLATED) as output:
        for filename, data in files.items():
            output.writestr(metadata[filename], data, compress_type=ZIP_DEFLATED)
    return buffer.getvalue(), edits


def backend_files(working, known_hashes):
    desired = {}
    originals = {}
    for rel in known_hashes:
        if not rel.startswith(BACKEND_PREFIX):
            continue
        content = (working / rel).read_bytes()
        if b'from ok.util.combat_pacing import before_press, tap_duration' in content:
            desired[rel] = content.replace(b'from ok.util.combat_pacing import', b'from src.combat.InputPacing import')
        elif b'from src.combat.InputPacing import before_press, tap_duration' not in content:
            originals[rel] = content
    if not originals:
        return desired
    with TemporaryDirectory(prefix='aemeath-input-') as directory:
        stage = Path(directory)
        for rel, data in originals.items():
            path = stage / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data.replace(b'\r\n', b'\n'))
        for rel in originals:
            subprocess.run(['git', 'apply', f'--include={rel}', str(TOOLS / 'input-backends.patch')],
                           cwd=stage, check=True)
            desired[rel] = (stage / rel).read_bytes()
    return desired


def prepare_app(working):
    known = load_json(TOOLS / 'source-hashes.json')
    upgrades = backend_files(working, known)
    for rel in (TOOLS / 'app-files.txt').read_text(encoding='utf-8').splitlines():
        upgrades[rel] = (REPO / rel).read_bytes()
    for rel, data in upgrades.items():
        path = working / rel
        if path.is_file():
            current = path.read_bytes()
            if normalized_hash(current) not in known[rel] and normalized_hash(current) != normalized_hash(data):
                raise ValueError(f'Conflicting local edit, review before installing: {rel}')
    config = (working / 'config.py').read_bytes()
    if b'version = "v3.8.9"' not in config:
        raise ValueError('Install this patch into an OK-WW v3.8.9 working directory.')
    previous_title = b"'gui_title': 'OK-WW'"
    if previous_title in config:
        upgrades['config.py'] = config.replace(previous_title, TITLE.encode('utf-8'), 1)
    for filename in ('manifest.json', 'workshop_entry.py'):
        rel = f'ok_import/local_workshop_entry/{filename}'
        data = (TOOLS / 'workshop_entry' / filename).read_bytes()
        if (working / rel).is_file() and normalized_hash((working / rel).read_bytes()) != normalized_hash(data):
            raise ValueError(f'Conflicting local workshop entry: {rel}')
        upgrades[rel] = data
    return upgrades


def prepare_workshop(working, source, app_upgrades):
    bundle = read_snapshot(source)
    catalog = json.loads(bundle['teams.json'])
    assert catalog['totalTeams'] == 54 and catalog['totalCodes'] == 82
    upgrades = {f'workshop_bundle/{name}': data for name, data in bundle.items()}
    optimized = 0
    patched_by_source = {}
    local_teams = working / "configs" / "custom_teams"
    for team in catalog['teams']:
        for item in team['codes']:
            name = item['filename']
            rel = f'workshop_bundle/codes/{name}'
            patched, edits = patch_archive(name, upgrades[rel])
            upgrades[rel] = patched
            if edits:
                optimized += 1
                item['sha256'] = sha256(patched).hexdigest()
                item['size'] = len(patched)
                item['sizeFormatted'] = f'{len(patched) / 1024:.1f} KB'
                for filename, (previous_sources, changed) in edits.items():
                    for previous in previous_sources:
                        patched_by_source[(filename, previous)] = changed
                        prior_patch = previous.replace("from src.combat.InputPacing import",
                                                       "from ok.util.combat_pacing import")
                        patched_by_source[(filename, prior_patch)] = changed
        preferred = max(team['codes'], key=lambda item: (int(item.get('timestamp') or 0), item['filename']))
        with ZipFile(BytesIO(upgrades[f'workshop_bundle/codes/{preferred["filename"]}'])) as archive:
            members = sorted((Path(item).stem for item in archive.namelist() if item.endswith('.py')), key=str.casefold)
            assert len(members) == 3 and all(member.isidentifier() for member in members)
            key = '__'.join(members)
            if (local_teams / key).exists():
                continue
            prefix = f'configs/custom_teams/{key}'
            manifest = json.loads(archive.read('team.json'))
            manifest['code_mode'] = 'builtin'
            upgrades[f'{prefix}/team.json'] = json.dumps(manifest, indent=2, ensure_ascii=False).encode('utf-8')
            for member in members:
                builtin_path = f'src/char/{member}.py'
                upgrades[f'{prefix}/{member}.py'] = app_upgrades.get(builtin_path) or (working / builtin_path).read_bytes()
                upgrades[f'{prefix}/{member}.import.py'] = archive.read(f'{member}.py')
    print(f'Prepared {optimized} adapted workshop archives.')
    # Update pre-imported or active copies only when their source exactly matches a snapshot version.
    if local_teams.is_dir():
        for folder in local_teams.iterdir():
            if not folder.is_dir():
                continue
            for path in folder.glob('*.py'):
                filename = path.name.replace('.import.py', '.py')
                updated = patched_by_source.get((filename, path.read_text(encoding='utf-8-sig')))
                if updated is not None:
                    upgrades[path.relative_to(working).as_posix()] = updated.encode('utf-8')
    add_handoff_archives(catalog, upgrades)
    return upgrades


def add_handoff_archives(catalog, upgrades):
    hashes = load_json(TOOLS / 'workshop-additions.json')
    teams = {team['team']: team for team in catalog['teams']}
    for filename, expected_hash in hashes.items():
        archive_file = TOOLS / filename
        data = archive_file.read_bytes()
        if sha256(data).hexdigest() != expected_hash:
            raise ValueError(f'Workshop file SHA-256 mismatch: {filename}')
        with ZipFile(BytesIO(data)) as archive:
            manifest = json.loads(archive.read('team.json'))
        team = teams[manifest['team']]
        team['codes'].append({
            **manifest,
            'filename': filename,
            'sha256': expected_hash,
            'members': team['members'],
            'size': len(data),
            'sizeFormatted': f'{len(data) / 1024:.1f} KB',
            'timestamp': max(int(code.get('timestamp') or 0) for code in team['codes']) + 1,
        })
        team['totalCodes'] = len(team['codes'])
        catalog['totalCodes'] += 1
        upgrades[f'workshop_bundle/codes/{filename}'] = data
    upgrades['workshop_bundle/teams.json'] = json.dumps(catalog, ensure_ascii=False, indent=2).encode('utf-8')


def install_files(working, upgrades):
    upgrades = {rel: data for rel, data in upgrades.items()
                if not (working / rel).is_file() or (working / rel).read_bytes() != data}
    if not upgrades:
        print('All files are current.')
        return
    backup = Path(mkdtemp(prefix='aemeath-backup-', dir=working.parent))
    new_files = []
    for rel in upgrades:
        path = working / rel
        if path.is_file():
            target = backup / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(path, target)
        else:
            new_files.append(rel)
    (backup / 'added-files.json').write_text(json.dumps(new_files, ensure_ascii=False, indent=2), encoding='utf-8')
    written = []
    try:
        for rel, data in upgrades.items():
            path = working / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            stage = path.with_name(path.name + '.aemeath-tmp')
            try:
                stage.write_bytes(data)
                os.replace(stage, path)
            finally:
                stage.unlink(missing_ok=True)
            written.append(rel)
    except BaseException:
        for rel in reversed(written):
            if rel in new_files:
                (working / rel).unlink(missing_ok=True)
            else:
                copy2(backup / rel, working / rel)
        raise
    print(f'Updated {len(upgrades)} files. Backup: {backup}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--working', type=Path, required=True)
    parser.add_argument('--bundle-source', type=Path, help='Use a local copy of the original v1.3.0 workshop_bundle.')
    parser.add_argument('--app-only', action='store_true', help='Install application changes without syncing workshop archives.')
    args = parser.parse_args()
    target = args.working.resolve(strict=True)
    upgrades = prepare_app(target)
    if not args.app_only:
        upgrades.update(prepare_workshop(target, args.bundle_source, upgrades))
    install_files(target, upgrades)


if __name__ == '__main__':
    main()
