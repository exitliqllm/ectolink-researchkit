import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


def cli(*args):
    return subprocess.run([sys.executable, '-I', '-m', 'ectolink_researchkit', *map(str,args)], capture_output=True, text=True, encoding='utf-8', timeout=30)


class ResearchKitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Path(self.tmp.name) / 'source.csv'
        self.b = Path(self.tmp.name) / 'target.csv'
        self.a.write_bytes(b'region,period,amount\nN,001,12\nN,1,8\n')
        self.b.write_bytes(self.a.read_bytes())

    def compare(self, *args, code=0):
        p = cli('compare', self.a, self.b, '--key', 'region', '--metric', 'amount', *args)
        self.assertEqual(p.returncode, code, p.stderr + p.stdout)
        return json.loads(p.stdout)

    def test_doctor(self):
        p = cli('doctor')
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r['status'], 'READY')
        self.assertEqual(len(r['packages']), 6)
        expected = {'dataguard': '0.1.0rc2', 'datarecon': '0.1.0rc1',
                    'schemascout': '0.1.0rc1', 'releaselineage': '0.1.0rc3',
                    'sqliteguard': '0.1.0rc2', 'researchrunner': '0.1.0rc3'}
        for name, installed in expected.items():
            with self.subTest(name=name):
                pkg = r['packages']['ectolink-' + name]
                self.assertEqual(pkg['installed'], installed)
                self.assertEqual(pkg['expected'], installed)
                self.assertTrue(pkg['module_available'])

    def test_doctor_runtime_gate(self):
        from ectolink_researchkit import __main__ as module
        for minor in (10, 11, 12, 13, 14):
            with self.subTest(minor=minor):
                with patch.object(module.sys, 'version_info', (3, minor, 0)):
                    self.assertEqual(module.doctor()['status'],
                                     'READY' if minor in (11, 12, 13) else 'NOT_READY')

    def test_doctor_mismatched_pin(self):
        from ectolink_researchkit import __main__ as module
        original = module.version
        with patch.object(module, 'version', side_effect=lambda name:
                          '0.0.0' if name == 'ectolink-sqliteguard' else original(name)):
            self.assertEqual(module.doctor()['status'], 'NOT_READY')

    def test_doctor_missing_distribution(self):
        from ectolink_researchkit import __main__ as module
        original = module.version

        def version(name):
            if name == 'ectolink-sqliteguard':
                raise module.PackageNotFoundError(name)
            return original(name)

        with patch.object(module, 'version', side_effect=version):
            report = module.doctor()
        package = report['packages']['ectolink-sqliteguard']
        self.assertIsNone(package['installed'])
        self.assertIs(package['module_available'], True)
        self.assertEqual(report['status'], 'NOT_READY')

    def test_doctor_missing_module(self):
        from ectolink_researchkit import __main__ as module
        original = module.find_spec

        def find_spec(name):
            return None if name == 'ectolink_sqliteguard' else original(name)

        with patch.object(module, 'find_spec', side_effect=find_spec):
            report = module.doctor()
        package = report['packages']['ectolink-sqliteguard']
        self.assertEqual(package['installed'], package['expected'])
        self.assertIs(package['module_available'], False)
        self.assertEqual(report['status'], 'NOT_READY')

    def test_not_ready_blocks_dispatch(self):
        from ectolink_researchkit import __main__ as module
        commands = [
            ['dataguard', '--help'],
            ['compare', str(self.a), str(self.b), '--key', 'region', '--metric', 'amount'],
        ]
        for args in commands:
            with (
                self.subTest(command=args[0]),
                patch.object(module, 'doctor', return_value={'status': 'NOT_READY'}) as doctor,
                patch.object(module.subprocess, 'run') as run,
                patch.object(module, 'compare') as compare,
                patch.object(module, 'output'),
            ):
                self.assertEqual(module.main(args), 2)
                doctor.assert_called_once_with()
                run.assert_not_called()
                compare.assert_not_called()

    def test_six_routes(self):
        for name in ('dataguard','datarecon','schemascout','releaselineage','sqliteguard','researchrunner'):
            with self.subTest(name=name):
                p = cli(name, '--help')
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn('usage:', p.stdout.lower())

    def test_identical_bytes(self):
        r = self.compare()
        self.assertEqual(r['status'], 'CHECKS_MATCH')
        self.assertTrue(r['bytes_equal'])
        self.assertEqual(r['reconciliation']['status'], 'PASS')
        self.assertFalse(r['schema']['changed'])
        self.assertEqual(r['source']['structure']['rows'], 2)

    def test_aggregate_match_does_not_hide_byte_difference(self):
        self.b.write_bytes(b'region,period,amount\nN,001,10\nN,1,10\n')
        r = self.compare(code=1)
        self.assertFalse(r['bytes_equal'])
        self.assertEqual(r['status'], 'DIFFERENCES')
        self.assertEqual(r['reconciliation']['status'], 'PASS')
        self.assertFalse(r['schema']['changed'])

    def test_composite_keys(self):
        self.b.write_bytes(b'region,period,amount\nN,001,10\nN,1,10\n')
        r = self.compare('--key','period',code=1)
        self.assertEqual(r['reconciliation']['difference_count'], 2)
        self.assertEqual([d['key'] for d in r['reconciliation']['differences']], [['N','001'],['N','1']])

    def test_schema_drift(self):
        self.b.write_bytes(b'region,period,amount,unit\nN,001,12,x\nN,1,8,x\n')
        r = self.compare(code=1)
        self.assertTrue(r['schema']['changed'])
        self.assertEqual(r['reconciliation']['status'], 'PASS')

    def test_invalid_csv(self):
        self.b.write_bytes(b'region,period,amount\nN,001\n')
        r = self.compare(code=2)
        self.assertEqual(r['status'], 'ERROR')

    def test_size_limit(self):
        self.b.write_bytes(b'x' * (8*1024*1024+1))
        self.assertEqual(self.compare(code=2)['status'], 'ERROR')

    def test_invalid_sample(self):
        self.assertEqual(self.compare('--sample','0',code=2)['status'], 'ERROR')

    def test_missing_file(self):
        self.b.unlink()
        self.assertEqual(self.compare(code=2)['status'], 'ERROR')

    def test_originals_unchanged(self):
        a,b = self.a.read_bytes(),self.b.read_bytes()
        self.compare()
        self.assertEqual(self.a.read_bytes(),a)
        self.assertEqual(self.b.read_bytes(),b)
        self.assertEqual(set(self.a.parent.iterdir()),{self.a,self.b})

    def test_delegate_exit_code(self):
        p = cli('dataguard','verify',self.a,'--sha256','0'*64,'--bytes',len(self.a.read_bytes()))
        self.assertEqual(p.returncode,1,p.stderr+p.stdout)
        self.assertEqual(json.loads(p.stdout)['status'],'FAIL')

    def test_unknown_tool_refused(self):
        p=cli('os','--help')
        self.assertEqual(p.returncode,2)

if __name__ == '__main__':
    unittest.main()
