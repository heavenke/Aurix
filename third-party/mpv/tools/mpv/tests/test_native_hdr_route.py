"""Exercise the production bridge's HDR route guards without an Android device or core rebuild."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]


class NativeHdrRouteTest(unittest.TestCase):
    def test_only_verified_non_dolby_pq_or_hlg_surface_can_take_native_hdr(self):
        compiler = shutil.which('cc') or shutil.which('gcc') or shutil.which('clang')
        if not compiler:
            self.skipTest('Host C compiler not available')
        bridge = ROOT / 'app/src/main/cpp/mpv_jni.c'
        if not bridge.is_file():
            self.skipTest('Application JNI bridge is not part of the separate core source bundle')
        source = bridge.read_text(encoding='utf-8')
        capabilities = source[source.index('static int bridge_output_capabilities('):
                              source.index('static jint output_capabilities(')]
        guards = source[source.index('static int dolby_route_metadata_valid('):
                        source.index('static jint complete_dolby_route(')]
        harness = '#include <assert.h>\n#include <stdio.h>\n' + capabilities + guards + r'''
int main(void) {
    assert(dolby_route_metadata_valid(6,0,0,1,1)); /* PQ */
    assert(dolby_route_metadata_valid(6,0,0,2,1)); /* HLG */
    assert(!dolby_route_metadata_valid(6,0,0,0,1)); /* SDR/unknown */
    assert(!dolby_route_metadata_valid(6,0,0,3,1)); /* unrecognized transfer */
    assert(!dolby_route_metadata_valid(6,0,0,1,0)); /* TextureView is not an HDR Surface */
    for (int profile=1;profile<=9;profile++)
        assert(!dolby_route_metadata_valid(6,profile,0,1,1));
    assert(!dolby_route_metadata_valid(6,0,1,1,1)); /* hidden enhancement layer */
    assert(!dolby_route_metadata_valid(6,7,1,1,1)); /* P7 does not silently become HDR10 */
    assert(dolby_route_metadata_valid(1,5,0,1,1)); /* existing native DV remains available */
    assert(dolby_route_metadata_valid(1,8,0,1,1));
    assert(!dolby_route_metadata_valid(1,7,1,1,1));
    assert(dolby_route_metadata_valid(4,0,0,1,0)); /* GPU SDR mapping still supports texture */
    assert(!(bridge_output_capabilities(0,0)&256));
    assert(!(bridge_output_capabilities(1,1)&256));
    assert(bridge_output_capabilities(4,0)&256);
    assert(!(bridge_output_capabilities(4,0)&128));
    assert(bridge_output_capabilities(61,1)==(61|64|128|256));
    assert(bridge_output_capabilities(63,0)==(63|64|256));
    puts("native HDR guards and capability ownership passed");
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            c = Path(directory) / 'native_hdr_route.c'
            binary = Path(directory) / 'native_hdr_route.exe'
            c.write_text(harness, encoding='utf-8')
            built = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', str(c), '-o', str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(0, built.returncode, built.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn('passed', result.stdout)


if __name__ == '__main__':
    unittest.main()
