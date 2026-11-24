import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from batch_documents import Device, collect_images, keep_awake, sample_images


class BatchDocumentsTests(unittest.TestCase):
    def test_screen_awake_setting_is_restored_after_failure(self):
        device = object.__new__(Device)
        with patch.object(device, 'run', side_effect=[b'0\n', b'', b'']) as run:
            with self.assertRaises(ValueError):
                with keep_awake(device):
                    raise ValueError('interrupted')
            self.assertEqual(run.call_args.args, ('shell', 'settings', 'put', 'global', 'stay_on_while_plugged_in', '0'))

    def test_recursive_inventory_and_folder_sampling(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ["a/one.jpg", "a/two.png", "b/nested/photo.HEIC", "b/notes.json", "c/report.v1.jpeg"]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"example")
            files = collect_images(root)
            self.assertEqual(len(files), 4)
            self.assertEqual([p.relative_to(root).as_posix() for p in sample_images(files, root, 3)],
                             ["a/one.jpg", "b/nested/photo.HEIC", "c/report.v1.jpeg"])

    def test_binary_upload_verifies_device_hash(self):
        import base64
        import hashlib
        device = object.__new__(Device)
        data = b"image\x1a\x00\r\n\xff"
        digest = hashlib.sha256(data).hexdigest().encode() + b"  file.jpg\n"
        with patch.object(device, "run", side_effect=[b"", digest]) as run:
            device.put("cache/dev-document-batch/run/in/file.jpg", data)
            self.assertEqual(base64.b64decode(run.call_args_list[0].kwargs["data"]), data)
        with patch.object(device, "run", side_effect=[b"", b"wrong file.jpg"]):
            with self.assertRaises(RuntimeError):
                device.put("cache/dev-document-batch/run/in/file.jpg", data)


if __name__ == "__main__":
    unittest.main()
