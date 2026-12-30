import subprocess
import unittest


class Policy(unittest.TestCase):
    def test_push_replaces_private_direct(self):
        for network, expected in [('172.30.77.64', 'vpn'), ('172.30.77.80', 'direct')]:
            rules = subprocess.check_output(['./policy', network, '255.255.255.240', 'up'], text=True)
            self.assertEqual(rules.splitlines()[0], network + '/28 vpn')
            self.assertEqual(subprocess.check_output(
                ['./policy', network, '255.255.255.240', 'up', '172.30.77.65'], text=True).strip(), expected)

    def test_known_offline_prefix_rejects_without_changing_direct(self):
        command = ['./policy', '172.30.77.64', '255.255.255.240', 'down']
        rules = subprocess.check_output(command, text=True)
        self.assertEqual(rules.splitlines()[0], '172.30.77.64/28 reject')
        for address, expected in [('172.30.77.65', 'reject'), ('172.30.77.81', 'direct')]:
            result = subprocess.check_output([*command, address], text=True)
            self.assertEqual(result.strip(), expected)

    def test_out_of_lab_push_is_refused(self):
        for network, mask in [('0.0.0.0', '0.0.0.0'), ('172.30.77.64', '255.255.255.0'),
                              ('-', '-'), ('172.30.77.0', '255.255.255.240')]:
            result = subprocess.run(['./policy', network, mask, 'up'], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
