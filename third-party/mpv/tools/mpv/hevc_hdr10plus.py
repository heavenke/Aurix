"""Add a default-off, per-decoder HDR10+ metadata compatibility option."""
from pathlib import Path


def patch_source(source: str) -> str:
    edits = (
        ('typedef struct MediaCodecH264DecContext {',
         '#include "aurora_hevc_hdr10plus.inc"\n\ntypedef struct MediaCodecH264DecContext {'),
        ('    AVPacket buffered_pkt;\n',
         '    AVPacket buffered_pkt;\n    int aurora_hdr10plus_compat;\n    AuroraHdr10PlusFilter hdr10plus_filter;\n'),
        ('    av_packet_unref(&s->buffered_pkt);\n\n    return 0;\n}',
         '    av_packet_unref(&s->buffered_pkt);\n    aurora_hdr10plus_filter_close(&s->hdr10plus_filter);\n\n    return 0;\n}'),
        ('        ret = ff_decode_get_packet(avctx, &s->buffered_pkt);\n',
         '        ret = ff_decode_get_packet(avctx, &s->buffered_pkt);\n'
         '        if (ret >= 0 && avctx->codec_id == AV_CODEC_ID_HEVC && s->aurora_hdr10plus_compat)\n'
         '            aurora_hdr10plus_compat_packet(&s->hdr10plus_filter, avctx, s->ctx->codec_name,\n'
         '                                         s->aurora_client, s->aurora_epoch, &s->buffered_pkt);\n'),
        ('    { "delay_flush", "Delay flush until hw output buffers are returned to the decoder",\n',
         '    { "aurora_hdr10plus_compat", "Use HDR10 base when the selected HEVC hardware component lacks HDR10+",\n'
         '      OFFSET(aurora_hdr10plus_compat), AV_OPT_TYPE_BOOL, {.i64 = 0}, 0, 1, VD },\n'
         '    { "delay_flush", "Delay flush until hw output buffers are returned to the decoder",\n'),
    )
    complete = [source.count(after) == 1 for _, after in edits]
    if all(complete):
        for before, _ in edits:
            expected = 1 + sum(new.count(before) - old.count(before) for old, new in edits)
            if source.count(before) != expected:
                raise RuntimeError('Altered HDR10+ decoder patch')
        return source
    if any(complete):
        raise RuntimeError('Partially applied HDR10+ decoder patch')
    for before, _ in edits:
        if source.count(before) != 1:
            raise RuntimeError('Unexpected HDR10+ decoder source anchor')
    result = source
    for before, after in edits:
        result = result.replace(before, after, 1)
    return result


def apply_hevc_hdr10plus(root: Path) -> bool:
    decoder = root / 'libavcodec/mediacodecdec.c'
    original = decoder.read_text(encoding='utf-8')
    patched = patch_source(original)
    helper = root / 'libavcodec/aurora_hevc_hdr10plus.inc'
    template = Path(__file__).with_suffix('.inc').read_text(encoding='utf-8')
    if helper.exists() and helper.read_text(encoding='utf-8') != template:
        raise RuntimeError('Unexpected HDR10+ helper contents')
    changed = patched != original or not helper.exists()
    if patched != original:
        decoder.write_text(patched, encoding='utf-8')
    if not helper.exists():
        helper.write_text(template, encoding='utf-8')
    return changed
