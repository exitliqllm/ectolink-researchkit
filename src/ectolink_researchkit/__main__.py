"""ResearchKit CLI and bounded CSV comparison."""
import argparse
import csv
import hashlib
import json
from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
import tempfile

from . import __version__

TOOLS = {
    'dataguard': ('dataguard', '0.1.0rc2'),
    'datarecon': ('ectolink_datarecon', '0.1.0rc1'),
    'schemascout': ('ectolink_schemascout', '0.1.0rc1'),
    'releaselineage': ('ectolink_releaselineage', '0.1.0rc3'),
    'sqliteguard': ('ectolink_sqliteguard', '0.1.0rc2'),
    'researchrunner': ('ectolink_researchrunner', '0.1.0rc3'),
}


def doctor():
    packages = {}
    for name, (module, expected) in TOOLS.items():
        distribution = 'ectolink-' + name
        try:
            installed = version(distribution)
        except PackageNotFoundError:
            installed = None
        packages[distribution] = {'expected': expected, 'installed': installed,
                                  'module_available': find_spec(module) is not None}
    compatible = (3, 11) <= sys.version_info[:2] < (3, 14)
    ready = compatible and all(p['expected'] == p['installed'] and p['module_available'] for p in packages.values())
    return {'status': 'READY' if ready else 'NOT_READY', 'python': list(sys.version_info[:3]),
            'packages': packages, 'scope': 'version metadata and module availability; not functional or authenticity verification'}


def compare(source, target, *, keys, metric, scale=0, sample=100):
    # The pinned DataGuard reader enforces regular local files and byte limits.
    from dataguard.audit import MAX_BYTES, inspect_bytes, read_bounded
    from ectolink_datarecon import reconcile
    from ectolink_schemascout import scan, diff

    with tempfile.TemporaryDirectory(prefix='researchkit_') as tmp:
        root = Path(tmp)
        reports = []
        snapshots = []
        paths = []
        for label, original in [('source', source), ('target', target)]:
            data = read_bounded(original, MAX_BYTES)
            structure = inspect_bytes(data, 'csv')
            folder = root / label
            folder.mkdir()
            copied = folder / 'dataset.csv'
            copied.write_bytes(data)
            paths.append(copied)
            reports.append({'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data), 'structure': structure})
            snapshots.append(scan(folder, sample=sample))
        # Exact equality, not only a hash comparison. All checks use the same captured bytes.
        equal = paths[0].read_bytes() == paths[1].read_bytes()
        drift = diff(*snapshots)
        reconciliation = reconcile(*paths, keys=keys, metric=metric, scale=scale)
    match = equal and not any(drift.values()) and reconciliation['status'] == 'PASS'
    return {'schema_version': 'researchkit-compare-1', 'status': 'CHECKS_MATCH' if match else 'DIFFERENCES',
            'source': reports[0], 'target': reports[1], 'bytes_equal': equal,
            'schema': {'sample_limit': sample, 'changed': bool(drift['changed']),
                       'source': snapshots[0]['files']['dataset.csv'], 'target': snapshots[1]['files']['dataset.csv']},
            'reconciliation': reconciliation,
            'scope': 'sequential local captures; observed hashes, sampled schema, selected group counts and sums; no authenticity, rights or analytical certification'}


def output(report):
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog='researchkit', description=__doc__)
    parser.add_argument('--version', action='version', version=__version__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor', help='Check exact installed dependency versions')
    c = sub.add_parser('compare', help='Compare bounded local CSV captures')
    c.add_argument('source', type=Path)
    c.add_argument('target', type=Path)
    c.add_argument('--key', action='append', required=True)
    c.add_argument('--metric', required=True)
    c.add_argument('--scale', type=int, default=0)
    c.add_argument('--sample', type=int, default=100)
    for name in TOOLS:
        sub.add_parser(name, help=f'Forward arguments to {name}')
    # Forward the complete original argument vector, including --help and --.
    if args and args[0] in TOOLS:
        report = doctor()
        if report['status'] != 'READY':
            output(report)
            return 2
        try:
            return subprocess.run([sys.executable, '-I', '-m', TOOLS[args[0]][0], *args[1:]], check=False).returncode
        except OSError:
            output({'status': 'ERROR', 'reason': 'Unable to launch installed tool'})
            return 2
    ns = parser.parse_args(args)
    report = doctor()
    if ns.command == 'doctor' or report['status'] != 'READY':
        output(report)
        return 0 if report['status'] == 'READY' else 2
    try:
        report = compare(ns.source, ns.target, keys=ns.key, metric=ns.metric, scale=ns.scale, sample=ns.sample)
    except (OSError, ValueError, csv.Error, ImportError, RecursionError) as exc:
        output({'status': 'ERROR', 'reason': type(exc).__name__, 'scope': 'comparison incomplete; no pass'})
        return 2
    output(report)
    return 0 if report['status'] == 'CHECKS_MATCH' else 1


if __name__ == '__main__':
    raise SystemExit(main())
