"""Check the native recipe against a read-only FFmpeg source fixture."""
import argparse
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hevc_hdr10plus as patch
from dolby_vision_codec import _replace

SOURCE = None

class Hdr10PlusPatchTests(unittest.TestCase):
    def test_existing_dolby_anchors_stay_idempotent_after_compatibility_patch(self):
        edits = (
            ('    int operating_rate;\n', '    int operating_rate;\n    int aurora_dovi;\n    int aurora_dovi_profile;\n'),
            ('static const AVOption ff_mediacodec_vdec_options[] = {\n',
             'static const AVOption ff_mediacodec_vdec_options[] = {\n    /* existing Dolby options */\n'),
        )
        source = SOURCE
        for before, after in edits: source = _replace(source, before, after, 'existing Dolby fixture')
        patched = patch.patch_source(source)
        for before, after in edits:
            self.assertEqual(_replace(patched, before, after, 'existing Dolby fixture'), patched)
        self.assertEqual(patch.patch_source(patched), patched)

    def test_option_is_default_off_and_patch_is_idempotent(self):
        patched = patch.patch_source(SOURCE)
        self.assertEqual(patch.patch_source(patched), patched)
        self.assertIn('AV_OPT_TYPE_BOOL, {.i64 = 0}', patched)
        self.assertIn('ret >= 0 && avctx->codec_id == AV_CODEC_ID_HEVC && s->aurora_hdr10plus_compat', patched)

    def test_partial_and_duplicated_sources_fail_without_writes(self):
        for value in (SOURCE.replace('    AVPacket buffered_pkt;\n', '', 1),
                      SOURCE.replace('    AVPacket buffered_pkt;\n', '    AVPacket buffered_pkt;\n' * 2, 1),
                      SOURCE.replace('    AVPacket buffered_pkt;\n', '    AVPacket buffered_pkt;\n    int aurora_hdr10plus_compat;\n    AuroraHdr10PlusFilter hdr10plus_filter;\n', 1)):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                decoder = root / 'libavcodec/mediacodecdec.c'
                decoder.parent.mkdir()
                decoder.write_text(value)
                before = decoder.read_bytes()
                with self.assertRaises(RuntimeError): patch.apply_hevc_hdr10plus(root)
                self.assertEqual(decoder.read_bytes(), before)
                self.assertFalse((decoder.parent / 'aurora_hevc_hdr10plus.inc').exists())

    def test_unknown_helper_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            decoder = root / 'libavcodec/mediacodecdec.c'
            decoder.parent.mkdir()
            decoder.write_text(SOURCE)
            helper = decoder.parent / 'aurora_hevc_hdr10plus.inc'
            helper.write_text('unknown local changes')
            with self.assertRaises(RuntimeError): patch.apply_hevc_hdr10plus(root)
            self.assertEqual(decoder.read_text(), SOURCE)
            self.assertEqual(helper.read_text(), 'unknown local changes')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    args, remaining = parser.parse_known_args()
    SOURCE = args.source.read_text(encoding='utf-8')
    unittest.main(argv=[sys.argv[0]] + remaining)
