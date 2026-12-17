"""Validate a fork build and stage only its versioned ZIP and feed entry."""

import argparse
import json
import re
import shutil
import time
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


FEED = Path('repo.json')
FORK = 'https://github.com/nativepapaya/WrathCombo'


def version(text):
    if not re.fullmatch(r'(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){3}', text, re.ASCII):
        raise ValueError(f'Invalid assembly version: {text}')
    parts = tuple(map(int, text.split('.')))
    if max(parts) > 65534:
        raise ValueError(f'Assembly version out of range: {text}')
    return parts


def validate(archive, release, source, current):
    if not re.fullmatch('[0-9a-f]{40}', source):
        raise ValueError('Missing or invalid source commit')
    with ZipFile(archive) as plugin:
        seen = set()
        for name in plugin.namelist():
            path = PurePosixPath(name)
            if (path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name
                    or name.casefold() in seen):
                raise ValueError(f'Unsafe ZIP path: {name}')
            seen.add(name.casefold())
        for name in ('WrathCombo.dll', 'WrathCombo.API.dll', 'ECommons.dll', 'PunishLib.dll'):
            if not plugin.getinfo(name).file_size:
                raise ValueError(f'Empty dependency: {name}')
        if plugin.testzip() is not None:
            raise ValueError('Corrupt plugin archive')
        manifest = json.loads(plugin.read('WrathCombo.json'))
        sources = plugin.read('licenses/Sources.txt').decode('utf-8').splitlines()
        if f'{FORK}/tree/{source}' not in sources:
            raise ValueError('Archive does not identify the expected fork commit')
    if (manifest['InternalName'] != 'WrathCombo' or manifest['Name'] != current['Name']
            or manifest['RepoUrl'] != FORK or manifest['AssemblyVersion'] != release
            or manifest.get('WorkingPluginId')):
        raise ValueError('Archive identity or version does not match the fork')
    api = manifest['DalamudApiLevel']
    if not isinstance(api, int) or api < current['DalamudApiLevel']:
        raise ValueError('Invalid or older Dalamud API level')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('release')
    parser.add_argument('source')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()

    plugins = json.loads(FEED.read_bytes())
    current, = (entry for entry in plugins if entry['InternalName'] == 'WrathCombo')
    previous = version(current['AssemblyVersion'])
    upcoming = version(args.release)
    if upcoming < previous or (upcoming == previous and not args.check):
        raise ValueError('Refusing to downgrade or replace an existing release')
    manifest = validate(args.archive, args.release, args.source, current)
    if args.check:
        print(f'Validated Wrath Combo {args.release} from {args.source}')
        return

    filename = f'WrathCombo-{args.release}.zip'
    url = current['DownloadLinkInstall'].rsplit('/', 1)[0] + '/' + filename
    upstream = (*upcoming[:3], upcoming[3] // 100)
    if upstream == (*previous[:3], previous[3] // 100):
        changelog = manifest['Changelog']
    else:
        changelog = f"Updated to Wrath Combo {'.'.join(map(str, upstream))} with level 70, 80 and 90 openers."
    current.update(AssemblyVersion=args.release, DalamudApiLevel=manifest['DalamudApiLevel'],
                   DownloadLinkInstall=url, DownloadLinkUpdate=url,
                   LastUpdate=int(time.time()), Changelog=changelog)
    with args.archive.open('rb') as src, open(filename, 'xb') as dst:
        shutil.copyfileobj(src, dst)
    FEED.write_text(json.dumps(plugins, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Staged {filename} alongside {len(plugins) - 1} other plugins')


if __name__ == '__main__':
    main()
